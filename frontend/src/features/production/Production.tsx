import {useEffect, useRef, useState, type FormEvent} from 'react';
import {get, type Catalog, type Attribute, type Named, type StockResult} from '../../api';
import {stockQuery} from '../../domain';

interface Options {csrf:string; canRelease:boolean; companyId:number; userId:number; employees:Named[]}
interface Material extends Named {unit:string; expected:number}
interface Batch {
 id:number; name:string; date:string; product:string; employee:string; warehouse:string; lot:string;
 produced:number; rejected:number; damaged:number; saleable:number; released:boolean;
 materials:{name:string; unit:string; quantity:number}[];
}
interface Entry {
 requestKey:string; companyId:number; userId:number; date:string; productId:number; warehouseId:number; employeeId:number;
 produced:number; rejected:number; damaged:number; materials:Record<string,number>;
}

const pendingKey='sat-production-pending-v1';
function readPending():Entry|undefined {
 try {
  const value=JSON.parse(sessionStorage.getItem(pendingKey)??'null');
  return value && typeof value.requestKey==='string' ? value : undefined;
 } catch {return undefined}
}

class RequestError extends Error {
 constructor(message:string, readonly recordedFalse:boolean){super(message)}
}

async function post<T>(path:string, csrf:string, values:Record<string,string>):Promise<T> {
 const response=await fetch('/sat/api/production/'+path,{
  method:'POST', credentials:'same-origin', cache:'no-store',
  body:new URLSearchParams({...values,csrf_token:csrf}), headers:{Accept:'application/json'},
 });
 if(response.redirected || !response.headers.get('content-type')?.includes('application/json'))
  throw new Error('Request not confirmed. Sign in or reconnect, then retry.');
 const data=await response.json();
 if(!response.ok) throw new RequestError(typeof data.error==='string'?data.error:'Request not confirmed. Retry.',data.recorded===false);
 return data as T;
}

export function Production(){
 const [catalog,setCatalog]=useState<Catalog>();
 const [options,setOptions]=useState<Options>();
 const [template,setTemplate]=useState(0);
 const [warehouse,setWarehouse]=useState(0);
 const [employee,setEmployee]=useState(0);
 const [attributes,setAttributes]=useState<Attribute[]>([]);
 const [filters,setFilters]=useState<Record<number,number>>({});
 const [variants,setVariants]=useState<StockResult>();
 const [product,setProduct]=useState(0);
 const [produced,setProduced]=useState('');
 const [rejected,setRejected]=useState('0');
 const [damaged,setDamaged]=useState('0');
 const [date,setDate]=useState(()=>new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Colombo',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date()));
 const [materials,setMaterials]=useState<Material[]>([]);
 const [actual,setActual]=useState<Record<number,string>>({});
 const [ready,setReady]=useState(false);
 const [pending,setPending]=useState<Entry|undefined>(readPending);
 const [busy,setBusy]=useState(false);
 const [quality,setQuality]=useState<Record<number,{rejected:string;damaged:string}>>({});
 const writing=useRef(false);
 const [error,setError]=useState('');
 const [message,setMessage]=useState('');
 const [page,setPage]=useState(1);
 const [variantPage,setVariantPage]=useState(1);
 const [history,setHistory]=useState<{rows:Batch[];count:number}>();
 const [refresh,setRefresh]=useState(0);

 useEffect(()=>{
  const c=new AbortController();
  Promise.all([get<Catalog>('/sat/api/catalog',c.signal),get<Options>('/sat/api/production/options',c.signal)])
   .then(([a,b])=>{if(!c.signal.aborted){setCatalog(a);setOptions(b)}})
   .catch(e=>{if(!c.signal.aborted)setError(e.message)});
  return ()=>c.abort();
 },[]);
 useEffect(()=>{
  const c=new AbortController();
  setHistory(undefined);
  get<{rows:Batch[];count:number}>(`/sat/api/production/history?page=${page}`,c.signal)
   .then(r=>{if(!c.signal.aborted)setHistory(r)})
   .catch(e=>{if(!c.signal.aborted)setError(e.message)});
  return ()=>c.abort();
 },[page,refresh]);
 useEffect(()=>{
  setAttributes([]);setFilters({});setVariants(undefined);setProduct(0);setVariantPage(1);
  if(!template)return;
  const c=new AbortController();
  get<{attributes:Attribute[]}>(`/sat/api/attributes?template_id=${template}`,c.signal)
   .then(r=>{if(!c.signal.aborted)setAttributes(r.attributes)})
   .catch(e=>{if(!c.signal.aborted)setError(e.message)});
  return ()=>c.abort();
 },[template]);
 useEffect(()=>{
  setVariants(undefined);setProduct(0);
  if(!template||!warehouse)return;
  const c=new AbortController();
  get<StockResult>(stockQuery(template,warehouse,filters,variantPage),c.signal)
   .then(r=>{if(!c.signal.aborted)setVariants(r)})
   .catch(e=>{if(!c.signal.aborted)setError(e.message)});
  return ()=>c.abort();
 },[template,warehouse,filters,variantPage]);
 useEffect(()=>{
  setReady(false);setMaterials([]);setActual({});
  if(!product||!warehouse||!Number.isInteger(Number(produced))||Number(produced)<=0)return;
  const c=new AbortController();
  const params=new URLSearchParams({product_id:String(product),warehouse_id:String(warehouse),produced});
  fetch('/sat/api/production/materials?'+params,{signal:c.signal,credentials:'same-origin',cache:'no-store'})
   .then(async r=>{const data=await r.json();if(!r.ok)throw new Error(data.error||'Could not load materials.');return data as {rows:Material[]}})
   .then(r=>{if(!c.signal.aborted){setMaterials(r.rows);setActual(Object.fromEntries(r.rows.map(m=>[m.id,''])));setReady(true)}})
   .catch(e=>{if(!c.signal.aborted)setError(e.message)});
  return ()=>c.abort();
 },[product,warehouse,produced]);

 async function submit(entry:Entry){
  if(writing.current||!options)return;
  if(entry.companyId!==options.companyId||entry.userId!==options.userId){setError('Sign in to the original company and user to retry.');return}
  writing.current=true;setBusy(true);setError('');setMessage('');
  try {
   sessionStorage.setItem(pendingKey,JSON.stringify(entry));setPending(entry);
   const row=await post<Batch>('record',options.csrf,{payload:JSON.stringify(entry)});
   sessionStorage.removeItem(pendingKey);setPending(undefined);
   setMessage(`Batch ${row.name} recorded. Awaiting quality release.`);
   setProduced('');setRejected('0');setDamaged('0');setPage(1);setRefresh(n=>n+1);
  } catch(e){
   if(e instanceof RequestError&&e.recordedFalse){sessionStorage.removeItem(pendingKey);setPending(undefined)}
   setError(e instanceof Error?e.message:'Production request not confirmed.')
  }
  finally{writing.current=false;setBusy(false)}
 }
 function record(e:FormEvent){
  e.preventDefault();
  if(!ready||pending||!options||!materials.every(m=>actual[m.id]?.trim()))return;
  if(Number(rejected)+Number(damaged)>Number(produced)){setError('Losses cannot exceed production.');return}
  if(!globalThis.crypto?.randomUUID){setError('Production entry requires HTTPS or localhost.');return}
  void submit({requestKey:crypto.randomUUID(),companyId:options.companyId,userId:options.userId,date,productId:product,warehouseId:warehouse,employeeId:employee,
   produced:Number(produced),rejected:Number(rejected),damaged:Number(damaged),
   materials:Object.fromEntries(materials.map(m=>[String(m.id),Number(actual[m.id])]))});
 }
 async function release(id:number){
  if(writing.current||!options)return;
  writing.current=true;setBusy(true);setError('');setMessage('');
  const losses=quality[id]??{rejected:'0',damaged:'0'};
  try{const row=await post<Batch>('release',options.csrf,{batch_id:String(id),additional_rejected:losses.rejected,additional_damaged:losses.damaged});
   setMessage(`Batch ${row.name}: ${row.saleable} saleable pieces released.`);setRefresh(n=>n+1)}
  catch(e){setError(e instanceof Error?e.message:'Release not confirmed. Retry the same batch.')}
  finally{writing.current=false;setBusy(false)}
 }
 return <div className="shell"><aside><div className="nav-title">Operations</div>
  <a className="nav" href="/sat/">Stock finder</a><a className="nav active" aria-current="page" href="/sat/?production=1">Production</a>
  <a className="nav" href="/odoo">Management ↗</a><div className="nav-bottom"><a href="/web/session/logout?redirect=/sat/">Sign out</a></div>
 </aside><main><header><h1>Production</h1><button className="secondary" onClick={()=>setRefresh(n=>n+1)}>Refresh history</button></header>
 {error&&<p className="error" role="alert">{error}</p>}{message&&<p role="status">{message}</p>}
 {pending&&<section><p>A previous entry for {pending.produced} pieces on {pending.date} is not confirmed. Retry the same request before entering another batch.</p>
  <button className="secondary" disabled={busy||!options} onClick={()=>void submit(pending)}>Retry entry</button>
  <p className="small">A confirmed validation rejection unlocks the form. For an unknown result, retry the original request.</p></section>}
 {!catalog||!options?<p>Production access or configuration is unavailable.</p>:<form onSubmit={record}>
  <fieldset disabled={busy||!!pending} style={{border:0,padding:0,margin:0,minWidth:0}}>
   <section className="filters">
    <label>Date<input type="date" required value={date} onChange={e=>setDate(e.target.value)}/></label>
    <label>Warehouse<select required value={warehouse} onChange={e=>{setWarehouse(+e.target.value);setProduct(0);setReady(false);setVariantPage(1)}}><option value={0} disabled>Select warehouse</option>{catalog.warehouses.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
    <label>Product family<select required value={template} onChange={e=>{setTemplate(+e.target.value);setProduct(0);setReady(false);setAttributes([]);setFilters({});setVariants(undefined)}}><option value={0} disabled>Select family</option>{catalog.templates.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
    {attributes.map(a=><label key={a.id}>{a.name}<select value={filters[a.id]||0} onChange={e=>{setProduct(0);setReady(false);setVariantPage(1);setFilters(old=>({...old,[a.id]:+e.target.value}))}}><option value={0}>All</option>{a.values.map(v=><option key={v.id} value={v.id}>{v.name}</option>)}</select></label>)}
    <label>Variant<select required value={product} onChange={e=>{setProduct(+e.target.value);setReady(false)}}><option value={0} disabled>Select variant</option>{variants?.rows.map(v=><option key={v.id} value={v.id}>{v.name}</option>)}</select></label>
    {variants&&variants.count>variants.pageSize&&<div><button type="button" className="secondary" disabled={variantPage===1} onClick={()=>setVariantPage(n=>n-1)}>Previous variants</button> <button type="button" className="secondary" disabled={variantPage*variants.pageSize>=variants.count} onClick={()=>setVariantPage(n=>n+1)}>Next variants</button></div>}
    <label>Responsible employee<select required value={employee} onChange={e=>setEmployee(+e.target.value)}><option value={0} disabled>Select employee</option>{options.employees.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
    <label>Produced pieces<input required type="number" min="1" max="10000000" step="1" value={produced} onChange={e=>{setProduced(e.target.value);setReady(false)}}/></label>
    <label>Rejected pieces<input required type="number" min="0" step="1" value={rejected} onChange={e=>setRejected(e.target.value)}/></label>
    <label>Damaged pieces<input required type="number" min="0" step="1" value={damaged} onChange={e=>setDamaged(e.target.value)}/></label>
   </section>
   <h2>Actual material consumption</h2>
   {materials.length>0&&<section className="filters">{materials.map(m=><label key={m.id}>{m.name} ({m.unit})<span className="small">BOM: {m.expected}</span><input required type="number" min="0" step="any" value={actual[m.id]??''} onChange={e=>setActual(old=>({...old,[m.id]:e.target.value}))}/></label>)}</section>}
   {!ready&&<p className="small">Select a variant, warehouse and produced quantity to load its BOM.</p>}
   <button className="secondary" disabled={!ready||!employee||busy} type="submit">Record production</button>
  </fieldset>
 </form>}
 <section style={{marginTop:32}}><h2>Production history</h2>
 {!history?<p role="status">Loading history…</p>:<><div className="table-wrap"><table><thead><tr><th>Batch / date</th><th>Product / warehouse</th><th>Employee</th><th>Produced</th><th>Rejected</th><th>Damaged</th><th>Released</th><th>Materials</th><th>Quality</th></tr></thead><tbody>
 {history.rows.map(r=><tr key={r.id}><td>{r.name}<br/>{r.date}{r.lot&&<div className="small" style={{whiteSpace:'normal',overflowWrap:'anywhere',maxWidth:200}}>Lot: {r.lot}</div>}</td><td>{r.product}<br/>{r.warehouse}</td><td>{r.employee}</td><td>{r.produced}</td><td>{r.rejected}</td><td>{r.damaged}</td><td>{r.saleable}</td><td>{r.materials.map((m,i)=><div key={i}>{m.name}: {m.quantity} {m.unit}</div>)}</td><td>{r.released?'Released':options?.canRelease?<form onSubmit={e=>{e.preventDefault();void release(r.id)}} style={{display:'grid',gap:6}}>
 <label className="small">Extra rejected<input aria-label={`Extra rejected for ${r.name}`} type="number" min="0" step="1" required disabled={busy} value={quality[r.id]?.rejected??'0'} onChange={e=>setQuality(old=>({...old,[r.id]:{rejected:e.target.value,damaged:old[r.id]?.damaged??'0'}}))}/></label>
 <label className="small">Extra damaged<input aria-label={`Extra damaged for ${r.name}`} type="number" min="0" step="1" required disabled={busy} value={quality[r.id]?.damaged??'0'} onChange={e=>setQuality(old=>({...old,[r.id]:{damaged:e.target.value,rejected:old[r.id]?.rejected??'0'}}))}/></label>
 <button className="secondary" disabled={busy} type="submit">Release quality</button></form>:'On hold'}</td></tr>)}
 {!history.rows.length&&<tr><td colSpan={9}>No production recorded.</td></tr>}</tbody></table></div>
 <div className="pagination"><button className="secondary" disabled={page===1} onClick={()=>setPage(n=>n-1)}>Previous</button><span>Page {page}</span><button className="secondary" disabled={page*50>=history.count} onClick={()=>setPage(n=>n+1)}>Next</button></div></>}
 </section></main></div>
}
