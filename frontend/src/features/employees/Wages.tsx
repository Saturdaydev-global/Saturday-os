import {useEffect,useRef,useState,type FormEvent} from 'react';

type Employee={id:number;name:string};
type Wage={id:number;day:string;base:number;overtimeHours:number;overtime:number;gross:number;paid:number;deducted:number;outstanding:number};
type Advance={id:number;day:string;reference:string;amount:number;remaining:number};
type Settlement={id:number;day:string;wageDay:string;reference:string;paid:number;deduction:number;advance:string|null};
type Report={employees:Employee[];employeesTruncated:boolean;csrf:string;wages:Wage[];advances:Advance[];settlements:Settlement[];outstanding:number;count:number;advanceCount:number;settlementCount:number;openWages:Wage[];openAdvances:Advance[]};
type Kind='wage'|'advance'|'settlement';
const money=(cents:number)=>new Intl.NumberFormat('en-LK',{style:'currency',currency:'LKR'}).format(cents/100);
const today=()=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Colombo',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());

export function Wages(){
  const [query,setQuery]=useState('');
  const [employee,setEmployee]=useState(0);
  const [page,setPage]=useState(1);
  const [revision,setRevision]=useState(0);
  const [report,setReport]=useState<Report>();
  const [kind,setKind]=useState<Kind>('wage');
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [message,setMessage]=useState('');
  const submitting=useRef(false);
  useEffect(()=>{
    const controller=new AbortController();
    setReport(undefined);
    const params=new URLSearchParams({query,page:String(page)});
    if(employee)params.set('employee_id',String(employee));
    fetch('/sat/api/employees/wages?'+params,{credentials:'same-origin',cache:'no-store',signal:controller.signal})
      .then(async r=>{if(!r.ok||!r.headers.get('content-type')?.includes('application/json'))throw new Error(r.status===403?'Salary access is required.':'Could not load salary records.');return r.json() as Promise<Report>})
      .then(r=>{if(!controller.signal.aborted)setReport(r)})
      .catch(e=>{if(!controller.signal.aborted)setError(e.message)});
    return ()=>controller.abort();
  },[query,employee,page,revision]);
  async function save(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(!report||!employee||submitting.current)return;
    const form=event.currentTarget;
    const body=new URLSearchParams();
    for(const [key,value] of new FormData(form))if(typeof value==='string')body.set(key,value);
    body.set('kind',kind);body.set('employee_id',String(employee));body.set('csrf_token',report.csrf);
    submitting.current=true;setBusy(true);setError('');setMessage('');
    try{
      const response=await fetch('/sat/api/employees/wages/record',{method:'POST',credentials:'same-origin',body});
      if(!response.headers.get('content-type')?.includes('application/json'))throw new Error('Record not confirmed. Refresh and retry with the same details.');
      const result:unknown=await response.json();
      if(!response.ok){
        const text=typeof result==='object'&&result!==null&&'error' in result&&typeof result.error==='string'?result.error:'Record not confirmed. Refresh and retry with the same details.';
        throw new Error(text);
      }
      if(typeof result!=='object'||result===null||!('id' in result)||typeof result.id!=='number')throw new Error('Record not confirmed. Refresh and retry.');
      form.reset();setMessage('Record saved.');setReport(undefined);setPage(1);setRevision(n=>n+1);
    }catch(e){setError(e instanceof Error?e.message:'Record not confirmed.')}
    finally{submitting.current=false;setBusy(false)}
  }
  const number=(name:string,label:string,required=false)=><label>{label}<input name={name} type="number" min="0" max="10000000" step="0.01" defaultValue={required?'':'0'} required={required}/></label>;
  return <div className="shell"><aside><div className="nav-title">Operations</div><a className="nav" href="/sat/">Stock finder</a><a className="nav" href="/sat/employees">Employees</a><a className="nav active" href="/sat/employees/wages" aria-current="page">Salary records</a><div className="nav-bottom"><a href="/web/session/logout?redirect=/sat/">Sign out</a></div></aside><main>
    <header><h1>Salary records</h1><button className="secondary" disabled={busy} onClick={()=>{setError('');setReport(undefined);setRevision(n=>n+1)}}>Refresh</button></header>
    <section className="filters"><label>Search employee<input value={query} maxLength={100} disabled={busy} onChange={e=>{setQuery(e.target.value);setEmployee(0);setPage(1);setReport(undefined);setError('')}}/></label><label>Employee<select value={employee} disabled={busy||!report} onChange={e=>{setEmployee(Number(e.target.value));setPage(1);setReport(undefined);setError('')}}><option value={0}>Select employee</option>{report?.employees.map(e=><option key={e.id} value={e.id}>{e.name}</option>)}</select></label></section>
    {error&&<p role="alert" className="error">{error}</p>}{message&&<p role="status">{message}</p>}
    {!report&&!error&&<p role="status">Loading salary records…</p>}{report?.employeesTruncated&&<p className="small">Search to find more employees.</p>}
    {!!employee&&report&&<>
      <h2>Outstanding wages: {money(report.outstanding)}</h2>
      <p className="small">Enter approved amounts and actual payments only. Payroll is not calculated automatically.</p>
      <form onSubmit={save} key={kind+'-'+employee}>
        <fieldset disabled={busy} style={{border:0,padding:0,margin:0}}>
          <section className="filters">
            <label>Record type<select value={kind} onChange={e=>{setKind(e.target.value as Kind);setError('')}}><option value="wage">Daily wage</option><option value="advance">Advance issued</option><option value="settlement">Salary payment / deduction</option></select></label>
            <label>Date<input name="day" type="date" defaultValue={today()} max={today()} required/></label>
            {kind==='wage'&&<>{number('base','Approved daily wage (LKR)',true)}<label>Approved overtime hours<input name="overtime_hours" type="number" min="0" max="24" step="0.01" defaultValue="0" required/></label>{number('overtime','Approved overtime pay (LKR)')}</>}
            {kind==='advance'&&<>{number('advance','Amount issued (LKR)',true)}<label>Advance reference<input name="reference" required maxLength={100}/></label></>}
            {kind==='settlement'&&<><label>Wage date<select name="wage_id" defaultValue=""><option value="">Enter a wage date below</option>{report.openWages.map(w=><option key={w.id} value={w.id}>{w.day} — {money(w.outstanding)} due</option>)}</select></label><label>Other wage date<input name="wage_day" type="date" max={today()}/></label>{number('payment','Amount paid (LKR)')}<label>Advance<select name="advance_id" defaultValue=""><option value="">No advance deduction</option>{report.openAdvances.map(a=><option key={a.id} value={a.id}>{a.reference} — {money(a.remaining)} left</option>)}</select></label><label>Other advance reference<input name="advance_reference" maxLength={100}/></label>{number('deduction','Approved advance deduction (LKR)')}<label>Payment / deduction reference<input name="reference" required maxLength={100}/></label></>}
          </section>
          <button type="submit" className="secondary">{busy?'Saving…':'Save record'}</button>
        </fieldset>
      </form>
      <h2 style={{marginTop:24}}>Daily wages</h2><div className="table-wrap"><table><thead><tr><th>Date</th><th>Wage</th><th>OT hours</th><th>OT pay</th><th>Total</th><th>Paid</th><th>Advance deducted</th><th>Outstanding</th></tr></thead><tbody>{report.wages.map(w=><tr key={w.id}><td>{w.day}</td><td>{money(w.base)}</td><td>{w.overtimeHours}</td><td>{money(w.overtime)}</td><td>{money(w.gross)}</td><td>{money(w.paid)}</td><td>{money(w.deducted)}</td><td>{money(w.outstanding)}</td></tr>)}{!report.wages.length&&<tr><td colSpan={8}>No wages on this page.</td></tr>}</tbody></table></div>
      <h2 style={{marginTop:24}}>Advances</h2><div className="table-wrap"><table><thead><tr><th>Date</th><th>Reference</th><th>Issued</th><th>Remaining</th></tr></thead><tbody>{report.advances.map(a=><tr key={a.id}><td>{a.day}</td><td>{a.reference}</td><td>{money(a.amount)}</td><td>{money(a.remaining)}</td></tr>)}{!report.advances.length&&<tr><td colSpan={4}>No advances on this page.</td></tr>}</tbody></table></div>
      <h2 style={{marginTop:24}}>Salary payment history</h2><div className="table-wrap"><table><thead><tr><th>Date</th><th>Wage date</th><th>Reference</th><th>Paid</th><th>Advance</th><th>Deducted</th></tr></thead><tbody>{report.settlements.map(s=><tr key={s.id}><td>{s.day}</td><td>{s.wageDay}</td><td>{s.reference}</td><td>{money(s.paid)}</td><td>{s.advance||'—'}</td><td>{money(s.deduction)}</td></tr>)}{!report.settlements.length&&<tr><td colSpan={6}>No payments on this page.</td></tr>}</tbody></table></div>
      <div className="pagination"><button className="secondary" disabled={busy||page===1} onClick={()=>{setReport(undefined);setPage(p=>p-1)}}>Previous</button><span>Page {page}</span><button className="secondary" disabled={busy||page*50>=Math.max(report.count,report.advanceCount,report.settlementCount)} onClick={()=>{setReport(undefined);setPage(p=>p+1)}}>Next</button></div>
    </>}
  </main></div>
}
