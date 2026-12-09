import {businessTimestamp} from '../../business-format';
import {ReportExport} from '../../components/ReportExport';
import {OperationsNav} from '../../components/OperationsNav';
import {useEffect, useRef, useState, type FormEvent} from 'react';
import {get, type Catalog, type Attribute, type Named, type StockResult} from '../../api';
import {stockQuery} from '../../domain';
import {executePending,loadPending,parseEntry,pendingKey,savePending,sendEntry,type Entry} from './intent';

interface Options {csrf:string; scope:string; canRelease:boolean; companyId:number; userId:number; employees:Named[]}
interface MaterialTransferOptions {configured:boolean;stage:string;materials:(Named&{unit:string;stock:number;staged:number})[];rows:(Named&{date:string;direction:string;quantity:number;unit:string;employee:string;reference:string})[];more:boolean}
interface Material extends Named {unit:string; expected:number}
interface Batch {
 id:number; name:string; date:string; product:string; employee:string; warehouse:string; lot:string;
 produced:number; rejected:number; damaged:number; saleable:number; released:boolean;
 materials:{name:string; unit:string; quantity:number}[];
}
async function post<T>(path:string, csrf:string, values:Record<string,string>):Promise<T> {
 const response=await fetch('/sat/api/production/'+path,{
  method:'POST', credentials:'same-origin', cache:'no-store',
  body:new URLSearchParams({...values,csrf_token:csrf}), headers:{Accept:'application/json'},
 });
 if(response.redirected || !response.headers.get('content-type')?.includes('application/json'))
  throw new Error('Request not confirmed. Sign in or reconnect, then retry.');
 const data=await response.json();
 if(!response.ok) throw new Error(typeof data.error==='string'?data.error:'Request not confirmed. Retry.');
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
 const [pending,setPending]=useState<Entry>();
 const [intentReady,setIntentReady]=useState(false);
 const [intentError,setIntentError]=useState('');
 const [busy,setBusy]=useState(false);
 const [quality,setQuality]=useState<Record<number,{rejected:string;damaged:string}>>({});
 const writing=useRef(false);
 const [error,setError]=useState('');
 const [message,setMessage]=useState('');
 const [page,setPage]=useState(1);
 const [reportDay,setReportDay]=useState('');
 const [damageQty,setDamageQty]=useState<Record<number,string>>({});
 const [damageSources,setDamageSources]=useState<Record<number,{locationId:number;packageId:number;name:string;available:number}[]>>({});
 const [damageSource,setDamageSource]=useState<Record<number,string>>({});
 async function loadDamageSources(batchId:number){
  try{
   const result=await get<{rows:{locationId:number;packageId:number;name:string;available:number}[]}>(`/sat/api/production/damage-locations/${batchId}`);
   setDamageSources(old=>({...old,[batchId]:result.rows}));
  }catch(e){setError(e instanceof Error?e.message:'Could not load batch locations.')}
 }
 const [variantPage,setVariantPage]=useState(1);
 const [history,setHistory]=useState<{rows:Batch[];count:number}>();
 const [refresh,setRefresh]=useState(0);
 const [transferWarehouse,setTransferWarehouse]=useState(0),[transferOptions,setTransferOptions]=useState<MaterialTransferOptions>();
 const [transferMaterial,setTransferMaterial]=useState(0),[transferEmployee,setTransferEmployee]=useState(0);
 const [transferDirection,setTransferDirection]=useState<'issue'|'return'>('issue'),[transferQty,setTransferQty]=useState('');
 const [transferPage,setTransferPage]=useState(1);
 useEffect(()=>{
  setTransferOptions(undefined);
  if(!transferWarehouse)return;
  const c=new AbortController();
  get<MaterialTransferOptions>('/sat/api/production/material-transfers?'+new URLSearchParams({warehouse_id:String(transferWarehouse),page:String(transferPage)}),c.signal)
   .then(r=>{if(!c.signal.aborted)setTransferOptions(r)}).catch(e=>{if(!c.signal.aborted)setError(e.message)});
  return ()=>c.abort();
 },[transferWarehouse,transferPage,refresh]);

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
  get<{rows:Batch[];count:number}>('/sat/api/production/history?'+new URLSearchParams({page:String(page),day:reportDay}),c.signal)
   .then(r=>{if(!c.signal.aborted)setHistory(r)})
   .catch(e=>{if(!c.signal.aborted)setError(e.message)});
  return ()=>c.abort();
 },[page,refresh,reportDay]);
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

 const scope=options?.scope, companyId=options?.companyId, userId=options?.userId;
 useEffect(()=>{
  setIntentReady(false);setPending(undefined);setIntentError('');
  if(!scope||!companyId||!userId)return;
  const activeScope=scope;
  function recover(){
   try{
    const saved=loadPending(localStorage,activeScope);
    if(saved&&(saved.companyId!==companyId||saved.userId!==userId))throw Error('Wrong account');
    setPending(saved);setIntentReady(true);setIntentError('');
   }catch{
    setIntentReady(false);setIntentError('Production request storage is unavailable or invalid. Contact Management before entering another batch.');
   }
  }
  // Migrate an unresolved entry from the old tab-only storage without discarding it.
  try{
   const legacy=sessionStorage.getItem('sat-production-pending-v1');
   if(legacy!==null){
    const entry=parseEntry(legacy);
    if(entry.companyId!==companyId||entry.userId!==userId)throw Error('Wrong account');
    if(!navigator.locks)throw Error('Locks unavailable');
    let active=true;
    void navigator.locks.request(pendingKey(activeScope),async()=>{
     if(!active)return;
     try{
      savePending(localStorage,activeScope,entry);
      sessionStorage.removeItem('sat-production-pending-v1');
      recover();
     }catch{setIntentError('An older pending entry needs Management review. Do not re-enter it.');}
    }).catch(()=>{if(active)setIntentError('Could not recover the older production entry.');});
    const changed=(event:StorageEvent)=>{if(event.key===null||event.key===pendingKey(activeScope))recover()};
    window.addEventListener('storage',changed);
    return()=>{active=false;window.removeEventListener('storage',changed)};
   }
  }catch{
   setIntentError('An older pending entry needs Management review. Sign in to the original account.');
   return;
  }
  recover();
  const changed=(event:StorageEvent)=>{if(event.key===null||event.key===pendingKey(activeScope))recover()};
  window.addEventListener('storage',changed);
  return()=>window.removeEventListener('storage',changed);
 },[scope,companyId,userId]);

 async function submit(entry:Entry){
  if(writing.current||!options||!intentReady)return;
  if(entry.companyId!==options.companyId||entry.userId!==options.userId){setError('Sign in to the original company and user to retry.');return}
  if(!navigator.onLine||!navigator.locks){setError('Reconnect using a supported secure browser before submitting.');return}
  writing.current=true;setBusy(true);setError('');setMessage('');
  const requestScope=options.scope;
  try{
   await navigator.locks.request(pendingKey(requestScope),{ifAvailable:true},async lock=>{
    if(!lock){setError('Another tab is processing a production entry. Retry after it finishes.');return}
    const existing=loadPending(localStorage,requestScope);
    if(existing&&JSON.stringify(existing)!==JSON.stringify(entry)){
     setPending(existing);setError('Retry the unresolved production entry first.');return;
    }
    try{
     const row=await executePending(localStorage,requestScope,entry,
      ()=>sendEntry(entry,options.csrf,requestScope),()=>setPending(entry));
     setPending(undefined);
     setMessage(entry.kind==='material-transfer'?`Material ${entry.direction} recorded.`:entry.kind==='damage'?`Damage recorded for ${row.name}.`:`Batch ${row.name} recorded. Check its quality status in history.`);
     if(entry.kind==='material-transfer'){setTransferQty('');setTransferPage(1)}
     if(entry.kind==='damage')setDamageQty(old=>({...old,[entry.batchId]:''}));
     setProduced('');setRejected('0');setDamaged('0');setPage(1);setRefresh(n=>n+1);
    }catch(e){
     setPending(loadPending(localStorage,requestScope));
     setError(e instanceof Error?e.message:'Production request not confirmed.');
    }
   });
  }catch{
   setIntentReady(false);setIntentError('Could not safely save or resolve the production entry. Refresh before continuing.');
  }finally{writing.current=false;setBusy(false)}
 }
 function recordDamage(batchId:number){
  if(!options?.canRelease||pending||!intentReady||!globalThis.crypto?.randomUUID)return;
  const quantity=Number(damageQty[batchId]);
  if(!Number.isSafeInteger(quantity)||quantity<=0){setError('Enter positive whole damaged pieces.');return}
  if(!confirm('Record this damage against the released batch lot?'))return;
  const source=damageSource[batchId]?.split(':').map(Number);
  void submit({kind:'damage',requestKey:crypto.randomUUID(),companyId:options.companyId,userId:options.userId,batchId,quantity,...(source?{locationId:source[0],packageId:source[1]}:{})});
 }
 function record(e:FormEvent){
  e.preventDefault();
  if(!ready||pending||!options||!intentReady||!materials.every(m=>actual[m.id]?.trim()))return;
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
 return <div className="shell"><a className="skip-link" href="#main-content">Skip to content</a><aside><OperationsNav active="production"/><div className="nav-bottom"><a href="/web/session/logout?redirect=/sat/">Sign out</a></div>
 </aside><main id="main-content" tabIndex={-1}><header><h1>Production</h1><button className="secondary" onClick={()=>setRefresh(n=>n+1)}>Refresh history</button></header>
 {error&&<p className="error" role="alert">{error}</p>}{message&&<p role="status">{message}</p>}
 {intentError&&<p role="alert" className="error">{intentError}</p>}
 {pending&&<section><p>A previous {pending.kind==='material-transfer'?'material transfer':pending.kind==='damage'?'damage request':`entry for ${pending.produced} pieces on ${pending.date}`} is not confirmed. Retry the same request before entering another batch.</p>
  <button className="secondary" disabled={busy||!options||!intentReady} onClick={()=>void submit(pending)}>Retry entry</button>
  <p className="small">The exact entry is kept on this browser profile after refresh or closing a tab. Retry it before entering another batch.</p></section>}
 {!catalog||!options?<p>Production access or configuration is unavailable.</p>:<form onSubmit={record}>
  <fieldset disabled={busy||!!pending||!intentReady} style={{border:0,padding:0,margin:0,minWidth:0}}>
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
 {catalog&&options&&<section style={{marginTop:32}}><h2>Material issue and return</h2>
 <label>Material warehouse<select value={transferWarehouse} onChange={e=>{setTransferWarehouse(+e.target.value);setTransferMaterial(0);setTransferPage(1)}}><option value={0}>Select warehouse</option>{catalog.warehouses.map(w=><option key={w.id} value={w.id}>{w.name}</option>)}</select></label>
 {transferOptions&&!transferOptions.configured&&<p>Configure a dedicated material staging location under warehouse stock in Management before using separate issue/return.</p>}
 {transferOptions?.configured&&<><p className="small">Staging: {transferOptions.stage}. These internal transfers do not consume materials; manufacturing records actual consumption separately.</p>
 <form onSubmit={e=>{e.preventDefault();if(!pending&&intentReady&&transferMaterial&&transferEmployee&&Number(transferQty)>0&&typeof globalThis.crypto?.randomUUID==='function')void submit({kind:'material-transfer',requestKey:crypto.randomUUID(),companyId:options.companyId,userId:options.userId,warehouseId:transferWarehouse,productId:transferMaterial,employeeId:transferEmployee,direction:transferDirection,quantity:Number(transferQty)})}}>
 <fieldset className="filters" disabled={busy||!!pending||!intentReady}>
 <label>Transfer direction<select value={transferDirection} onChange={e=>setTransferDirection(e.target.value==='return'?'return':'issue')}><option value="issue">Issue to staging</option><option value="return">Return from staging</option></select></label>
 <label>Raw material<select value={transferMaterial} required onChange={e=>setTransferMaterial(+e.target.value)}><option value={0} disabled>Select material</option>{transferOptions.materials.map(m=><option key={m.id} value={m.id}>{m.name} ({m.unit}) — {transferDirection==='issue'?m.stock:m.staged} available</option>)}</select></label>
 <label>Transfer employee<select value={transferEmployee} required onChange={e=>setTransferEmployee(+e.target.value)}><option value={0} disabled>Select employee</option>{options.employees.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
 <label>Transfer quantity<input type="number" min="0.000001" step="any" required value={transferQty} onChange={e=>setTransferQty(e.target.value)}/></label>
 <button type="submit">Record material transfer</button></fieldset></form>
 <div className="table-wrap" role="region" aria-label="Material issue and return history table" tabIndex={0}><table aria-label="Material issue and return history"><thead><tr><th>Material</th><th>Direction</th><th>Quantity</th><th>Employee</th><th>Recorded (Colombo)</th><th>Reference</th></tr></thead><tbody>{transferOptions.rows.map(row=><tr key={row.id}><td>{row.name}</td><td>{row.direction}</td><td>{row.quantity} {row.unit}</td><td>{row.employee}</td><td>{businessTimestamp(row.date)}</td><td>{row.reference}</td></tr>)}{!transferOptions.rows.length&&<tr><td colSpan={6}>No material transfers.</td></tr>}</tbody></table></div>
 <div className="pagination"><button className="secondary" disabled={transferPage===1} onClick={()=>setTransferPage(p=>p-1)}>Previous transfers</button><span>Page {transferPage}</span><button className="secondary" disabled={!transferOptions.more} onClick={()=>setTransferPage(p=>p+1)}>Next transfers</button></div></>}
 </section>}
 <section style={{marginTop:32}}><h2>Production history / daily report</h2>
 <label>Production report date<input type="date" value={reportDay} onChange={e=>{setHistory(undefined);setReportDay(e.target.value);setPage(1)}}/></label>
 {!history?<p role="status">Loading history…</p>:<><ReportExport title="Production" filename={`production-${reportDay||"current"}-page-${page}.csv`} headers={["Batch","Business date","Product","Warehouse","Employee","Lot","Produced","Rejected","Damaged","Saleable pieces","Materials","Quality"]} rows={history.rows.map(r=>[r.name,r.date,r.product,r.warehouse,r.employee,r.lot,r.produced,r.rejected,r.damaged,r.saleable,r.materials.map(m=>`${m.name}: ${m.quantity} ${m.unit}`).join("; "),r.released?"Released":"On hold"])}/><div className="table-wrap" role="region" aria-label="Production history table" tabIndex={0}><table aria-label="Production history"><thead><tr><th>Batch / date</th><th>Product / warehouse</th><th>Employee</th><th>Produced</th><th>Rejected</th><th>Damaged</th><th>Net good pieces</th><th>Materials</th><th>Quality</th></tr></thead><tbody>
 {history.rows.map(r=><tr key={r.id}><td>{r.name}<br/>{r.date}{r.lot&&<div className="small" style={{whiteSpace:'normal',overflowWrap:'anywhere',maxWidth:200}}>Lot: {r.lot}</div>}</td><td>{r.product}<br/>{r.warehouse}</td><td>{r.employee}</td><td>{r.produced}</td><td>{r.rejected}</td><td>{r.damaged}</td><td>{r.saleable}</td><td>{r.materials.map((m,i)=><div key={i}>{m.name}: {m.quantity} {m.unit}</div>)}</td><td>{r.released?<><span>Released</span>{options?.canRelease&&<form onSubmit={e=>{e.preventDefault();recordDamage(r.id)}} style={{display:'grid',gap:6}}><button type="button" className="secondary" disabled={busy} onClick={()=>void loadDamageSources(r.id)}>Choose stock location</button>{damageSources[r.id]&&<label className="small">Damage location<select value={damageSource[r.id]||''} onChange={e=>setDamageSource(old=>({...old,[r.id]:e.target.value}))}><option value="">Warehouse stock (unpackaged)</option>{damageSources[r.id].map(s=><option key={s.locationId+':'+s.packageId} value={s.locationId+':'+s.packageId}>{s.name} · {s.available} available</option>)}</select></label>}<label className="small">Post-release damage<input aria-label={`Post-release damage for ${r.name}`} type="number" min="1" step="1" required value={damageQty[r.id]??''} onChange={e=>setDamageQty(old=>({...old,[r.id]:e.target.value}))}/></label><button type="submit" className="secondary" disabled={busy||!!pending||!intentReady}>Record damage</button></form>}</>:options?.canRelease?<form onSubmit={e=>{e.preventDefault();void release(r.id)}} style={{display:'grid',gap:6}}>
 <label className="small">Extra rejected<input aria-label={`Extra rejected for ${r.name}`} type="number" min="0" step="1" required disabled={busy} value={quality[r.id]?.rejected??'0'} onChange={e=>setQuality(old=>({...old,[r.id]:{rejected:e.target.value,damaged:old[r.id]?.damaged??'0'}}))}/></label>
 <label className="small">Extra damaged<input aria-label={`Extra damaged for ${r.name}`} type="number" min="0" step="1" required disabled={busy} value={quality[r.id]?.damaged??'0'} onChange={e=>setQuality(old=>({...old,[r.id]:{damaged:e.target.value,rejected:old[r.id]?.rejected??'0'}}))}/></label>
 <button className="secondary" disabled={busy} type="submit">Release quality</button></form>:'On hold'}</td></tr>)}
 {!history.rows.length&&<tr><td colSpan={9}>No production recorded.</td></tr>}</tbody></table></div>
 <div className="pagination"><button className="secondary" disabled={page===1} onClick={()=>setPage(n=>n-1)}>Previous</button><span>Page {page}</span><button className="secondary" disabled={page*50>=history.count} onClick={()=>setPage(n=>n+1)}>Next</button></div></>}
 </section></main></div>
}
