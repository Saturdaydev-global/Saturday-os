import {useEffect,useRef,useState,type FormEvent} from 'react';
import {get,type Catalog,type Attribute} from '../../api';
import {businessTimestamp} from '../../business-format';
import {ReportExport} from '../../components/ReportExport';
import {formatQuantity} from '../../domain';
import {mutate,type Action,type Bill,type History,type Options,type Pending,type Variant,type Variants} from './api';
import {executeIntent,intentStorageKey,loadIntent} from './intent';
import './sales.css';

const lkr=(n:number)=>new Intl.NumberFormat('en-LK',{style:'currency',currency:'LKR'}).format(n);
type Item={id:number; product?:Variant; quantity:string; price:string; priceEdited?:boolean};
const empty=(id:number):Item=>({id,quantity:'1',price:''});

function ProductRow({item,catalog,warehouse,editable,onChange,remove,disabled}:{
  item:Item; catalog:Catalog; warehouse:number; editable:boolean;
  onChange:(item:Item)=>void; remove:()=>void; disabled:boolean;
}){
  const [family,setFamily]=useState(0);
  const [attributes,setAttributes]=useState<Attribute[]>([]);
  const [filters,setFilters]=useState<Record<number,number>>({});
  const [variants,setVariants]=useState<Variants>();
  const [error,setError]=useState('');
  const [ready,setReady]=useState(0);
  useEffect(()=>{
    setAttributes([]);setReady(0);setVariants(undefined);setError('');
    if(!family)return;
    const controller=new AbortController();
    get<{attributes:Attribute[]}>(`/sat/api/attributes?template_id=${family}`,controller.signal)
      .then(data=>{if(!controller.signal.aborted){setAttributes(data.attributes);setReady(family)}})
      .catch(e=>{if(!controller.signal.aborted)setError(e.message)});
    return()=>controller.abort();
  },[family]);
  useEffect(()=>{
    setVariants(undefined);
    if(!family||!warehouse||ready!==family)return;
    const controller=new AbortController();
    const values=Object.values(filters).filter(Boolean).join(',');
    get<Variants>(`/sat/api/sales/products?warehouse_id=${warehouse}&template_id=${family}&values=${values}`,controller.signal)
      .then(data=>{if(!controller.signal.aborted){setVariants(data);setError('')}})
      .catch(e=>{if(!controller.signal.aborted)setError(e.message)});
    return()=>controller.abort();
  },[family,warehouse,filters,ready]);
  function clear(){onChange({...item,product:undefined,price:'',priceEdited:false});setVariants(undefined)}
  return <fieldset className="sales-item" disabled={disabled}>
    <div className="sales-item-fields">
      <label>Product<select required value={family||''} onChange={e=>{clear();setFilters({});setFamily(Number(e.target.value));setReady(0);setAttributes([])}}>
        <option value="">Select product</option>{catalog.templates.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}
      </select></label>
      {attributes.map(a=><label key={a.id}>{a.name}<select value={filters[a.id]||0} onChange={e=>{clear();setFilters(old=>({...old,[a.id]:Number(e.target.value)}))}}>
        <option value={0}>All</option>{a.values.map(v=><option key={v.id} value={v.id}>{v.name}</option>)}
      </select></label>)}
      <label>Variant<select required value={item.product?.id||''} disabled={!variants} onChange={e=>{
        const product=variants?.rows.find(v=>v.id===Number(e.target.value));
        onChange({...item,product,price:product?String(product.price):'',priceEdited:false});
      }}><option value="">Select variant</option>{variants?.rows.map(v=><option key={v.id} value={v.id}>{v.name}</option>)}</select></label>
      <label>Quantity<input required type="number" min="1" max="2147483647" step="1" value={item.quantity} onChange={e=>onChange({...item,quantity:e.target.value})}/></label>
      <label>Unit price (LKR)<input required type="number" min="0" step="0.01" max="1000000000" readOnly={!editable} value={item.price} onChange={e=>onChange({...item,price:e.target.value,priceEdited:true})}/></label>
      <button type="button" className="secondary" onClick={remove}>Remove</button>
    </div>
    {error&&<p role="alert" className="error">{error}</p>}
    {family&&ready===family&&!variants&&!error&&<p role="status">Checking variants…</p>}
    {variants?.more&&<p className="small">Narrow the size, colour or type to see more variants.</p>}
    {variants&&!variants.rows.length&&<p>No matching variants.</p>}
    {item.product&&<p className="small">Available when checked: {formatQuantity(item.product.available)} {item.product.unit}</p>}
  </fieldset>
}

interface PaymentRow {id:number;date:string;name:string;reference:string;amount:number;currency:string;method:string;journal:string;state:string;direction?:string;reconciled:boolean}
function PaymentHistory({orderId,refresh}:{orderId:number;refresh:number}){
  const [page,setPage]=useState(1);
  const [result,setResult]=useState<{rows:PaymentRow[];more:boolean}>();
  const [error,setError]=useState('');
  useEffect(()=>{
    const c=new AbortController();setResult(undefined);setError('');
    get<{rows:PaymentRow[];more:boolean}>(`/sat/api/sales/payments/${orderId}?page=${page}`,c.signal)
      .then(data=>{if(!c.signal.aborted)setResult(data)})
      .catch(e=>{if(!c.signal.aborted)setError(e.message)});
    return()=>c.abort();
  },[orderId,page,refresh]);
  return <section><h3>Payment history</h3>
    <p className="small">Native linked payments. Amount is the full payment value, not necessarily the allocation to this invoice.</p>
    {error&&<p role="alert" className="error">{error}</p>}
    {!result&&!error&&<p role="status">Loading payments…</p>}
    {result&&<><div className="table-wrap" role="region" aria-label="Payment history table" tabIndex={0}><table aria-label="Payment history"><thead><tr><th>Date / receipt</th><th>Reference</th><th>Method / journal</th><th>Payment amount</th><th>State</th></tr></thead>
      <tbody>{result.rows.map(p=><tr key={p.id}><td>{p.date} / {p.name}</td><td>{p.reference||'—'}</td><td>{p.method} / {p.journal}</td><td>{p.direction==='outbound'?'Refund · ':''}{p.currency} {p.amount.toFixed(2)}</td><td>{p.state.replaceAll('_',' ')} · {p.reconciled?'Reconciled':'Linked'}</td></tr>)}
      {!result.rows.length&&<tr><td colSpan={5}>No linked payments.</td></tr>}</tbody></table></div>
      <div className="pagination"><button className="secondary" disabled={page===1} onClick={()=>setPage(n=>n-1)}>Previous payments</button><span>Page {page}</span><button className="secondary" disabled={!result.more} onClick={()=>setPage(n=>n+1)}>Next payments</button></div></>}
  </section>
}

type ReturnRow={key:string;name:string;lot:string;remaining:number};
function Returns({bill,options,blocked,start}:{bill:Bill;options:Options;blocked:boolean;start:(action:Action,data:Record<string,unknown>)=>void}){
  const [rows,setRows]=useState<ReturnRow[]>();
  const [error,setError]=useState('');
  const [reason,setReason]=useState('');
  const [approve,setApprove]=useState(false);
  const [quantities,setQuantities]=useState<Record<string,{good:string;damaged:string}>>({});
  const [creditId,setCreditId]=useState(0),[refund,setRefund]=useState(''),[method,setMethod]=useState(0),[reference,setReference]=useState(''),[authorized,setAuthorized]=useState(false);
  const credits=bill.credits||[];
  const credit=credits.find(c=>c.id===creditId);
  const canReturn=['dispatched','partially returned'].includes(bill.fulfillment);
  useEffect(()=>{
    if(!canReturn)return;
    const c=new AbortController();
    get<{rows:ReturnRow[]}>(`/sat/api/sales/returns/${bill.id}`,c.signal).then(data=>{if(!c.signal.aborted)setRows(data.rows)})
      .catch(e=>{if(!c.signal.aborted)setError(e.message)});
    return()=>c.abort();
  },[bill.id,canReturn]);
  function change(key:string,field:'good'|'damaged',value:string){
    setQuantities(old=>({...old,[key]:{good:old[key]?.good||'0',damaged:old[key]?.damaged||'0',[field]:value}}))
  }
  return <section>
    {canReturn&&<details><summary>Return selected goods</summary>
      {error&&<p className="error" role="alert">{error}</p>}
      {!rows&&!error&&<p role="status">Loading delivered lots…</p>}
      {rows&&<form onSubmit={e=>{
        e.preventDefault();const items=rows.map(r=>({rowKey:r.key,good:Number(quantities[r.key]?.good||0),damaged:Number(quantities[r.key]?.damaged||0)})).filter(r=>r.good+r.damaged>0);
        if(!items.length)return;
        if(confirm('Record these physical returns, scrap damaged pieces and post credit at original prices?'))start('return',{orderId:bill.id,reason,approveCredit:approve,items});
      }}><fieldset className="sales-payment" disabled={blocked}>
        <label>Return reason<input required maxLength={120} value={reason} onChange={e=>setReason(e.target.value)}/></label>
        {rows.map(r=><div key={r.key}><strong>{r.name} {r.lot&&'· '+r.lot} · {r.remaining} remaining</strong>
          <label>Saleable returned pieces<input type="number" aria-label={'Saleable returned pieces '+r.name+' '+r.lot} min="0" max={r.remaining} step="1" value={quantities[r.key]?.good??'0'} onChange={e=>change(r.key,'good',e.target.value)}/></label>
          <label>Damaged returned pieces<input type="number" aria-label={'Damaged returned pieces '+r.name+' '+r.lot} min="0" max={r.remaining} step="1" value={quantities[r.key]?.damaged??'0'} onChange={e=>change(r.key,'damaged',e.target.value)}/></label>
        </div>)}
        <label><input type="checkbox" required checked={approve} onChange={e=>setApprove(e.target.checked)}/> Confirm physical return and approve credit at original invoice prices</label>
        <button type="submit" disabled={!rows.length}>Record selected return</button>
      </fieldset></form>}
    </details>}
    {!!credits.length&&<section><h3>Credit notes</h3>
      <div className="table-wrap" role="region" aria-label="Credit notes table" tabIndex={0}><table aria-label="Credit notes"><thead><tr><th>Credit note</th><th>Total</th><th>Remaining credit</th></tr></thead><tbody>{credits.map(c=><tr key={c.id}><td>{c.name}</td><td>{lkr(c.total)}</td><td>{lkr(c.outstanding)}</td></tr>)}</tbody></table></div>
      {credits.some(c=>c.outstanding>0)&&<form onSubmit={e=>{e.preventDefault();if(confirm('Record this authorized customer refund?'))start('refund',{orderId:bill.id,creditId,amount:refund,methodId:method,reference,approved:authorized})}}>
      <fieldset className="sales-payment" disabled={blocked}>
        <legend>Customer refund</legend>
        <label>Credit note<select required value={creditId||''} onChange={e=>{setCreditId(+e.target.value);setRefund('')}}><option value="">Select credit note</option>{credits.filter(c=>c.outstanding>0).map(c=><option key={c.id} value={c.id}>{c.name} · {lkr(c.outstanding)}</option>)}</select></label>
        <label>Refund amount (LKR)<input required type="number" min="0.01" step="0.01" max={credit?.outstanding} value={refund} onChange={e=>setRefund(e.target.value)}/></label>
        <label>Refund method<select required value={method||''} onChange={e=>setMethod(+e.target.value)}><option value="">Select outbound payment method</option>{options.refundMethods?.map(m=><option key={m.id} value={m.id}>{m.name}</option>)}</select></label>
        <label>Refund reference<input required maxLength={120} value={reference} onChange={e=>setReference(e.target.value)}/></label>
        <label><input type="checkbox" required checked={authorized} onChange={e=>setAuthorized(e.target.checked)}/> Confirm refund is approved and payment has been arranged</label>
        <button type="submit" disabled={!credit||!options.refundMethods?.length}>Record refund</button>
      </fieldset></form>}
    </section>}
  </section>
}

export function Sales(){
  const [catalog,setCatalog]=useState<Catalog>();
  const [options,setOptions]=useState<Options>();
  const [customerLoading,setCustomerLoading]=useState(false);
  const [warehouse,setWarehouse]=useState(0);
  const [customerQuery,setCustomerQuery]=useState('');
  const [customerPage,setCustomerPage]=useState(1);
  const [customer,setCustomer]=useState(0);
  const [newCustomer,setNewCustomer]=useState(false);
  const [name,setName]=useState('');
  const [items,setItems]=useState<Item[]>([empty(1)]);
  const sequence=useRef(1);
  const [history,setHistory]=useState<History>();
  const [historyPage,setHistoryPage]=useState(1);
  const [reportDay,setReportDay]=useState('');
  const [refresh,setRefresh]=useState(0);
  const [bill,setBill]=useState<Bill>();
  const [pending,setPending]=useState<Pending>();
  const [intentReady,setIntentReady]=useState(false);
  const [intentError,setIntentError]=useState('');
  const [busy,setBusy]=useState(false);
  const inFlight=useRef(false);
  const [error,setError]=useState('');
  const [loadError,setLoadError]=useState('');
  const [amount,setAmount]=useState('');
  const [method,setMethod]=useState(0);
  const [reference,setReference]=useState('');
  const [correctionReason,setCorrectionReason]=useState('');
  const [goodsReturned,setGoodsReturned]=useState(false);
  useEffect(()=>{
    const c=new AbortController();
    get<Catalog>('/sat/api/catalog',c.signal).then(data=>{
      if(!c.signal.aborted){setCatalog(data);setWarehouse(old=>old||data.warehouses[0]?.id||0)}
    }).catch(e=>{if(!c.signal.aborted)setLoadError(e.message)});
    return()=>c.abort();
  },[refresh]);
  useEffect(()=>{
    const c=new AbortController();
    setCustomerLoading(true);
    get<Options>('/sat/api/sales/options?'+new URLSearchParams({customer:customerQuery,page:String(customerPage)}),c.signal)
      .then(data=>{if(!c.signal.aborted){setOptions(data);setLoadError('');setCustomerLoading(false)}})
      .catch(e=>{if(!c.signal.aborted){setLoadError(e.message);setCustomerLoading(false)}});
    return()=>c.abort();
  },[customerQuery,customerPage,refresh]);
  useEffect(()=>{
    const c=new AbortController();
    setHistory(undefined);
    get<History>('/sat/api/sales/history?'+new URLSearchParams({page:String(historyPage),day:reportDay}),c.signal)
      .then(data=>{if(!c.signal.aborted)setHistory(data)})
      .catch(e=>{if(!c.signal.aborted)setLoadError(e.message)});
    return()=>c.abort();
  },[historyPage,refresh,reportDay]);
  const scope=options?.scope;
  useEffect(()=>{
    setIntentReady(false);
    setPending(undefined);
    setIntentError('');
    if(!scope)return;
    const activeScope=scope;
    function recover(){
      try{
        setPending(loadIntent(localStorage,activeScope));
        setIntentError('');setIntentReady(true);
      }catch{
        setIntentReady(false);setIntentError('Sales request storage is unavailable or invalid. Contact Management before submitting.');
      }
    }
    recover();
    function changed(event:StorageEvent){
      if(event.key===null||event.key===intentStorageKey(activeScope))recover();
    }
    window.addEventListener('storage',changed);
    return()=>window.removeEventListener('storage',changed);
  },[scope]);
  function reset(){
    setBill(undefined);setItems([empty(++sequence.current)]);setCustomer(0);setName('');
    setNewCustomer(false);setAmount('');setMethod(0);setReference('');setError('');
    setCustomerQuery('');setCustomerPage(1);
  }
  async function submit(next:Pending){
    if(inFlight.current||!options||!intentReady)return;
    if(!navigator.onLine){setError('No connection. Reconnect before submitting.');return}
    if(!navigator.locks){setError('This browser cannot safely coordinate billing requests. Use a supported secure browser.');return}
    const requestScope=options.scope;
    inFlight.current=true;setBusy(true);setError('');
    try{
      await navigator.locks.request(intentStorageKey(requestScope),{ifAvailable:true},async lock=>{
        if(!lock){setError('Another tab is processing a sales request. Refresh and retry.');return}
        const stored=loadIntent(localStorage,requestScope);
        if(stored&&JSON.stringify(stored)!==JSON.stringify(next)){
          setPending(stored);setError('An unresolved sales request already exists. Retry it first.');return;
        }
        try{
          const result=await executeIntent(localStorage,requestScope,next,
            ()=>mutate(next,options.csrf,requestScope),()=>setPending(next));
          setBill(result);setPending(undefined);setAmount('');setReference('');setCorrectionReason('');setGoodsReturned(false);
          setHistoryPage(1);setRefresh(n=>n+1);
        }catch(e){
          setPending(loadIntent(localStorage,requestScope));
          setError(e instanceof Error?e.message:'No confirmed result. Retry the same request.');
        }
      });
    }catch{
      setIntentReady(false);setIntentError('Could not safely save or resolve the sales request. Refresh before continuing.');
    }finally{inFlight.current=false;setBusy(false)}
  }
  function start(action:Action,data:Record<string,unknown>){
    if(pending||inFlight.current||!intentReady)return;
    if(!globalThis.crypto?.randomUUID){setError('Secure connection required for billing.');return}
    void submit({action,payload:{...data,key:crypto.randomUUID()}});
  }
  function generate(event:FormEvent){
    event.preventDefault();
    if(!warehouse||(!newCustomer&&!customer)||items.some(i=>!i.product||!Number.isSafeInteger(Number(i.quantity))||Number(i.quantity)<=0)) {
      setError('Select a customer and valid products and quantities.');return;
    }
    if(new Set(items.map(i=>i.product?.id)).size!==items.length){setError('Combine duplicate product rows.');return}
    start('generate',{warehouseId:warehouse,customerId:newCustomer?null:customer,customerName:newCustomer?name:'',
      items:items.map(i=>({productId:i.product?.id,quantity:Number(i.quantity),price:options?.canEditPrice&&i.priceEdited?i.price:null}))});
  }
  const total=items.reduce((sum,i)=>sum+(Number(i.quantity)||0)*(Number(i.price)||0),0);
  const blocked=busy||!!pending||!options||!intentReady;
  async function openOrder(id:number){
    if(inFlight.current)return;
    inFlight.current=true;setBusy(true);setError('');
    try{setBill(await get<Bill>(`/sat/api/sales/order/${id}`));setAmount('');setReference('');setCorrectionReason('');setGoodsReturned(false)}
    catch(e){setError(e instanceof Error?e.message:'Could not load bill.')}
    finally{inFlight.current=false;setBusy(false)}
  }
  return <>
    <header><h1>Sales &amp; billing</h1><button className="secondary" disabled={busy} onClick={()=>{setLoadError('');setRefresh(n=>n+1);if(bill&&!pending)void openOrder(bill.id)}}>Refresh history</button></header>
    {loadError&&<p className="error" role="alert">{loadError} Sales requires inventory, sales and invoicing access, and LKR configuration.</p>}
    {intentError&&<p role="alert" className="error">{intentError}</p>}
    {error&&<p role="alert" className="error">{error}</p>}
    {pending&&<section className="sales-retry" role="status"><p>{busy?'Processing…':'Result not confirmed. Retry the same request before creating another.'}</p>
      {!busy&&<><button className="secondary" disabled={!options||!intentReady} onClick={()=>void submit(pending)}>Retry request</button><p className="small">If the request cannot be resolved, contact Management. Do not enter it again.</p></>}
    </section>}
    {!bill&&catalog&&options&&<form onSubmit={generate}>
      <fieldset disabled={blocked} className="sales-form">
        <div className="sales-customer">
          <label>Warehouse<select required value={warehouse||''} onChange={e=>{setWarehouse(Number(e.target.value));setItems([empty(++sequence.current)])}}>
            <option value="">Select warehouse</option>{catalog.warehouses.map(w=><option key={w.id} value={w.id}>{w.name}</option>)}
          </select></label>
          {!newCustomer&&<><label>Find customer<input value={customerQuery} onChange={e=>{setCustomerQuery(e.target.value);setCustomerPage(1);setCustomer(0)}}/></label>
            <label>Customer<select required disabled={customerLoading} value={customer||''} onChange={e=>setCustomer(Number(e.target.value))}>
              <option value="">Select customer</option>{options.customers.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}
            </select></label></>}
          {newCustomer&&<label>Customer name<input required maxLength={120} value={name} onChange={e=>setName(e.target.value)}/></label>}
          {(options.canCreateCustomer||newCustomer)&&<button type="button" className="secondary" onClick={()=>{setNewCustomer(v=>!v);setCustomer(0)}}>{newCustomer?'Existing customer':'New customer'}</button>}
        </div>
        {!newCustomer&&(customerPage>1||options.moreCustomers)&&<div className="sales-actions"><button type="button" className="secondary" disabled={customerPage===1} onClick={()=>{setCustomer(0);setCustomerPage(p=>p-1)}}>Previous customers</button><button type="button" className="secondary" disabled={!options.moreCustomers} onClick={()=>{setCustomer(0);setCustomerPage(p=>p+1)}}>Next customers</button></div>}
        {items.map(item=><ProductRow key={item.id} item={item} catalog={catalog} warehouse={warehouse}
          editable={options.canEditPrice} disabled={blocked}
          onChange={updated=>setItems(old=>old.map(i=>i.id===updated.id?updated:i))}
          remove={()=>setItems(old=>old.length>1?old.filter(i=>i.id!==item.id):[empty(++sequence.current)])}/>)}
        <button type="button" className="secondary" disabled={items.length>=100} onClick={()=>setItems(old=>[...old,empty(++sequence.current)])}>Add product</button>
        <div className="sales-total"><div><span className="small">Estimated subtotal</span><strong>{lkr(total)}</strong><span className="small">Final total uses configured Odoo prices and taxes.</span></div>
          <button className="sales-primary" type="submit">Generate Bill</button>
        </div>
      </fieldset>
    </form>}
    {!bill&&(!catalog||!options)&&!loadError&&<p role="status">Loading billing…</p>}
    {bill&&<section className="sales-bill">
      <div className="sales-actions"><h2>{bill.invoice} · {bill.customer}</h2><button disabled={blocked} className="secondary" onClick={reset}>New bill</button></div>
      <div className="sales-total"><div><span className="small">Total</span><strong>{lkr(bill.total)}</strong></div>
        <div><span className="small">Outstanding</span><strong>{lkr(bill.outstanding)}</strong></div>
        <div><span className="small">Fulfillment / payment</span><strong className="sales-state">{bill.fulfillment} / {bill.paymentState.replaceAll('_',' ')}</strong></div></div>
      <div className="sales-actions">
        <a className="secondary" href={`/sat/api/sales/bill/${bill.id}`}>Open / print PDF</a>
        <a className="secondary" href={`/sat/api/sales/bill/${bill.id}?download=1`}>Download PDF</a>
        {bill.fulfillment==='reserved'&&<button className="secondary" disabled={blocked} onClick={()=>{if(confirm('Dispatch all reserved goods?'))start('dispatch',{orderId:bill.id})}}>Dispatch</button>}
        {!['dispatched','partially returned','cancelled','corrected','returned'].includes(bill.fulfillment)&&bill.paymentState==='not_paid'&&<button className="secondary" disabled={blocked} onClick={()=>{if(confirm('Cancel this order and reverse the unpaid invoice?'))start('cancel',{orderId:bill.id})}}>Cancel order</button>}
      </div>
      <iframe key={bill.id+":"+bill.outstanding+":"+bill.paymentState} title="Posted invoice" className="sales-pdf" src={`/sat/api/sales/bill/${bill.id}`}/>
      {!['cancelled','corrected','returned'].includes(bill.fulfillment)&&bill.outstanding>0&&<form onSubmit={e=>{e.preventDefault();start('payment',{orderId:bill.id,amount,methodId:method,reference})}}>
        <fieldset className="sales-payment" disabled={blocked}>
          <label>Payment amount (LKR)<input required type="number" min="0.01" max={bill.outstanding} step="0.01" value={amount} onChange={e=>setAmount(e.target.value)}/></label>
          <label>Payment method<select required value={method||''} onChange={e=>setMethod(Number(e.target.value))}><option value="">Select method</option>{options?.methods.map(m=><option key={m.id} value={m.id}>{m.name}</option>)}</select></label>
          <label>Reference / cheque number<input maxLength={120} value={reference} onChange={e=>setReference(e.target.value)}/></label>
          <button className="secondary" disabled={!options?.methods.length}>Record payment</button>
          {!options?.methods.length&&<p className="small">Configure an inbound payment method and outstanding account in Management.</p>}
        </fieldset>
      </form>}
      {bill.creditNote&&<p>Credit note {bill.creditNote} · Remaining customer credit {lkr(bill.creditOutstanding??0)}. No automatic cash refund.</p>}
      {options?.canCorrect&&['reserved','dispatched'].includes(bill.fulfillment)&&<form onSubmit={e=>{
        e.preventDefault();if(confirm('Post a full credit note and correct this order?'))start('correct',{orderId:bill.id,reason:correctionReason,goodsReturned:bill.fulfillment==='dispatched'&&goodsReturned});
      }}><fieldset className="sales-payment" disabled={blocked}>
        <legend>Full order correction</legend>
        <label>Correction reason<input required maxLength={120} value={correctionReason} onChange={e=>setCorrectionReason(e.target.value)}/></label>
        {bill.fulfillment==='dispatched'&&<label><input type="checkbox" required checked={goodsReturned} onChange={e=>setGoodsReturned(e.target.checked)}/> All goods physically returned in saleable condition</label>}
        <p className="small">Posts a full native credit note; money already paid remains customer credit. Does not issue a cash refund.</p>
        <button className="secondary" type="submit">Correct full order</button>
      </fieldset></form>}
      {options?.canCorrect&&<Returns key={bill.id+':'+refresh} bill={bill} options={options} blocked={blocked} start={start}/>}
      <PaymentHistory key={bill.id} orderId={bill.id} refresh={refresh}/>
    </section>}
    <section className="sales-history"><h2>Sales history / daily report</h2>
      <label>Order date (Sri Lanka)<input type="date" value={reportDay} onChange={e=>{setHistory(undefined);setReportDay(e.target.value);setHistoryPage(1)}}/></label>
      <p className="small">Filter orders by local date. Totals and outstanding balances are current invoice values; cancelled orders remain visible.</p>
      {!history&&<p role="status">Loading history…</p>}
      {history&&<><ReportExport title="Sales" filename={`sales-${reportDay||"current"}-page-${historyPage}.csv`} headers={["Order","Invoice","Order date (Colombo)","Customer","Total (LKR)","Outstanding (LKR)","Fulfillment","Payment"]} rows={history.rows.map(row=>[row.number,row.invoice,businessTimestamp(row.date),row.customer,row.total,row.outstanding,row.fulfillment,row.paymentState.replaceAll("_"," ")])}/><div className="table-wrap" role="region" aria-label="Sales history table" tabIndex={0}><table aria-label="Sales history"><thead><tr><th>Order / bill</th><th>Order date (Colombo)</th><th>Customer</th><th>Total (LKR)</th><th>Outstanding</th><th>Fulfillment</th><th>Payment</th><th/></tr></thead>
        <tbody>{history.rows.map(row=><tr key={row.id}><td>{row.number} / {row.invoice}</td><td>{businessTimestamp(row.date)}</td><td>{row.customer}</td><td>{lkr(row.total)}</td><td>{lkr(row.outstanding)}</td><td>{row.fulfillment}</td><td>{row.paymentState.replaceAll('_',' ')}</td><td><button className="secondary" disabled={blocked} onClick={()=>void openOrder(row.id)}>Open</button></td></tr>)}
        {!history.rows.length&&<tr><td colSpan={8}>No bills for this selection.</td></tr>}</tbody></table></div>
        <div className="pagination"><button className="secondary" disabled={historyPage===1||busy} onClick={()=>setHistoryPage(p=>p-1)}>Previous</button><span>Page {historyPage}</span><button className="secondary" disabled={!history.more||busy} onClick={()=>setHistoryPage(p=>p+1)}>Next</button></div></>}
    </section>
  </>
}
