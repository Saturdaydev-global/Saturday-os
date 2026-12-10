import React,{useEffect,useState} from 'react';
import {createRoot} from 'react-dom/client';
import {AppShell} from './core/components/AppShell';
import {get} from './core/api';
import './core/style.css';

type Entry={id:number;name:string;sat_reference_label:string};
function Report(){
 const [rows,setRows]=useState<Entry[]>();
 const [error,setError]=useState('');
 const [refresh,setRefresh]=useState(0);
 const [online,setOnline]=useState(navigator.onLine);
 useEffect(()=>{
  const changed=()=>{setOnline(navigator.onLine);setRows(undefined);setRefresh(n=>n+1);};
  window.addEventListener('online',changed);window.addEventListener('offline',changed);
  document.addEventListener('visibilitychange',changed);
  window.addEventListener('pageshow',changed);
  return()=>{window.removeEventListener('online',changed);window.removeEventListener('offline',changed);
   document.removeEventListener('visibilitychange',changed);window.removeEventListener('pageshow',changed);};
 },[]);
 useEffect(()=>{
  setRows(undefined);setError('');
  if(!online||document.hidden)return;
  const controller=new AbortController();
  get<{rows:Entry[]}>('/sat/api/extensions/reference',controller.signal)
   .then(data=>{if(!controller.signal.aborted)setRows(data.rows)})
   .catch((e:unknown)=>{if(!controller.signal.aborted)setError(e instanceof Error?e.message:'Report unavailable')});
  return()=>controller.abort();
 },[online,refresh]);
 return <AppShell offline={!online} active="extension:reference">
  <header><h1>Reference report</h1><button className="secondary" disabled={!online} onClick={()=>{setRows(undefined);setRefresh(n=>n+1)}}>Refresh</button></header>
  {error&&<p className="error" role="alert">{error}</p>}
  {online&&!rows&&!error&&<p role="status">Loading…</p>}
  {online&&rows&&<div className="table-wrap" role="region" aria-label="Reference report" tabIndex={0}>
   <table><thead><tr><th>Contact</th><th>Reference label</th></tr></thead><tbody>
    {rows.map(row=><tr key={row.id}><td>{row.name}</td><td>{row.sat_reference_label}</td></tr>)}
    {!rows.length&&<tr><td colSpan={2}>No reference contacts.</td></tr>}
   </tbody></table></div>}
 </AppShell>;
}
createRoot(document.getElementById('root')!).render(<Report/>);
