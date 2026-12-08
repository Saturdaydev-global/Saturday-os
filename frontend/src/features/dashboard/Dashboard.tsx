import {useEffect, useState} from 'react';
import {get} from '../../api';
import {formatQuantity} from '../../domain';
import {readWithDeadline, remainingStockFreshness} from '../../stock-check';

interface Summary {
  day: string;
  checkedAt: string;
  metrics: Partial<Record<Metric, number>>;
  materials?: {
    warehouse: string | null;
    rows: {id: number; name: string; available: number; unit: string}[];
    count: number;
  };
}

const definitions = {
  production: {label: 'Production batches recorded today', href: '/sat/?production=1'},
  attendance: {label: 'Attendance arrivals today', href: '/sat/employees'},
  employees: {label: 'Active employees', href: '/sat/employees/directory'},
  invoices: {label: 'Posted customer invoices dated today', href: '/sat/?area=purchasing'},
  utilities: {label: 'Unpaid utility bills due in the next 7 days', href: '/sat/?area=purchasing'},
} as const;
type Metric = keyof typeof definitions;
type Snapshot =
  | {key: string; status: 'ready'; data: Summary}
  | {key: string; status: 'error'; message: string}
  | {key: string; status: 'expired'};

export function Dashboard({online, visible, generation}: {online: boolean; visible: boolean; generation: number}) {
  const [refresh, setRefresh] = useState(0);
  const [snapshot, setSnapshot] = useState<Snapshot>();
  const active = online && visible;
  const key = `${generation}:${refresh}`;
  const current = active && snapshot?.key === key ? snapshot : undefined;
  const data = current?.status === 'ready' ? current.data : undefined;

  useEffect(() => {
    setSnapshot(undefined);
    if (!active) return;
    const controller = new AbortController();
    const started = performance.now();
    let expiry: ReturnType<typeof setTimeout> | undefined;
    readWithDeadline(signal => get<Summary>('/sat/api/dashboard', signal), controller.signal)
      .then(data => {
        if (controller.signal.aborted) return;
        const remaining = remainingStockFreshness(started, performance.now());
        if (!remaining) {setSnapshot({key, status: 'expired'}); return;}
        setSnapshot({key, status: 'ready', data});
        expiry = setTimeout(() => setSnapshot({key, status: 'expired'}), remaining);
      })
      .catch(error => {
        if (!controller.signal.aborted) setSnapshot({key, status: 'error', message: error instanceof Error ? error.message : 'Summary unavailable.'});
      });
    return () => {controller.abort(); clearTimeout(expiry);};
  }, [active, key]);

  return <>
    <header><h1>Operational dashboard</h1><button className="secondary" disabled={!online} onClick={() => setRefresh(n => n + 1)}>Refresh</button></header>
    {!online && <p role="status">Operational figures are unavailable offline.</p>}
    {active && !current && <p role="status">Loading operational summary…</p>}
    {current?.status === 'expired' && <p role="status">Summary expired. Refresh for current information.</p>}
    {current?.status === 'error' && <p role="alert">{current.message} {current.message.startsWith('Session expired') && <a href="/web/login?redirect=/sat/%3Fview%3Ddashboard">Sign in</a>}</p>}
    {data && <>
      <p className="small">Business date: {data.day}. Checked at {new Date(data.checkedAt).toLocaleTimeString('en-LK', {timeZone: 'Asia/Colombo', hour: '2-digit', minute: '2-digit', second: '2-digit'})} (Colombo).</p>
      <section aria-label="Operational figures" className="dashboard-figures">
        {(Object.keys(definitions) as Metric[]).filter(metric => data.metrics[metric] !== undefined).map(metric => <div className="dashboard-figure" key={metric}>
          <h2>{definitions[metric].label}</h2>
          <strong>{formatQuantity(data.metrics[metric]!)}</strong>
        </div>)}
      </section>
      {data.materials && <section className="dashboard-materials" aria-labelledby="dashboard-materials-title">
        <header><h2 id="dashboard-materials-title">Available raw materials{data.materials.warehouse ? ` — ${data.materials.warehouse}` : ''}</h2><a href="/sat/">Check finished stock</a></header>
        {!data.materials.warehouse ? <p>No warehouse configured.</p> : data.materials.rows.length ? <>
          <div className="table-wrap" role="region" aria-label="Available raw materials" tabIndex={0}><table>
            <thead><tr><th scope="col">Material</th><th scope="col" className="number">Available</th><th scope="col">Unit</th></tr></thead>
            <tbody>{data.materials.rows.map(row => <tr key={row.id}><td>{row.name}</td><td className="number">{formatQuantity(row.available)}</td><td>{row.unit}</td></tr>)}</tbody>
          </table></div>
          <p className="small">Showing {data.materials.rows.length} of {data.materials.count} configured raw materials in this warehouse. <a href="/sat/?area=purchasing">All raw materials</a>.</p>
        </> : <p>No raw materials configured. <a href="/sat/?area=purchasing">Open purchasing</a>.</p>}
      </section>}
      {!data.materials && !Object.keys(data.metrics).length && <p>No summary figures are authorized for this role. Use the available operations in the menu.</p>}
      <p className="small">Figures are snapshots, not stock reservations, payroll totals or bank-settled balances.</p>
    </>}
  </>;
}
