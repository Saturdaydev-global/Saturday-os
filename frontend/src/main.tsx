import React,{useEffect,useState} from 'react';
import {AppShell} from './components/AppShell';
import {Dashboard} from './features/dashboard/Dashboard';
import {Updates} from './features/updates/Updates';
import {Production} from './features/production/Production';
import {Sales} from './features/sales/Sales';
import {Purchasing} from './features/purchasing/Purchasing';
import {Employees} from './features/employees/Employees';
import {EmployeeDirectory} from './features/employees/EmployeeDirectory';
import {AttendanceHistory} from './features/employees/AttendanceHistory';
import {Wages} from './features/employees/Wages';
import {isOnline,subscribeToConnection} from './connection';
import {createRoot} from 'react-dom/client';
import {get,type Catalog,type Attribute,type StockResult} from './api';
import {stockQuery,canFulfil,formatQuantity} from './domain';
import {stockCheckKey,currentStockCheck,remainingStockFreshness,readWithDeadline,type StockCheck} from './stock-check';
import {PwaUpdateNotice} from './components/PwaUpdateNotice';
import './style.css';

interface Environment {
  online: boolean;
  visible: boolean;
  generation: number;
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : 'Could not load data. Try Refresh.';
}

function StockFinder({online,visible,generation}: Environment){
 const [catalog,setCatalog]=useState<Catalog>();
 const [warehouse,setWarehouse]=useState(0);
 const [template,setTemplate]=useState(0);
 const [attributeSet,setAttributeSet]=useState<{template:number;rows:Attribute[]}>();
 const [values,setValues]=useState<Record<number,number>>({});
 const [quantity,setQuantity]=useState('');
 const [quantityBadInput,setQuantityBadInput]=useState(false);
 const [page,setPage]=useState(1);
 const [catalogError,setCatalogError]=useState('');
 const [attributeError,setAttributeError]=useState('');
 const [catalogRetry,setCatalogRetry]=useState(0);
 const [attributesRetry,setAttributesRetry]=useState(0);
 const [refresh,setRefresh]=useState(0);
 const [check,setCheck]=useState<StockCheck>();

 const active=online&&visible;
 const catalogLoaded=!!catalog;
 const attributesReady=attributeSet?.template===template;
 const attributes=attributesReady?attributeSet.rows:[];
 const query=catalog&&template&&warehouse&&attributesReady?stockQuery(template,warehouse,values,page):'';
 // Quantity edits must not turn an old server answer into a new stock promise.
 const validQuantity=canFulfil(0,quantity)===null?'':quantity.trim();
 const quantityError=quantityBadInput||!!quantity.trim()&&!validQuantity;
 const key=stockCheckKey(query,generation,refresh,validQuantity);
 const current=currentStockCheck(check,key,active);
 const result=current?.status==='ready'?current.result:undefined;
 const error=active?(catalogError||attributeError||(current?.status==='error'?current.message:'')):'';
 const loading=active&&!!query&&!current;
 const checkedAt=current?.status==='ready'?new Date(current.checkedAt).toLocaleTimeString('en-LK',{hour:'2-digit',minute:'2-digit',second:'2-digit',timeZone:'Asia/Colombo'}):'';

 useEffect(()=>{
  if(!active||catalog)return;
  const controller=new AbortController();
  setCatalogError('');
  readWithDeadline(signal=>get<Catalog>('/sat/api/catalog',signal),controller.signal).then(c=>{
   if(controller.signal.aborted)return;
   setCatalog(c);
   setTemplate(old=>c.templates.some(t=>t.id===old)?old:c.templates[0]?.id??0);
   setWarehouse(old=>c.warehouses.some(w=>w.id===old)?old:c.warehouses[0]?.id??0);
  }).catch(e=>{if(!controller.signal.aborted)setCatalogError(errorMessage(e));});
  return()=>controller.abort();
 },[active,catalog,catalogRetry]);

 useEffect(()=>{
  if(!active||!template||attributesReady)return;
  const controller=new AbortController();
  setAttributeError('');
  readWithDeadline(signal=>get<{attributes:Attribute[]}>(`/sat/api/attributes?template_id=${template}`,signal),controller.signal).then(r=>{
   if(!controller.signal.aborted)setAttributeSet({template,rows:r.attributes});
  }).catch(e=>{if(!controller.signal.aborted)setAttributeError(errorMessage(e));});
  return()=>controller.abort();
 },[active,template,attributesReady,attributesRetry]);

 useEffect(()=>{
  setCheck(undefined);
  if(!active||!query)return;
  const controller=new AbortController();
  let expiry: ReturnType<typeof setTimeout>|undefined;
  // Coalesce rapid filter and quantity edits, not periodic polling.
  const pending=setTimeout(()=>{
   const started=performance.now();
   const checkedAt=Date.now();
   readWithDeadline(signal=>get<StockResult>(query,signal),controller.signal).then(result=>{
    if(controller.signal.aborted)return;
    const remaining=remainingStockFreshness(started,performance.now());
    if(!remaining){setCheck({key,status:'expired'});return;}
    setCheck({key,status:'ready',result,checkedAt});
    expiry=setTimeout(()=>{if(!controller.signal.aborted)setCheck({key,status:'expired'});},remaining);
   }).catch(e=>{if(!controller.signal.aborted)setCheck({key,status:'error',message:errorMessage(e)});});
  },200);
  return()=>{
   controller.abort();
   clearTimeout(pending);
   clearTimeout(expiry);
  };
 },[active,query,key]);

 const exact=result?.count===1?result.rows[0]:undefined;
 const enough=exact?canFulfil(exact.available,quantity):null;

 function changeTemplate(id:number){
  if(id===template)return;
  setCheck(undefined);setAttributeSet(undefined);setAttributeError('');
  setTemplate(id);setPage(1);setValues({});
 }
 function changeWarehouse(id:number){
  if(id===warehouse)return;
  setCheck(undefined);setPage(1);setWarehouse(id);
 }
 function updateFilters(id:number,value:number){
  if((values[id]||0)===value)return;
  setCheck(undefined);setPage(1);setValues(old=>({...old,[id]:value}));
 }
 function changeQuantity(input:string,badInput:boolean){
  setQuantityBadInput(badInput);
  const next=canFulfil(0,input)===null?'':input.trim();
  if(next!==validQuantity)setCheck(undefined);
  setQuantity(input);
 }
 function refreshStock(){
  setCheck(undefined);
  if(!catalog||!catalog.templates.length||!catalog.warehouses.length){
   setCatalog(undefined);setCatalogError('');setCatalogRetry(n=>n+1);
  }else if(!attributesReady){
   setAttributeError('');setAttributesRetry(n=>n+1);
  }else setRefresh(n=>n+1);
 }
 return <><header><h1>Stock finder</h1><button className="secondary" disabled={!online} onClick={refreshStock}>Refresh</button></header>
 {error&&<div role="alert" className="error">{error} {error.startsWith('Session expired')&&<a href="/web/login?redirect=/sat/">Sign in</a>}</div>}
 {active&&!catalogLoaded&&!error&&<p role="status">Loading…</p>}
 {catalogLoaded&&(!catalog?.templates.length||!catalog?.warehouses.length)&&<p>No products or warehouses configured. Add them in Management.</p>}
 {!!catalog?.templates.length&&!!catalog?.warehouses.length&&<><section className="filters"><label>Product<select value={template} onChange={e=>changeTemplate(Number(e.target.value))}>{catalog.templates.map(t=><option key={t.id} value={t.id}>{t.name}</option>)}</select></label><label>Warehouse<select value={warehouse} onChange={e=>changeWarehouse(Number(e.target.value))}>{catalog.warehouses.map(w=><option key={w.id} value={w.id}>{w.name}</option>)}</select></label>{attributes.map(a=><label key={a.id}>{a.name}<select value={values[a.id]||0} onChange={e=>updateFilters(a.id,Number(e.target.value))}><option value={0}>All</option>{a.values.map(v=><option key={v.id} value={v.id}>{v.name}</option>)}</select></label>)}<label>Required quantity<input type="number" min="1" step="1" value={quantity} placeholder="Optional" aria-invalid={quantityError||undefined} aria-describedby={quantityError?'stock-quantity-error':undefined} onChange={e=>changeQuantity(e.target.value,e.target.validity.badInput)}/></label></section>
 {quantityError&&<p id="stock-quantity-error" className="error" role="alert">Enter a positive whole number of pieces, or leave quantity empty.</p>}
 {exact&&<section className="answer"><div><div className="small">Available stock</div><strong>{formatQuantity(exact.available)} <small>{exact.unit}</small></strong><div className="small">{exact.name}</div><div className="small">Last checked at {checkedAt}</div></div><div>{enough!==null&&<span className={enough?'positive':'negative'}>{enough?'Enough stock':'Not enough stock'}</span>}<div className="small">{formatQuantity(exact.reserved)} reserved</div></div></section>}
 <div className="list-header"><h2>Products {result?`(${result.count})`:''}</h2>{checkedAt&&!exact&&<span className="small">Last checked at {checkedAt}</span>}</div>
 {active&&!attributesReady&&!error&&<p role="status">Loading filters…</p>}
 {loading&&<p role="status">Checking stock…</p>}
 {current?.status==='expired'&&<p role="status">Stock check expired. Refresh to check current stock.</p>}
 {result&&<><div className="table-wrap" role="region" aria-label="Stock results table" tabIndex={0}><table aria-label="Stock results"><thead><tr><th>Product</th>{attributes.map(a=><th key={a.id}>{a.name}</th>)}<th className="number">On hand</th><th className="number">Reserved</th><th className="number">Available</th></tr></thead><tbody>{result.rows.map(r=><tr key={r.id}><td>{r.sku||r.name}</td>{attributes.map(a=><td key={a.id}>{r.attributes.find(v=>v.id===a.id)?.value||'—'}</td>)}<td className="number">{formatQuantity(r.onHand)}</td><td className="number">{formatQuantity(r.reserved)}</td><td className="number available">{formatQuantity(r.available)} {r.unit}</td></tr>)}{!result.rows.length&&<tr><td colSpan={4+attributes.length}>No matching products.</td></tr>}</tbody></table></div><div className="pagination"><button className="secondary" disabled={page===1} onClick={()=>{setCheck(undefined);setPage(p=>p-1)}}>Previous</button><span>Page {page}</span><button className="secondary" disabled={page*result.pageSize>=result.count} onClick={()=>{setCheck(undefined);setPage(p=>p+1)}}>Next</button></div></>}
 <p className="small footnote">Results expire after 30 seconds. Checking stock does not reserve it.</p></>}
 </>
}

function App(){
 const [environment,setEnvironment]=useState<Environment>(()=>({online:isOnline(),visible:!document.hidden,generation:0}));
 useEffect(()=>{
  const invalidate=()=>{
   const online=isOnline(),visible=!document.hidden;
   setEnvironment(previous=>({online,visible,generation:previous.generation+1}));
  };
  const restore=(event:PageTransitionEvent)=>{if(event.persisted)invalidate();};
  const unsubscribe=subscribeToConnection(invalidate);
  document.addEventListener('visibilitychange',invalidate);
  window.addEventListener('focus',invalidate);
  window.addEventListener('pageshow',restore);
  invalidate();
  return()=>{
   unsubscribe();
   document.removeEventListener('visibilitychange',invalidate);
   window.removeEventListener('focus',invalidate);
   window.removeEventListener('pageshow',restore);
  };
 },[]);
 const params=new URLSearchParams(location.search);
 if(location.pathname==='/sat/employees/directory')return <EmployeeDirectory online={environment.online}/>;
 if(location.pathname==='/sat/employees/attendance-history')return <AttendanceHistory online={environment.online}/>;
 if(location.pathname==='/sat/employees/wages')return <Wages/>;
 if(location.pathname==='/sat/employees')return <Employees/>;
 if(params.has('production'))return <Production/>;
 if(params.get('area')==='purchasing')return <Purchasing {...environment}/>;
 if(params.get('view')==='sales')return <AppShell offline={!environment.online} active="sales"><Sales/></AppShell>;
 if(params.get('view')==='updates')return <AppShell offline={!environment.online} active="updates"><Updates {...environment}/></AppShell>;
 if(params.get('view')==='dashboard')return <AppShell offline={!environment.online} active="dashboard"><Dashboard {...environment}/></AppShell>;
 return <AppShell offline={!environment.online}><StockFinder {...environment}/></AppShell>;
}
createRoot(document.getElementById('root')!).render(<><PwaUpdateNotice/><App/></>);
