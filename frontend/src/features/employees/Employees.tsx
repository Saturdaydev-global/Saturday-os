import {OperationsNav} from '../../components/OperationsNav';
import {useEffect, useRef, useState} from 'react';
import {confirmedReceipt,rejectedArrival,executeIntent,loadIntent,storageKey,type AttendanceIntent} from './intent';

type Employee = {id:number; name:string; openId:number|null};
type Attendance = {id:number; employeeId:number; name:string; arrival:string; departure:string|null; hours:number};
type Data = {rows:Employee[]; count:number; day:string; history:Attendance[]; historyTruncated:boolean; csrf:string; scope:string; canManageEmployees:boolean; canRecordWages:boolean};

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
  const [pending,setPending]=useState<AttendanceIntent>();
  const [intentReady,setIntentReady]=useState(false);
  const [intentError,setIntentError]=useState('');
  const [online,setOnline]=useState(navigator.onLine);
  const submitting=useRef(false);
  useEffect(()=>{
    const controller=new AbortController();
    setData(undefined);
    setError('');
    if(!online)return;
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
  },[query,day,page,revision,online]);
  const scope=data?.scope;
  useEffect(()=>{
    const update=()=>setOnline(navigator.onLine);
    window.addEventListener('online',update);window.addEventListener('offline',update);
    return ()=>{window.removeEventListener('online',update);window.removeEventListener('offline',update)};
  },[]);
  useEffect(()=>{
    setIntentReady(false);setPending(undefined);setIntentError('');
    if(!scope)return;
    const activeScope=scope;
    function recover(){
      try{
        if(!navigator.locks)throw Error('Locks unavailable');
        setPending(loadIntent(localStorage,activeScope));setIntentReady(true);setIntentError('');
      }catch{setIntentReady(false);setIntentError('Attendance request storage is unavailable. Contact Management before recording attendance.')}
    }
    recover();
    function changed(event:StorageEvent){if(event.key===storageKey(activeScope)||event.key===null)recover()}
    window.addEventListener('storage',changed);
    return ()=>window.removeEventListener('storage',changed);
  },[scope]);
  async function mark(entry:AttendanceIntent){
    if(!data||!intentReady||!navigator.onLine||!navigator.locks||submitting.current)return;
    const activeScope=data.scope;
    let rejection:string|undefined;
    submitting.current=true;setBusy(true);setError('');setMessage('');
    try{
      await navigator.locks.request(storageKey(activeScope),async()=>{
        try{
          await executeIntent(localStorage,activeScope,entry,async()=>{
            const body=new URLSearchParams({csrf_token:data.csrf,employee_id:String(entry.employee),action:entry.attendance===null?'arrival':'departure',request_key:entry.key,scope:activeScope});
            if(entry.attendance!==null)body.set('attendance_id',String(entry.attendance));
            const response=await fetch('/sat/api/employees/attendance',{method:'POST',credentials:'same-origin',cache:'no-store',body});
            if(response.redirected||!response.headers.get('content-type')?.includes('application/json'))
              throw Error('Attendance not confirmed. Reconnect or sign in, then retry the saved request.');
            const result:unknown=await response.json();
            if(response.status===409){
              rejection=rejectedArrival(result,activeScope,entry);
              if(rejection)return;
            }
            if(!response.ok||!confirmedReceipt(result,activeScope,entry))
              throw Error('Attendance not confirmed. Reconnect or sign in, then retry the saved request.');
          },()=>setPending(entry));
          setMessage(rejection?'Attendance not recorded: '+rejection:entry.attendance===null?'Arrival recorded.':'Departure recorded.');
        }finally{setPending(loadIntent(localStorage,activeScope))}
      });
      setData(undefined);setRevision(n=>n+1);
    }catch(e){setError(e instanceof Error?e.message:'Attendance not confirmed.')}
    finally{submitting.current=false;setBusy(false)}
  }
  return <div className="shell"><a className="skip-link" href="#main-content">Skip to content</a><aside><OperationsNav active="attendance"/><div className="nav-bottom"><a href="/web/session/logout?redirect=/sat/">Sign out</a></div></aside><main id="main-content" tabIndex={-1}>
    <header><h1>Employees</h1><button className="secondary" disabled={busy} onClick={()=>{setData(undefined);setRevision(n=>n+1)}}>Refresh</button></header>
    <section className="filters"><label>Search employee<input maxLength={100} value={query} disabled={busy} onChange={e=>{setData(undefined);setQuery(e.target.value);setPage(1)}}/></label><label>Attendance date<input type="date" value={day||data?.day||''} disabled={busy} onChange={e=>{setData(undefined);setDay(e.target.value)}}/></label></section>
    {error&&<p role="alert" className="error">{error} <a href="/web/login?redirect=/sat/employees">Sign in</a></p>}{message&&<p role="status">{message}</p>}
    {!online&&<p role="status">No connection. Attendance cannot be recorded offline.</p>}
    {intentError&&<p role="alert" className="error">{intentError}</p>}
    {pending&&<section><p role="status">Unconfirmed {pending.attendance===null?'arrival':'departure'}. Retry this request before entering another.</p><button className="secondary" disabled={busy||!online||!intentReady} onClick={()=>void mark(pending)}>Retry attendance</button></section>}
    {online&&!data&&!error&&<p role="status">Loading employees…</p>}
    {data&&<><div className="list-header"><h2>Mark attendance</h2>{data.canRecordWages&&<a href="/sat/employees/directory">Manage employee records</a>}</div>
    <div className="table-wrap" role="region" tabIndex={0} aria-label="Mark attendance table"><table aria-label="Mark attendance"><thead><tr><th>Employee</th><th>Status now</th><th>Action</th></tr></thead><tbody>{data.rows.map(e=><tr key={e.id}><td>{e.name}</td><td>{e.openId?'Present':'Not checked in'}</td><td><button className="secondary" disabled={busy||!online||!intentReady||!!pending} onClick={()=>void mark({employee:e.id,attendance:e.openId,key:crypto.randomUUID()})} aria-label={(e.openId?'Record departure for ':'Record arrival for ')+e.name}>{e.openId?'Departure':'Arrival'}</button></td></tr>)}{!data.rows.length&&<tr><td colSpan={3}>No employees found.</td></tr>}</tbody></table></div>
    <div className="pagination"><button className="secondary" disabled={busy||page===1} onClick={()=>{setData(undefined);setPage(p=>p-1)}}>Previous</button><span>Page {page}</span><button className="secondary" disabled={busy||page*50>=data.count} onClick={()=>{setData(undefined);setPage(p=>p+1)}}>Next</button></div>
    <div className="list-header"><h2>Attendance history — {data.day}</h2></div>
    <div className="table-wrap" role="region" tabIndex={0} aria-label="Attendance history table"><table aria-label="Attendance history"><thead><tr><th>Employee</th><th>Arrival</th><th>Departure</th><th>Worked hours</th></tr></thead><tbody>{data.history.map(a=><tr key={a.id}><td>{a.name}</td><td>{formatTime(a.arrival)}</td><td>{formatTime(a.departure)}</td><td>{a.departure?a.hours.toFixed(2):'—'}</td></tr>)}{!data.history.length&&<tr><td colSpan={4}>No attendance for this date and page.</td></tr>}</tbody></table></div>
    {data.historyTruncated&&<p role="status">Showing the latest 500 attendance records. Narrow the employee search.</p>}</>}
    <p className="small">Arrival and departure are recorded at the current time. History uses Sri Lanka time.</p>
  </main></div>
}
