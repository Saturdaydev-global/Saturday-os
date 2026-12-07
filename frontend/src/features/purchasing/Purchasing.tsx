import React, {useEffect, useState} from 'react';
import {get, type Named} from '../../api';
import {formatQuantity} from '../../domain';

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
  canPurchase: boolean;
  canPay: boolean;
}

function ActionLink({label, action}: {label: string; action: string}) {
  return <a className="secondary" href={`/odoo/action-${action}`}>{label}</a>;
}

export function Purchasing() {
  const [warehouse, setWarehouse] = useState(0);
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [data, setData] = useState<PurchasingResult>();
  const [error, setError] = useState('');
  const [checkedAt, setCheckedAt] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({page: String(page)});
    if (warehouse) params.set('warehouse_id', String(warehouse));
    setData(undefined);
    setCheckedAt('');
    setError('');
    get<PurchasingResult>(`/sat/api/purchasing?${params}`, controller.signal)
      .then(result => {
        if (controller.signal.aborted) return;
        setData(result);
        setCheckedAt(new Date().toLocaleTimeString('en-LK', {hour: '2-digit', minute: '2-digit'}));
      }).catch((err: Error) => {
        if (!controller.signal.aborted) setError(err.message);
      });
    return () => controller.abort();
  }, [warehouse, page, refresh]);

  function changeWarehouse(id: number) {
    setData(undefined);
    setWarehouse(id);
    setPage(1);
  }

  return <div className="shell">
    <aside>
      <div className="nav-title">Operations</div>
      <a className="nav" href="/sat/">Stock finder</a>
      <a className="nav active" href="/sat/?area=purchasing" aria-current="page">Purchasing and expenses</a>
      <a className="nav" href="/odoo">Management ↗</a>
      <div className="nav-bottom"><a href="/web/session/logout?redirect=/sat/">Sign out</a></div>
    </aside>
    <main>
      <header>
        <h1>Purchasing and expenses</h1>
        <button className="secondary" onClick={() => {setData(undefined); setRefresh(n => n + 1)}}>Refresh</button>
      </header>
      {error && <p role="alert" className="error">{error}</p>}
      {!data && !error && <p role="status">Checking material stock…</p>}
      {data && <>
        <section className="filters">
          <label>Warehouse
            <select value={data.warehouseId} onChange={e => changeWarehouse(Number(e.target.value))} disabled={!data.warehouses.length}>
              {!data.warehouses.length && <option value={0}>No warehouse configured</option>}
              {data.warehouses.map(w => <option key={w.id} value={w.id}>{w.name}</option>)}
            </select>
          </label>
        </section>
        <div className="list-header">
          <h2>Raw materials ({data.count})</h2>
          <span className="small">Checked at {checkedAt}</span>
        </div>
        <div className="table-wrap">
          <table>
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
          <button className="secondary" disabled={page === 1} onClick={() => {setData(undefined); setPage(p => p - 1)}}>Previous</button>
          <span>Page {page}</span>
          <button className="secondary" disabled={page * data.pageSize >= data.count} onClick={() => {setData(undefined); setPage(p => p + 1)}}>Next</button>
        </div>
        <section style={{display: 'flex', flexWrap: 'wrap', gap: 12, margin: '24px 0'}}>
          <ActionLink label="Manage materials" action="saturday_ops.action_raw_materials"/>
          <ActionLink label="Stock movements" action="saturday_ops.action_material_history"/>
          <ActionLink label="Receive goods" action="stock.action_picking_tree_incoming"/>
          {data.canPurchase && <>
            <ActionLink label="Suppliers" action="saturday_ops.action_supplier_profiles"/>
            <ActionLink label="Purchase orders" action="purchase.purchase_form_action"/>
          </>}
          {data.canPay && <>
            <ActionLink label="Supplier bills and payments" action="account.action_move_in_invoice_type"/>
            <ActionLink label="Utility accounts" action="saturday_ops.action_utility_accounts"/>
            <ActionLink label="Utility bills and payments" action="saturday_ops.action_utility_bills"/>
          </>}
        </section>
        <p className="small">Transactions open in Odoo. Stock quantities are checked for the selected warehouse.</p>
      </>}
    </main>
  </div>;
}
