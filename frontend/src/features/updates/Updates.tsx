import {useEffect,useState} from 'react';
import {get} from '../../api';

interface UpdateStatus {
 installed:string; available?:string; desktop?:string; channel?:string; policy?:string;
 maintenance_hour_utc?:number; status:string; decision?:string; checked_at?:string;
 notes?:string; security?:boolean; migration_required?:boolean; last_successful_backup?:string;
 history:{time:string;status:string;available?:string}[];
}
const labels:Record<string,string>={'not-configured':'Host update status unavailable','checked':'Release checked',
 'current':'Up to date','approval-required':'Approval required','manual-migration':'Migration approval required',
 'outside-maintenance':'Outside maintenance window','not-security':'Not a security release',
 'apply':'Approved','downloading':'Downloading','updating':'Updating','installed':'Installed','failed':'Update failed or refused'};
const statusText=(value:string)=>labels[value]||value;
const date=(value?:string)=>value?new Date(value).toLocaleString('en-LK',{timeZone:'Asia/Colombo'}):'Not reported';
export function Updates({online,generation}:{online:boolean;generation:number}){
 const [data,setData]=useState<UpdateStatus>();
 const [error,setError]=useState('');
 const [retry,setRetry]=useState(0);
 useEffect(()=>{
  setData(undefined);setError('');
  if(!online)return;
  const controller=new AbortController();
  get<UpdateStatus>('/sat/api/updates',controller.signal).then(value=>{
   if(!controller.signal.aborted)setData(value);
  }).catch((e:unknown)=>{if(!controller.signal.aborted)setError(e instanceof Error?e.message:'Could not read update status.');});
  return()=>controller.abort();
 },[online,generation,retry]);
 return <>
  <header><h1>Updates</h1><button className="secondary" disabled={!online} onClick={()=>setRetry(v=>v+1)}>Refresh status</button></header>
  {error&&<p role="alert" className="error">{error}</p>}
  {online&&!data&&!error&&<p role="status">Loading update status…</p>}
  {data&&online&&<>
   <div className="table-wrap" role="region" aria-label="Update status" tabIndex={0}><table><tbody>
    <tr><th scope="row">Installed server version</th><td>{data.installed}</td></tr>
    <tr><th scope="row">Available version</th><td>{data.available||'Not reported'}</td></tr>
    <tr><th scope="row">Desktop release</th><td>{data.desktop||'Not reported'}</td></tr>
    <tr><th scope="row">Channel</th><td>{data.channel||'Not reported'}</td></tr>
    <tr><th scope="row">Policy</th><td>{data.policy||'Not reported'}</td></tr>
    <tr><th scope="row">Maintenance schedule</th><td>{data.maintenance_hour_utc==null?'Not reported':String(data.maintenance_hour_utc).padStart(2,'0')+':00–'+String(data.maintenance_hour_utc).padStart(2,'0')+':59 UTC'}</td></tr>
    <tr><th scope="row">Status</th><td>{statusText(data.status)}{data.status==='checked'&&data.decision?' — '+statusText(data.decision):''}</td></tr>
    <tr><th scope="row">Last host report</th><td>{date(data.checked_at)}</td></tr>
    <tr><th scope="row">Last successful backup</th><td>{date(data.last_successful_backup)}</td></tr>
    <tr><th scope="row">Database migration</th><td>{data.migration_required==null?'Not reported':data.migration_required?'Required — manual approval':'Not required'}</td></tr>
    <tr><th scope="row">Security release</th><td>{data.security==null?'Not reported':data.security?'Yes':'No'}</td></tr>
   </tbody></table></div>
   <h2>Release notes</h2><p style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{data.notes||'No verified release notes reported.'}</p>
   <p className="small">Deployment approvals and scheduling are managed by the authorized host operator. This screen reads host status only.</p>
   <h2>Update history</h2>
   <div className="table-wrap" role="region" aria-label="Update history" tabIndex={0}><table><thead><tr><th>Time (Sri Lanka)</th><th>Version</th><th>Status</th></tr></thead><tbody>
    {[...data.history].reverse().map((item,i)=><tr key={item.time+i}><td>{date(item.time)}</td><td>{item.available||'—'}</td><td>{statusText(item.status)}</td></tr>)}
    {!data.history.length&&<tr><td colSpan={3}>No update history reported.</td></tr>}
   </tbody></table></div>
  </>}
 </>;
}
