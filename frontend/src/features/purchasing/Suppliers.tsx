import {businessTimestamp} from '../../business-format';
import {useEffect,useState,useRef,type FormEvent} from 'react';
import {get,type Named} from '../../api';

type Supplier=Named&{phone:string;email:string;canEdit:boolean};
type Material=Named&{unit:string};
type Purchase=Named&{date:string;supplier:string;state:string;reference:string;total:number;currency:string;invoiceState:string;lines:{name:string;unit:string;quantity:number;received:number;unitPrice:number}[];receipts:(Named&{state:string})[]};
type Options={csrf:string;scope:string;canCreate:boolean;suppliers:Supplier[];moreSuppliers:boolean;materials:Material[];moreMaterials:boolean};
type Pending={action:'supplier'|'edit'|'purchase';payload:Record<string,unknown>&{requestKey:string}};
type Item={productId:number;name:string;unit:string;quantity:string;price:string};
const today=()=>new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Colombo',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
export function Suppliers({warehouseId,onPurchase}:{warehouseId:number;onPurchase:()=>void}){
 const [options,setOptions]=useState<Options>(),[search,setSearch]=useState(''),[page,setPage]=useState(1);
 const [materialSearch,setMaterialSearch]=useState(''),[materialPage,setMaterialPage]=useState(1);
 const [selected,setSelected]=useState<Supplier>(),[history,setHistory]=useState<{supplier:Supplier;orders:Purchase[];more:boolean}>(),[historyPage,setHistoryPage]=useState(1);
 const [name,setName]=useState(''),[phone,setPhone]=useState(''),[email,setEmail]=useState(''),[editing,setEditing]=useState(false);
 const [ordered,setOrdered]=useState(today),[expected,setExpected]=useState(today),[reference,setReference]=useState('');
 const [items,setItems]=useState<Item[]>([]),[material,setMaterial]=useState(0);
 const [pending,setPending]=useState<Pending>(),[ready,setReady]=useState(false),[busy,setBusy]=useState(false);
 const [refresh,setRefresh]=useState(0),[error,setError]=useState(''),[message,setMessage]=useState('');
 const writing=useRef(false);
 const storageKey=options?'sat.suppliers.pending.v1:'+options.scope:'';
 const blocked=busy||!ready||!!pending;
 useEffect(()=>{
  const c=new AbortController();
  get<Options>('/sat/api/purchasing/suppliers?'+new URLSearchParams({search,page:String(page),material:materialSearch,material_page:String(materialPage)}),c.signal)
  .then(data=>{if(c.signal.aborted)return;setOptions(data);try{
   const raw=localStorage.getItem('sat.suppliers.pending.v1:'+data.scope);
   if(raw){const value=JSON.parse(raw) as Pending;if(!['supplier','edit','purchase'].includes(value.action)||!value.payload||typeof value.payload.requestKey!=='string')throw Error('Invalid pending request');setPending(value)}else setPending(undefined);
   setReady(true)
  }catch{setReady(false);setError('Cannot safely recover a pending supplier request. Contact Management.')}})
  .catch(e=>{if(!c.signal.aborted)setError(e.message)});
  return()=>c.abort()
 },[search,page,materialSearch,materialPage,refresh]);
 useEffect(()=>{
  const c=new AbortController();setHistory(undefined);
  if(!selected)return;
  get<{supplier:Supplier;orders:Purchase[];more:boolean}>('/sat/api/purchasing/supplier-history?'+new URLSearchParams({supplier_id:String(selected.id),page:String(historyPage)}),c.signal)
   .then(data=>{if(!c.signal.aborted)setHistory(data)}).catch(e=>{if(!c.signal.aborted)setError(e.message)});
  return()=>c.abort()
 },[selected,historyPage,refresh]);
 function choose(s:Supplier){setSelected(s);setEditing(false);setHistoryPage(1);setItems([]);setMessage('');}
 function edit(){if(!selected)return;setName(selected.name);setPhone(selected.phone);setEmail(selected.email);setEditing(true)}
 function add(){const m=options?.materials.find(x=>x.id===material);if(!m||items.some(x=>x.productId===m.id))return;setItems(old=>[...old,{productId:m.id,name:m.name,unit:m.unit,quantity:'',price:''}]);setMaterial(0)}
 function change(id:number,field:'quantity'|'price',value:string){setItems(old=>old.map(row=>row.productId===id?{...row,[field]:value}:row))}
 async function submit(entry:Pending){
  if(!options||!ready||writing.current)return;
  if(!navigator.onLine||!navigator.locks){setError('Reconnect using a secure supported browser.');return}
  writing.current=true;setBusy(true);setMessage('');setError('');
  try{
   await navigator.locks.request(storageKey,{ifAvailable:true},async lock=>{
    if(!lock)throw Error('Another tab is processing a supplier request.');
    const previous=localStorage.getItem(storageKey),raw=JSON.stringify(entry);
    if(previous&&previous!==raw){setPending(JSON.parse(previous));throw Error('Retry the original request first.')}
    localStorage.setItem(storageKey,raw);if(localStorage.getItem(storageKey)!==raw)throw Error('Could not safely save the request.');setPending(entry);
    const response=await fetch('/sat/api/purchasing/supplier-write/'+entry.action,{method:'POST',credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'},body:new URLSearchParams({csrf_token:options.csrf,scope:options.scope,payload:JSON.stringify(entry.payload)})});
    if(response.redirected||!response.headers.get('content-type')?.includes('application/json'))throw Error('Unconfirmed request. Retry the same entry.');
    const data=await response.json();const matches=data.scope===options.scope&&data.requestKey===entry.payload.requestKey;
    if(!response.ok){if(!previous&&matches&&data.recorded===false){localStorage.removeItem(storageKey);setPending(undefined)}throw Error(data.error||'Request not confirmed. Retry.')}
    if(!matches||data.recorded!==true||!Number.isSafeInteger(data.result?.id))throw Error('Unconfirmed request. Retry.');
    localStorage.removeItem(storageKey);setPending(undefined);setRefresh(n=>n+1);
    if(entry.action==='purchase'){setMessage(`Purchase ${data.result.name} · ${data.result.state==='to approve'?'Awaiting native approval':'Confirmed'} · ${data.result.currency} ${Number(data.result.total).toFixed(2)}`);setItems([]);setReference('');onPurchase()}
    else{choose(data.result as Supplier);setName('');setPhone('');setEmail('');setMessage('Supplier saved.')}
   });
  }catch(e){setError(e instanceof Error?e.message:'Request not confirmed.')}
  finally{writing.current=false;setBusy(false)}
 }
 function send(e:FormEvent,action:Pending['action'],values:Record<string,unknown>){e.preventDefault();if(blocked||!globalThis.crypto?.randomUUID)return;void submit({action,payload:{...values,requestKey:crypto.randomUUID()}})}
 return <section style={{marginTop:24}}><h2>Suppliers and purchase orders</h2>
 {error&&<p role="alert" className="error">{error}</p>}{message&&<p role="status">{message}</p>}
 {pending&&<p>Unconfirmed supplier or purchase request. <button type="button" disabled={busy||!ready} onClick={()=>void submit(pending)}>Retry saved supplier request</button></p>}
 {!options?<p>Loading suppliers…</p>:<>
 <div className="filters"><label>Find supplier<input value={search} onChange={e=>{setSearch(e.target.value);setPage(1)}}/></label>
 <label>Supplier<select disabled={blocked} value={selected?.id??0} onChange={e=>{const s=options.suppliers.find(x=>x.id===+e.target.value);if(s)choose(s)}}><option value={0} disabled>Select supplier</option>{selected&&!options.suppliers.some(x=>x.id===selected.id)&&<option value={selected.id}>{selected.name}</option>}{options.suppliers.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label></div>
 <div className="pagination"><button type="button" className="secondary" disabled={page===1} onClick={()=>setPage(n=>n-1)}>Previous suppliers</button><span>Page {page}</span><button type="button" className="secondary" disabled={!options.moreSuppliers} onClick={()=>setPage(n=>n+1)}>Next suppliers</button></div>
 {selected&&<p>{selected.name} · {selected.phone||'No phone'} · {selected.email||'No email'} {selected.canEdit&&<button type="button" disabled={blocked} className="secondary" onClick={edit}>Edit supplier</button>}</p>}
 {(options.canCreate||editing)&&<details open={editing||undefined}><summary>{editing?'Edit selected supplier':'New supplier'}</summary>
 <form onSubmit={e=>send(e,editing?'edit':'supplier',{name,phone,email,...(editing&&selected?{supplierId:selected.id,previous:{name:selected.name,phone:selected.phone,email:selected.email}}:{})})}><fieldset className="filters" disabled={blocked}>
 <label>Supplier name<input value={name} required maxLength={120} onChange={e=>setName(e.target.value)}/></label>
 <label>Supplier phone<input value={phone} maxLength={80} onChange={e=>setPhone(e.target.value)}/></label>
 <label>Supplier email<input type="email" value={email} maxLength={120} onChange={e=>setEmail(e.target.value)}/></label>
 <button type="submit">Save supplier</button>{editing&&<button type="button" className="secondary" onClick={()=>{setEditing(false);setName('');setPhone('');setEmail('')}}>Cancel edit</button>}</fieldset></form></details>}
 {selected&&<><h3>New purchase order for {selected.name}</h3>
 <form onSubmit={e=>send(e,'purchase',{warehouseId,supplierId:selected.id,date:ordered,expected,reference,items:items.map(x=>({productId:x.productId,quantity:Number(x.quantity),price:x.price}))})}>
 <fieldset className="filters" disabled={blocked}>
 <label>Purchase date<input type="date" required value={ordered} onChange={e=>setOrdered(e.target.value)}/></label>
 <label>Expected delivery<input type="date" required min={ordered} value={expected} onChange={e=>setExpected(e.target.value)}/></label>
 <label>Supplier reference<input value={reference} maxLength={120} onChange={e=>setReference(e.target.value)}/></label>
 <label>Find raw material<input value={materialSearch} onChange={e=>{setMaterialSearch(e.target.value);setMaterialPage(1);setMaterial(0)}}/></label>
 <label>Purchase material<select value={material} onChange={e=>setMaterial(+e.target.value)}><option value={0}>Select material</option>{options.materials.map(x=><option key={x.id} value={x.id}>{x.name} ({x.unit})</option>)}</select></label>
 <button type="button" className="secondary" disabled={materialPage===1} onClick={()=>{setMaterialPage(n=>n-1);setMaterial(0)}}>Previous materials</button><button type="button" className="secondary" disabled={!options.moreMaterials} onClick={()=>{setMaterialPage(n=>n+1);setMaterial(0)}}>Next materials</button>
 <button type="button" className="secondary" disabled={!material||items.length>=50||items.some(x=>x.productId===material)} onClick={add}>Add material</button>
 </fieldset>
 <fieldset disabled={blocked} style={{border:0,padding:0,minWidth:0}}><div className="table-wrap" role="region" aria-label="Purchase lines table" tabIndex={0}><table aria-label="Purchase lines"><thead><tr><th>Material</th><th>Quantity</th><th>Unit price LKR</th><th></th></tr></thead><tbody>{items.map(x=><tr key={x.productId}><td>{x.name} ({x.unit})</td><td><input aria-label={'Order quantity for '+x.name} required type="number" min="0.000001" step="any" value={x.quantity} onChange={e=>change(x.productId,'quantity',e.target.value)}/></td><td><input aria-label={'Unit price for '+x.name} required type="number" min="0" step="0.01" value={x.price} onChange={e=>change(x.productId,'price',e.target.value)}/></td><td><button type="button" className="secondary" onClick={()=>setItems(old=>old.filter(y=>y.productId!==x.productId))}>Remove</button></td></tr>)}</tbody></table></div>
 <p className="small">Estimate before native taxes: LKR {items.reduce((total,x)=>total+(Number(x.quantity)||0)*(Number(x.price)||0),0).toFixed(2)}. Native purchasing approval rules apply.</p>
 <button type="submit" disabled={!items.length}>Submit purchase order</button></fieldset></form>
 <h3>Supplier purchase history</h3>{history?<><div className="table-wrap" role="region" aria-label="Supplier purchase history table" tabIndex={0}><table aria-label="Supplier purchase history"><thead><tr><th>Purchase / date (Colombo)</th><th>Materials ordered / received</th><th>Total</th><th>Status / receipts</th></tr></thead><tbody>{history.orders.map(o=><tr key={o.id}><td>{o.name}<br/>{businessTimestamp(o.date)}<br/>{o.reference}</td><td>{o.lines.map((x,i)=><div key={i}>{x.name}: {x.quantity} / {x.received} {x.unit} at {x.unitPrice.toFixed(2)}</div>)}</td><td>{o.currency} {o.total.toFixed(2)}</td><td>{o.state} · {o.invoiceState}{o.receipts.map(p=><div key={p.id}>{p.name}: {p.state}</div>)}</td></tr>)}{!history.orders.length&&<tr><td colSpan={4}>No purchases for this supplier.</td></tr>}</tbody></table></div><div className="pagination"><button type="button" className="secondary" disabled={historyPage===1} onClick={()=>setHistoryPage(n=>n-1)}>Previous purchases</button><span>Page {historyPage}</span><button type="button" className="secondary" disabled={!history.more} onClick={()=>setHistoryPage(n=>n+1)}>Next purchases</button></div></>:<p>Loading purchase history…</p>}</>}
 </>}
 </section>
}
