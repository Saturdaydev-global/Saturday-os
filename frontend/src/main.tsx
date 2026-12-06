import React,{useEffect,useState,useSyncExternalStore} from 'react';
import {AppShell} from './components/AppShell';
import {isOnline,subscribeToConnection} from './connection';
import {createRoot} from 'react-dom/client';
import {get,type Catalog,type Attribute,type StockResult} from './api';
import {stockQuery,canFulfil,formatQuantity} from './domain';
import './style.css';

function StockFinder(){
 const [catalog,setCatalog]=useState<Catalog>(); const [warehouse,setWarehouse]=useState(0); const [template,setTemplate]=useState(0);
 const [attributes,setAttributes]=useState<Attribute[]>([]); const [values,setValues]=useState<Record<number,number>>({}); const [result,setResult]=useState<StockResult>();
 const [quantity,setQuantity]=useState(''); const [page,setPage]=useState(1); const [error,setError]=useState(''); const [loading,setLoading]=useState(false); const [refresh,setRefresh]=useState(0); const [catalogLoaded,setCatalogLoaded]=useState(false); const [attributesReady,setAttributesReady]=useState(0); const [checkedAt,setCheckedAt]=useState(''); const [catalogRetry,setCatalogRetry]=useState(0); const [attributesRetry,setAttributesRetry]=useState(0);
 useEffect(()=>{const controller=new AbortController();setError('');get<Catalog>('/sat/api/catalog',controller.signal).then(c=>{setCatalog(c);setTemplate(c.templates[0]?.id??0);setWarehouse(c.warehouses[0]?.id??0);setCatalogLoaded(true)}).catch(e=>{if(!controller.signal.aborted)setError(e.message)});return()=>controller.abort()},[catalogRetry]);
 useEffect(()=>{setAttributes([]);setValues({});setPage(1);setAttributesReady(0);setResult(undefined);if(!template)return;const controller=new AbortController();get<{attributes:Attribute[]}>(`/sat/api/attributes?template_id=${template}`,controller.signal).then(r=>{if(!controller.signal.aborted){setAttributes(r.attributes);setAttributesReady(template)}}).catch(e=>{if(!controller.signal.aborted)setError(e.message)});return()=>controller.abort()},[template,attributesRetry]);
 useEffect(()=>{setResult(undefined);setCheckedAt('');if(!template||!warehouse||attributesReady!==template)return;const controller=new AbortController();setLoading(true);setError('');get<StockResult>(stockQuery(template,warehouse,values,page),controller.signal).then(r=>{if(!controller.signal.aborted){setResult(r);setCheckedAt(new Date().toLocaleTimeString('en-LK',{hour:'2-digit',minute:'2-digit'}));setLoading(false)}}).catch(e=>{if(!controller.signal.aborted){setError(e.message);setLoading(false)}});return()=>controller.abort()},[template,warehouse,values,page,attributesReady,refresh]);
 const exact=result?.count===1?result.rows[0]:undefined;const enough=exact?canFulfil(exact.available,quantity):null;
 function changeTemplate(id:number){setResult(undefined);setAttributesReady(0);setTemplate(id);setPage(1);setValues({});}
 function updateFilters(id:number,value:number){setResult(undefined);setPage(1);setValues(old=>({...old,[id]:value}));}
 return <><header><h1>Stock finder</h1><button className="secondary" onClick={()=>{setResult(undefined);if(!catalogLoaded)setCatalogRetry(n=>n+1);else if(attributesReady!==template)setAttributesRetry(n=>n+1);else setRefresh(n=>n+1)}}>Refresh</button></header>
 {error&&<div role="alert" className="error">{error} <a href="/web/login?redirect=/sat/">Sign in</a></div>}
 {!catalogLoaded&&!error&&<p role="status">Loading…</p>}
 {catalogLoaded&&(!catalog?.templates.length||!catalog?.warehouses.length)&&<p>No products or warehouses configured. Add them in Management.</p>}
 {!!catalog?.templates.length&&!!catalog?.warehouses.length&&<><section className="filters"><label>Product<select value={template} onChange={e=>changeTemplate(Number(e.target.value))}>{catalog.templates.map(t=><option key={t.id} value={t.id}>{t.name}</option>)}</select></label><label>Warehouse<select value={warehouse} onChange={e=>{setResult(undefined);setPage(1);setWarehouse(Number(e.target.value))}}>{catalog.warehouses.map(w=><option key={w.id} value={w.id}>{w.name}</option>)}</select></label>{attributes.map(a=><label key={a.id}>{a.name}<select value={values[a.id]||0} onChange={e=>updateFilters(a.id,Number(e.target.value))}><option value={0}>All</option>{a.values.map(v=><option key={v.id} value={v.id}>{v.name}</option>)}</select></label>)}<label>Required quantity<input type="number" min="1" step="1" value={quantity} placeholder="Optional" onChange={e=>setQuantity(e.target.value)}/></label></section>
 {exact&&<section className="answer"><div><div className="small">Available stock</div><strong>{formatQuantity(exact.available)} <small>{exact.unit}</small></strong><div className="small">{exact.name}</div></div><div>{enough!==null&&<span className={enough?'positive':'negative'}>{enough?'Enough stock':'Not enough stock'}</span>}<div className="small">{formatQuantity(exact.reserved)} reserved</div></div></section>}
 <div className="list-header"><h2>Products {result?`(${result.count})`:''}</h2>{checkedAt&&<span className="small">Checked at {checkedAt}</span>}</div>
 {loading&&!result&&<p role="status">Checking stock…</p>}
 {result&&<><div className="table-wrap"><table><thead><tr><th>Product</th>{attributes.map(a=><th key={a.id}>{a.name}</th>)}<th className="number">On hand</th><th className="number">Reserved</th><th className="number">Available</th></tr></thead><tbody>{result.rows.map(r=><tr key={r.id}><td>{r.sku||r.name}</td>{attributes.map(a=><td key={a.id}>{r.attributes.find(v=>v.id===a.id)?.value||'—'}</td>)}<td className="number">{formatQuantity(r.onHand)}</td><td className="number">{formatQuantity(r.reserved)}</td><td className="number available">{formatQuantity(r.available)} {r.unit}</td></tr>)}{!result.rows.length&&<tr><td colSpan={4+attributes.length}>No matching products.</td></tr>}</tbody></table></div><div className="pagination"><button className="secondary" disabled={page===1} onClick={()=>{setResult(undefined);setPage(p=>p-1)}}>Previous</button><span>Page {page}</span><button className="secondary" disabled={page*result.pageSize>=result.count} onClick={()=>{setResult(undefined);setPage(p=>p+1)}}>Next</button></div></>}
 <p className="small footnote">Stock is checked when filters change or you refresh. Checking stock does not reserve it.</p></>}
 </>
}

function App(){
 const online=useSyncExternalStore(subscribeToConnection,isOnline);
 return <AppShell offline={!online}>{online?<StockFinder/>:<h1>Stock finder</h1>}</AppShell>;
}
createRoot(document.getElementById('root')!).render(<App/>);
if('serviceWorker' in navigator && location.pathname.startsWith('/sat/')) navigator.serviceWorker.register('/sat/sw.js',{scope:'/sat/'}).catch(console.warn);
