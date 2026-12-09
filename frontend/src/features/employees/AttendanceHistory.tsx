import {ReportExport} from '../../components/ReportExport';
import {OperationsNav} from '../../components/OperationsNav';
import {useEffect,useRef,useState,type FormEvent} from 'react';

type Attendance={id:number;employeeId:number;name:string;arrival:string;departure:string|null;hours:number};
type Audit={id:number;attendanceId:number;reason:string;reference:string;actor:string;recorded:string;beforeIn:string;beforeOut:string|null;afterIn:string;afterOut:string|null};
type Report={rows:Attendance[];count:number;start:string;end:string;csrf:string;audits:Audit[];auditTruncated:boolean};
type Edit={id:number;name:string;arrival:string;departure:string;reason:string;key:string};
const dateParts=(value:Date)=>Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Colombo',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).formatToParts(value).map(p=>[p.type,p.value]));
const local=(value:string|null)=>{if(!value)return '';const p=dateParts(new Date(value));return p.year+'-'+p.month+'-'+p.day+'T'+p.hour+':'+p.minute+':'+p.second};
const display=(value:string|null)=>value?local(value).replace('T',' '):'—';
const today=()=>local(new Date().toISOString()).slice(0,10);

export function AttendanceHistory({online}:{online:boolean}){
 const [query,setQuery]=useState(''),[start,setStart]=useState(today),[end,setEnd]=useState(today),[page,setPage]=useState(1);
 const [revision,setRevision]=useState(0),[report,setReport]=useState<Report>(),[edit,setEdit]=useState<Edit>();
 const [error,setError]=useState(''),[message,setMessage]=useState(''),[busy,setBusy]=useState(false);
 const submitting=useRef(false);
 useEffect(()=>{
  const controller=new AbortController();
  setReport(undefined);setError('');
  if(!online)return;
  fetch('/sat/api/employees/attendance-history?'+new URLSearchParams({query,start,end,page:String(page)}),{credentials:'same-origin',cache:'no-store',signal:controller.signal})
   .then(async r=>{if(!r.ok||r.redirected||!r.headers.get('content-type')?.includes('application/json'))throw Error('Attendance report unavailable. Check dates, permissions or sign in.');return r.json() as Promise<Report>})
   .then(r=>{if(!controller.signal.aborted)setReport(r)})
   .catch(e=>{if(!controller.signal.aborted)setError(e.message)});
  return ()=>controller.abort();
 },[query,start,end,page,revision,online]);
 async function save(e:FormEvent<HTMLFormElement>){
  e.preventDefault();if(!edit||!report||!online||submitting.current)return;
  submitting.current=true;setBusy(true);setError('');setMessage('');
  try{
   const body=new URLSearchParams({csrf_token:report.csrf,attendance_id:String(edit.id),request_key:edit.key,reason:edit.reason,arrival:edit.arrival,departure:edit.departure});
   const r=await fetch('/sat/api/employees/attendance-history/correct',{method:'POST',credentials:'same-origin',cache:'no-store',body});
   if(r.redirected||!r.headers.get('content-type')?.includes('application/json'))throw Error('Correction not confirmed. Retry the same details.');
   const result=await r.json();
   if(!r.ok||result.reference!==edit.key||result.attendanceId!==edit.id)throw Error(result.error||'Correction not confirmed. Retry the same details.');
   setEdit(undefined);setMessage('Attendance corrected.');setRevision(n=>n+1);
  }catch(e){setError(e instanceof Error?e.message:'Correction not confirmed.')}
  finally{submitting.current=false;setBusy(false)}
 }
 return <div className="shell"><a className="skip-link" href="#main">Skip to content</a><aside><OperationsNav active="attendanceHistory"/><div className="nav-bottom"><a href="/web/session/logout?redirect=/sat/">Sign out</a></div></aside><main id="main" tabIndex={-1}>
 <header><h1>Attendance reports</h1><button className="secondary" disabled={!report||!!edit||busy} onClick={()=>window.print()}>Print current page</button></header>
 <section className="filters"><label>Search employee<input value={query} maxLength={100} disabled={busy||!!edit} onChange={e=>{setQuery(e.target.value);setPage(1)}}/></label><label>From<input type="date" value={start} disabled={busy||!!edit} onChange={e=>{setStart(e.target.value);setPage(1)}}/></label><label>To<input type="date" value={end} disabled={busy||!!edit} onChange={e=>{setEnd(e.target.value);setPage(1)}}/></label><button className="secondary" disabled={busy||!online} onClick={()=>setRevision(n=>n+1)}>Refresh</button></section>
 {!online&&<p role="status">No connection. Attendance changes are disabled.</p>}{error&&<p role="alert" className="error">{error}</p>}{message&&<p role="status">{message}</p>}
 {edit&&<form onSubmit={e=>void save(e)}><h2>Correct attendance — {edit.name}</h2><fieldset disabled={busy||!online||!report} style={{border:0,padding:0,margin:0}}><section className="filters"><label>Arrival (Sri Lanka)<input type="datetime-local" step="1" required value={edit.arrival} onChange={e=>setEdit({...edit,arrival:e.target.value})}/></label><label>Departure (Sri Lanka)<input type="datetime-local" step="1" value={edit.departure} onChange={e=>setEdit({...edit,departure:e.target.value})}/></label><label>Reason<input required maxLength={500} value={edit.reason} onChange={e=>setEdit({...edit,reason:e.target.value})}/></label></section><p className="small">Original attendance values and your reason are retained. Approved wages are not recalculated.</p><button type="submit" className="secondary">Save correction</button>{' '}<button type="button" className="secondary" onClick={()=>setEdit(undefined)}>Cancel</button></fieldset></form>}
 {report&&<><p>{report.start} to {report.end} · {report.count} matching attendance records · Asia/Colombo</p><p className="small">Records overlapping the selected days are included; worked hours are for the entire attendance, not prorated. Active and inactive employees are included.</p><ReportExport title="Attendance" filename={`attendance-page-${page}.csv`} headers={["Employee","Arrival (Colombo)","Departure (Colombo)","Worked hours"]} rows={report.rows.map(r=>[r.name,display(r.arrival),display(r.departure),r.departure?r.hours:null])}/><div className="table-wrap" role="region" aria-label="Attendance history" tabIndex={0}><table aria-label="Attendance history"><thead><tr><th>Employee</th><th>Arrival</th><th>Departure</th><th>Worked hours</th><th>Action</th></tr></thead><tbody>{report.rows.map(r=><tr key={r.id}><td>{r.name}</td><td>{display(r.arrival)}</td><td>{display(r.departure)}</td><td>{r.departure?r.hours.toFixed(2):'—'}</td><td><button className="secondary" aria-label={'Correct attendance '+r.name+' '+display(r.arrival)} disabled={!!edit||busy} onClick={()=>setEdit({id:r.id,name:r.name,arrival:local(r.arrival),departure:local(r.departure),reason:'',key:crypto.randomUUID()})}>Correct</button></td></tr>)}{!report.rows.length&&<tr><td colSpan={5}>No matching attendance.</td></tr>}</tbody></table></div>
 <div className="pagination"><button className="secondary" disabled={page===1||!!edit||busy} onClick={()=>setPage(n=>n-1)}>Previous</button><span>Page {page}</span><button className="secondary" disabled={page*50>=report.count||!!edit||busy} onClick={()=>setPage(n=>n+1)}>Next</button></div>
 <h2 style={{marginTop:24}}>Correction history for this page</h2><div className="table-wrap" role="region" aria-label="Correction history" tabIndex={0}><table><thead><tr><th>Employee</th><th>Recorded by / at</th><th>Reason</th><th>Original</th><th>Corrected</th></tr></thead><tbody>{report.audits.map(a=><tr key={a.id}><td>{report.rows.find(r=>r.id===a.attendanceId)?.name}</td><td>{a.actor}<br/>{display(a.recorded)}</td><td>{a.reason}</td><td>{display(a.beforeIn)}<br/>{display(a.beforeOut)}</td><td>{display(a.afterIn)}<br/>{display(a.afterOut)}</td></tr>)}{!report.audits.length&&<tr><td colSpan={5}>No corrections for this page.</td></tr>}</tbody></table></div>{report.auditTruncated&&<p className="small">Showing latest 500 corrections for this page.</p>}</>}
 {!report&&online&&!error&&<p role="status">Loading attendance…</p>}
 <style>{'@media print{aside,button,.filters,.pagination,.skip-link,form{display:none!important}.shell{display:block}main{padding:0;max-width:none}.table-wrap{overflow:visible}table{white-space:normal}th,td{padding:4px}}'}</style>
 </main></div>
}
