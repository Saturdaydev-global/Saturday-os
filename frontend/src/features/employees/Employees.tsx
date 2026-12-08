import {useEffect, useRef, useState} from 'react';

type Employee = {id:number; name:string; openId:number|null};
type Attendance = {id:number; employeeId:number; name:string; arrival:string; departure:string|null; hours:number};
type Data = {rows:Employee[]; count:number; day:string; history:Attendance[]; historyTruncated:boolean; csrf:string; canManageEmployees:boolean; canRecordWages:boolean};
type Pending = {employee:number; attendance:number|null; key:string};

const formatTime = (value:string|null) => value ? new Date(value).toLocaleString('en-LK', {timeZone:'Asia/Colombo', dateStyle:'short', timeStyle:'short'}) : '—';

export function Employees(){
  const [query,setQuery]=useState('');
  const [day,setDay]=useState('');
  const [page,setPage]=useState(1);
  const [revision,setRevision]=useState(0);
  const [data,setData]=useState<Data>();
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState('');
  const pending=useRef<Pending|null>(null);
  const submitting=useRef(false);
  useEffect(()=>{
    const controller=new AbortController();
    setData(undefined);
    setError('');
    const params=new URLSearchParams({query,page:String(page)});
    if(day)params.set('day',day);
    fetch('/sat/api/employees?'+params,{credentials:'same-origin',cache:'no-store',signal:controller.signal})
      .then(async response=>{
        if(!response.ok || !response.headers.get('content-type')?.includes('application/json')) throw new Error(response.status===403?'Attendance access is required.':'Could not load employees. Sign in or retry.');
        return response.json() as Promise<Data>;
      })
      .then(result=>{if(!controller.signal.aborted)setData(result)})
      .catch(e=>{if(!controller.signal.aborted)setError(e.message)});
    return ()=>controller.abort();
  },[query,day,page,revision]);
  async function mark(employee:Employee){
    if(!data || submitting.current)return;
    submitting.current=true;
    setBusy(true);setError('');setMessage('');
    const previous=pending.current;
    const key=previous?.employee===employee.id && previous.attendance===employee.openId?previous.key:crypto.randomUUID();
    pending.current={employee:employee.id,attendance:employee.openId,key};
    const body=new URLSearchParams({csrf_token:data.csrf,employee_id:String(employee.id),action:employee.openId?'departure':'arrival',request_key:key});
    if(employee.openId)body.set('attendance_id',String(employee.openId));
    try{
      const response=await fetch('/sat/api/employees/attendance',{method:'POST',credentials:'same-origin',body});
      if(!response.ok || !response.headers.get('content-type')?.includes('application/json'))throw new Error('Attendance not confirmed. Refresh to check, or retry the same action.');
      pending.current=null;
      setMessage(employee.openId?'Departure recorded.':'Arrival recorded.');
      setData(undefined);setRevision(n=>n+1);
    }catch(e){setError(e instanceof Error?e.message:'Attendance not confirmed.')}
    finally{submitting.current=false;setBusy(false)}
  }
  return <div className="shell"><aside><div className="nav-title">Operations</div><a className="nav" href="/sat/">Stock finder</a><a className="nav active" aria-current="page" href="/sat/employees">Employees</a>{data?.canRecordWages&&<><a className="nav" href="/sat/employees/wages">Salary records</a><a className="nav" href="/sat/employees/attendance-history">Attendance reports</a></>}<a className="nav" href="/odoo">Management ↗</a><div className="nav-bottom"><a href="/web/session/logout?redirect=/sat/">Sign out</a></div></aside><main>
    <header><h1>Employees</h1><button className="secondary" disabled={busy} onClick={()=>{setData(undefined);setRevision(n=>n+1)}}>Refresh</button></header>
    <section className="filters"><label>Search employee<input maxLength={100} value={query} disabled={busy} onChange={e=>{setData(undefined);setQuery(e.target.value);setPage(1)}}/></label><label>Attendance date<input type="date" value={day||data?.day||''} disabled={busy} onChange={e=>{setData(undefined);setDay(e.target.value)}}/></label></section>
    {error&&<p role="alert" className="error">{error}</p>}{message&&<p role="status">{message}</p>}
    {!data&&!error&&<p role="status">Loading employees…</p>}
    {data&&<><div className="list-header"><h2>Mark attendance</h2>{data.canManageEmployees&&<a href="/odoo">Manage employee records ↗</a>}</div>
    <div className="table-wrap"><table><thead><tr><th>Employee</th><th>Status now</th><th>Action</th></tr></thead><tbody>{data.rows.map(e=><tr key={e.id}><td>{e.name}</td><td>{e.openId?'Present':'Not checked in'}</td><td><button className="secondary" disabled={busy} onClick={()=>void mark(e)} aria-label={(e.openId?'Record departure for ':'Record arrival for ')+e.name}>{e.openId?'Departure':'Arrival'}</button></td></tr>)}{!data.rows.length&&<tr><td colSpan={3}>No employees found.</td></tr>}</tbody></table></div>
    <div className="pagination"><button className="secondary" disabled={busy||page===1} onClick={()=>{setData(undefined);setPage(p=>p-1)}}>Previous</button><span>Page {page}</span><button className="secondary" disabled={busy||page*50>=data.count} onClick={()=>{setData(undefined);setPage(p=>p+1)}}>Next</button></div>
    <div className="list-header"><h2>Attendance history — {data.day}</h2></div>
    <div className="table-wrap"><table><thead><tr><th>Employee</th><th>Arrival</th><th>Departure</th><th>Worked hours</th></tr></thead><tbody>{data.history.map(a=><tr key={a.id}><td>{a.name}</td><td>{formatTime(a.arrival)}</td><td>{formatTime(a.departure)}</td><td>{a.departure?a.hours.toFixed(2):'—'}</td></tr>)}{!data.history.length&&<tr><td colSpan={4}>No attendance for this date and page.</td></tr>}</tbody></table></div>
    {data.historyTruncated&&<p role="status">Showing the latest 500 attendance records. Narrow the employee search.</p>}</>}
    <p className="small">Arrival and departure are recorded at the current time. History uses Sri Lanka time.</p>
  </main></div>
}
