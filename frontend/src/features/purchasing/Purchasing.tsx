import {ReportExport} from '../../components/ReportExport';
import {OperationsNav} from '../../components/OperationsNav';
import React, {useEffect, useState} from 'react';
import {get, type Named} from '../../api';
import {formatQuantity} from '../../domain';
import {readWithDeadline, remainingStockFreshness} from '../../stock-check';
import {Receiving} from './Receiving';
import {Suppliers} from './Suppliers';
import {Expenses} from './Expenses';

interface MaterialRow extends Named {
  onHand: number;
  available: number;
  unit: string;
}
interface PurchasingResult {
  warehouses: Named[];
  warehouseId: number;
  rows: MaterialRow[];
  count: number;
  page: number;
  pageSize: number;
  canStock: boolean;
  canPurchase: boolean;
  canPay: boolean;
}

interface MaterialMovement extends Named {
  reference: string;
  source: string;
  destination: string;
  quantity: number;
  unit: string;
  lot: string;
}
interface MaterialHistory {
  day: string;
  page: number;
  pageSize: number;
  count: number;
  rows: MaterialMovement[];
}

function MaterialReport({warehouseId, refresh}: {warehouseId: number; refresh: number}) {
  const [day, setDay] = useState('');
  const [page, setPage] = useState(1);
  const [report, setReport] = useState<MaterialHistory>();
  const [error, setError] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({warehouse_id: String(warehouseId), page: String(page)});
    if (day) params.set('day', day);
    setReport(undefined);
    setError('');
    get<MaterialHistory>(`/sat/api/purchasing/material-history?${params}`, controller.signal)
      .then(result => {if (!controller.signal.aborted) setReport(result);})
      .catch((err: Error) => {if (!controller.signal.aborted) setError(err.message);});
    return () => controller.abort();
  }, [warehouseId, day, page, refresh]);
  return <section>
    <div className="list-header"><h2>Daily material movements</h2></div>
    <label>Report date
      <input type="date" value={day || report?.day || ''} onChange={e => {
        setReport(undefined); setDay(e.target.value); setPage(1);
      }}/>
    </label>
    <p className="small">Completed movements touching the warehouse stock location, by Sri Lanka date. Quantities use each movement's recorded unit.</p>
    {error && <p role="alert" className="error">{error}</p>}
    {!report && !error && <p role="status">Loading movements…</p>}
    {report && <>
      <ReportExport title="Material movements" filename={`material-movements-${report.day}-page-${page}.csv`} headers={["Material","Reference","From","To","Lot","Quantity","Unit"]} rows={report.rows.map(row=>[row.name,row.reference,row.source,row.destination,row.lot,row.quantity,row.unit])}/>
      <div className="table-wrap" role="region" aria-label="Daily material movements table" tabIndex={0}><table aria-label="Daily material movements">
        <thead><tr><th>Material</th><th>Reference</th><th>From</th><th>To</th><th>Lot</th><th className="number">Quantity</th></tr></thead>
        <tbody>{report.rows.map(row => <tr key={row.id}>
          <td>{row.name}</td><td>{row.reference}</td><td>{row.source}</td><td>{row.destination}</td>
          <td>{row.lot || '—'}</td><td className="number">{formatQuantity(row.quantity)} {row.unit}</td>
        </tr>)}
        {!report.rows.length && <tr><td colSpan={6}>No completed material movements on this date.</td></tr>}</tbody>
      </table></div>
      <div className="pagination">
        <button className="secondary" disabled={page === 1} onClick={() => {setReport(undefined); setPage(p => p - 1);}}>Previous</button>
        <span>Page {page} · {report.count} movements</span>
        <button className="secondary" disabled={page * report.pageSize >= report.count} onClick={() => {setReport(undefined); setPage(p => p + 1);}}>Next</button>
      </div>
    </>}
  </section>;
}

function ActionLink({label, action}: {label: string; action: string}) {
  return <a className="secondary" href={`/odoo/action-${action}`}>{label}</a>;
}

export function Purchasing({online, visible, generation}: {online: boolean; visible: boolean; generation: number}) {
  const [warehouse, setWarehouse] = useState(0);
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [reportRefresh, setReportRefresh] = useState(0);
  const [purchaseRefresh,setPurchaseRefresh]=useState(0);
  const [data, setData] = useState<PurchasingResult>();
  const [error, setError] = useState('');
  const [checkedAt, setCheckedAt] = useState('');

  const [confirmed, setConfirmed] = useState<string>();
  const [fresh, setFresh] = useState<string>();
  const active = online && visible;
  const key = JSON.stringify([generation, warehouse, page, refresh, reportRefresh]);
  const authorized = active && confirmed === key;
  const stockFresh = authorized && fresh === key;

  useEffect(() => {
    setFresh(undefined);
    setError('');
    if (!active) return;
    const controller = new AbortController();
    const params = new URLSearchParams({page: String(page)});
    if (warehouse) params.set('warehouse_id', String(warehouse));
    const started = performance.now();
    let expiry: ReturnType<typeof setTimeout> | undefined;
    readWithDeadline(signal => get<PurchasingResult>(`/sat/api/purchasing?${params}`, signal), controller.signal)
      .then(result => {
        if (controller.signal.aborted) return;
        setData(result);
        setConfirmed(key);
        setCheckedAt(new Date().toLocaleTimeString('en-LK', {timeZone: 'Asia/Colombo', hour: '2-digit', minute: '2-digit', second: '2-digit'}));
        const remaining = remainingStockFreshness(started, performance.now());
        if (remaining) {
          setFresh(key);
          expiry = setTimeout(() => setFresh(undefined), remaining);
        }
      }).catch((err: Error) => {
        if (controller.signal.aborted) return;
        setData(undefined);
        setConfirmed(undefined);
        setFresh(undefined);
        setError(err.message);
      });
    return () => {controller.abort(); clearTimeout(expiry);};
  }, [warehouse, page, active, key]);

  function changeWarehouse(id: number) {
    if (id === data?.warehouseId) return;
    setData(undefined);
    setWarehouse(id);
    setPage(1);
  }

  return <div className="shell"><a className="skip-link" href="#main-content">Skip to content</a>
    <aside><OperationsNav active="purchasing"/><div className="nav-bottom"><a href="/web/session/logout?redirect=/sat/">Sign out</a></div>
    </aside>
    <main id="main-content" tabIndex={-1}>
      <header>
        <h1>Purchasing and expenses</h1>
        <button className="secondary" disabled={!online} onClick={() => setRefresh(n => n + 1)}>Refresh</button>
      </header>
      {!online && <p role="status">No connection. Purchasing changes are disabled until reconnected.</p>}
      {error && <p role="alert" className="error">{error} {error.startsWith("Session expired") && <a href="/web/login?redirect=/sat/%3Farea%3Dpurchasing">Sign in</a>}</p>}
      {active && !authorized && !error && <p role="status">Loading purchasing and expenses…</p>}
      {data && <>
        {data.canStock && <>
        <section className="filters">
          <label>Warehouse
            <select value={data.warehouseId} onChange={e => changeWarehouse(Number(e.target.value))} disabled={!authorized || !data.warehouses.length}>
              {!data.warehouses.length && <option value={0}>No warehouse configured</option>}
              {data.warehouses.map(w => <option key={w.id} value={w.id}>{w.name}</option>)}
            </select>
          </label>
        </section>
        <div className="list-header">
          <h2>Raw materials{stockFresh?` (${data.count})`:""}</h2>
          {stockFresh && <span className="small">Checked at {checkedAt} (Colombo)</span>}
        </div>
        {!stockFresh && <p role="status">{!online ? 'Raw material quantities are unavailable offline.' : authorized ? 'Raw material stock expired. Refresh to check current quantities.' : 'Checking current raw material quantities…'}</p>}
        {stockFresh && <><div className="table-wrap" role="region" aria-label="Raw materials table" tabIndex={0}>
          <table aria-label="Raw materials">
            <thead><tr><th>Material</th><th>Unit</th><th className="number">On hand</th><th className="number">Available</th></tr></thead>
            <tbody>
              {data.rows.map(row => <tr key={row.id}>
                <td>{row.name}</td><td>{row.unit}</td>
                <td className="number">{formatQuantity(row.onHand)}</td>
                <td className="number available">{formatQuantity(row.available)}</td>
              </tr>)}
              {!data.rows.length && <tr><td colSpan={4}>No raw materials configured in this company.</td></tr>}
            </tbody>
          </table>
        </div>
        <div className="pagination">
          <button className="secondary" disabled={page === 1} onClick={() => setPage(p => p - 1)}>Previous</button>
          <span>Page {page}</span>
          <button className="secondary" disabled={page * data.pageSize >= data.count} onClick={() => setPage(p => p + 1)}>Next</button>
        </div>
        </>}
        <fieldset className="operation-panel" disabled={!authorized} aria-label="Purchasing operations">
        {!!data.warehouseId && data.canPurchase && <Suppliers key={`supplier-${data.warehouseId}`} warehouseId={data.warehouseId} onPurchase={()=>setPurchaseRefresh(n=>n+1)}/>}
        {!!data.warehouseId && data.canPurchase && <Receiving key={`receipt-${data.warehouseId}`} warehouseId={data.warehouseId} purchaseRefresh={purchaseRefresh} onReceived={()=>setReportRefresh(n=>n+1)}/>}
        {!!data.warehouseId && <MaterialReport key={`report-${data.warehouseId}`} warehouseId={data.warehouseId} refresh={refresh + reportRefresh}/>}
        </fieldset>
        </>}
        {data.canPay && <fieldset className="operation-panel" disabled={!authorized} aria-label="Supplier bills and utility operations"><Expenses canPurchase={data.canPurchase} purchasingRevision={purchaseRefresh+reportRefresh}/></fieldset>}
        {authorized && <section style={{display: 'flex', flexWrap: 'wrap', gap: 12, margin: '24px 0'}}>
          {data.canStock && <>
          <ActionLink label="Manage materials" action="saturday_ops.action_raw_materials"/>
          <ActionLink label="Stock movements" action="saturday_ops.action_material_history"/>
          <ActionLink label="Specialized receipts" action="stock.action_picking_tree_incoming"/>
          {data.canPurchase && <>
            <ActionLink label="Suppliers" action="saturday_ops.action_supplier_profiles"/>
            <ActionLink label="Purchase orders" action="purchase.purchase_form_action"/>
          </>}
          </>}
          {data.canPay && <>
            <ActionLink label="Supplier bills and payments" action="account.action_move_in_invoice_type"/>
            <ActionLink label="Utility accounts" action="saturday_ops.action_utility_accounts"/>
            <ActionLink label="Utility bills and payments" action="saturday_ops.action_utility_bills"/>
          </>}
        </section>}
        <p className="small">Advanced configuration remains in Management.</p>
      </>}
    </main>
  </div>;
}
