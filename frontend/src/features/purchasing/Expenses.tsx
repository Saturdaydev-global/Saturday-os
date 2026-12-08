import {ReportExport} from '../../components/ReportExport';
import {useEffect,useState,useRef,type FormEvent} from 'react';
import {get,type Named} from '../../api';

type Account=Named&{kind:string;reference:string;supplier:string};
type Bill=Named&{supplier:string;reference:string;date:string;due:string;state:string;paymentState:string;total:number;outstanding:number;currency:string;utility:string;month:string;payments?:Payment[]};
type Payment=Named&{reference:string;date:string;amount:number;currency:string;method:string;state:string;reconciled:boolean};
type Purchase=Named&{status:string;snapshot:Record<string,number>};
type Options={scope:string;csrf:string;canConfigure:boolean;accounts:Account[];suppliers:Named[];products:Named[];journals:Named[];methods:Named[];moreSuppliers:boolean;moreProducts:boolean};
type DailyPayment=Payment&{supplier:string;journal:string};
type Pending={action:string;payload:Record<string,unknown>};
const today=()=>new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Colombo',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
const amount=(currency:string,value:number)=>currency+' '+value.toFixed(2);

export function Expenses({canPurchase,purchasingRevision}:{canPurchase:boolean;purchasingRevision:number}){
 const [options,setOptions]=useState<Options>();
 const [bills,setBills]=useState<{rows:Bill[];more:boolean}>();
 const [page,setPage]=useState(1),[day,setDay]=useState(''),[utilityFilter,setUtilityFilter]=useState(0),[supplierFilter,setSupplierFilter]=useState(0);
 const [paymentDay,setPaymentDay]=useState(today),[paymentPage,setPaymentPage]=useState(1),[dailyPayments,setDailyPayments]=useState<{rows:DailyPayment[];more:boolean}>();
 const [refresh,setRefresh]=useState(0),[error,setError]=useState(''),[message,setMessage]=useState('');
 const [supplierSearch,setSupplierSearch]=useState(''),[productSearch,setProductSearch]=useState('');
 const [pending,setPending]=useState<Pending>(),[ready,setReady]=useState(false),[busy,setBusy]=useState(false);
 const writing=useRef(false);
 const [bill,setBill]=useState<Bill>();
 const [accountName,setAccountName]=useState(''),[accountKind,setAccountKind]=useState('water'),[accountReference,setAccountReference]=useState(''),[supplier,setSupplier]=useState(0);
 const [account,setAccount]=useState(0),[product,setProduct]=useState(0),[journal,setJournal]=useState(0),[month,setMonth]=useState(today().slice(0,7));
 const [billDate,setBillDate]=useState(today),[due,setDue]=useState(today),[reference,setReference]=useState(''),[net,setNet]=useState('');
 const [payAmount,setPayAmount]=useState(''),[method,setMethod]=useState(0),[payDate,setPayDate]=useState(today),[voucher,setVoucher]=useState('');
 const [purchases,setPurchases]=useState<{rows:Purchase[];more:boolean}>(),[purchasePage,setPurchasePage]=useState(1),[purchase,setPurchase]=useState(0);
 const [postRef,setPostRef]=useState(''),[postDate,setPostDate]=useState(today),[postDue,setPostDue]=useState(today);
 const storageKey=options?'sat.expenses.pending.v1:'+options.scope:'';
 const blocked=busy||!ready||!!pending;
 useEffect(()=>{
  const c=new AbortController();
  get<Options>('/sat/api/expenses/options?'+new URLSearchParams({supplier:supplierSearch,product:productSearch}),c.signal)
   .then(data=>{
    if(c.signal.aborted)return;setOptions(data);
    try{const raw=localStorage.getItem('sat.expenses.pending.v1:'+data.scope);
      if(raw){const entry=JSON.parse(raw) as Pending;if(!['utility','bill','post','payment','purchase-bill'].includes(entry.action)||!entry.payload||typeof entry.payload!=='object')throw Error('Invalid pending request');setPending(entry)}else setPending(undefined);
      setReady(true);
    }catch{setReady(false);setError('Could not safely read a saved expense request. Contact Management.')}
   }).catch(e=>{if(!c.signal.aborted)setError(e.message)});
  return()=>c.abort();
 },[supplierSearch,productSearch,refresh]);
 useEffect(()=>{
  const c=new AbortController();setBills(undefined);
  const params=new URLSearchParams({page:String(page),day});
  if(utilityFilter)params.set('utility_id',String(utilityFilter));
  if(supplierFilter)params.set('supplier_id',String(supplierFilter));
  get<{rows:Bill[];more:boolean}>('/sat/api/expenses/history?'+params,c.signal)
   .then(data=>{if(!c.signal.aborted)setBills(data)}).catch(e=>{if(!c.signal.aborted)setError(e.message)});
  return()=>c.abort();
 },[page,day,utilityFilter,supplierFilter,refresh]);
 useEffect(()=>{
  if(!canPurchase)return;
  const c=new AbortController();
  get<{rows:Purchase[];more:boolean}>('/sat/api/expenses/purchases?page='+purchasePage,c.signal)
   .then(data=>{if(!c.signal.aborted)setPurchases(data)}).catch(e=>{if(!c.signal.aborted)setError(e.message)});
  return()=>c.abort();
 },[canPurchase,purchasePage,refresh,purchasingRevision]);
 useEffect(()=>{
  if(!options?.canConfigure)return;
  const c=new AbortController();setDailyPayments(undefined);
  get<{rows:DailyPayment[];more:boolean}>('/sat/api/expenses/payment-report?'+new URLSearchParams({day:paymentDay,page:String(paymentPage)}),c.signal)
    .then(data=>{if(!c.signal.aborted)setDailyPayments(data)}).catch(err=>{if(!c.signal.aborted)setError(err.message)});
  return()=>c.abort();
 },[options?.canConfigure,paymentDay,paymentPage,refresh]);
 async function open(id:number){
  setBill(undefined);setError('');
  try{const result=await get<Bill>('/sat/api/expenses/bill/'+id);
   setBill(result);setPostRef(result.reference);setPostDate(result.date||today());setPostDue(result.due||today());
   setPayAmount('');setVoucher('');
  }catch(e){setError(e instanceof Error?e.message:'Could not load bill.')}
 }
 async function submit(entry:Pending){
  if(!options||!ready||writing.current)return;
  if(!navigator.onLine||!navigator.locks){setError('Reconnect in a supported secure browser.');return}
  writing.current=true;setBusy(true);setError('');setMessage('');
  try{
   await navigator.locks.request(storageKey,{ifAvailable:true},async lock=>{
    if(!lock)throw Error('Another tab is processing an expense request.');
    const prior=localStorage.getItem(storageKey),raw=JSON.stringify(entry);
    if(prior&&prior!==raw){setPending(JSON.parse(prior));throw Error('Retry the saved expense request first.')}
    localStorage.setItem(storageKey,raw);if(localStorage.getItem(storageKey)!==raw)throw Error('Could not safely save the request.');setPending(entry);
    const response=await fetch('/sat/api/expenses/write/'+entry.action,{method:'POST',credentials:'same-origin',cache:'no-store',
      headers:{Accept:'application/json'},body:new URLSearchParams({csrf_token:options.csrf,scope:options.scope,payload:JSON.stringify(entry.payload)})});
    if(response.redirected||!response.headers.get('content-type')?.includes('application/json'))throw Error('Unconfirmed request. Retry the same entry.');
    const data=await response.json();
    if(!response.ok){
     if(!prior&&data.recorded===false&&data.scope===options.scope&&data.action===entry.action){localStorage.removeItem(storageKey);setPending(undefined)}
     throw Error(data.error||'Request not confirmed. Retry.');
    }
    if(data.recorded!==true||data.scope!==options.scope||data.action!==entry.action||!Number.isSafeInteger(data.result?.id))throw Error('Unconfirmed request. Retry.');
    localStorage.removeItem(storageKey);setPending(undefined);setRefresh(n=>n+1);setMessage('Recorded successfully.');
    if(entry.action!=='utility')await open(data.result.id);
   });
  }catch(e){setError(e instanceof Error?e.message:'Request not confirmed. Retry.')}
  finally{writing.current=false;setBusy(false)}
 }
 function send(event:FormEvent,action:string,payload:Record<string,unknown>){event.preventDefault();if(!blocked)void submit({action,payload})}
 return <section>
  <h2>Supplier bills and utilities</h2>
  {error&&<p role="alert" className="error">{error}</p>}{message&&<p role="status">{message}</p>}
  {pending&&<p>Unconfirmed {pending.action} request. <button type="button" disabled={busy||!ready} onClick={()=>void submit(pending)}>Retry saved request</button></p>}
  {!options?<p role="status">Loading billing options…</p>:<>
   {options.canConfigure&&<details><summary>Configure utility account</summary>
    <form onSubmit={e=>send(e,'utility',{name:accountName,kind:accountKind,reference:accountReference,supplierId:supplier})}><fieldset disabled={blocked} className="filters">
     <label>Account name<input required value={accountName} maxLength={120} onChange={e=>setAccountName(e.target.value)}/></label>
     <label>Utility type<select value={accountKind} onChange={e=>setAccountKind(e.target.value)}><option value="water">Water</option><option value="electricity">Electricity</option></select></label>
     <label>Account number<input required maxLength={120} value={accountReference} onChange={e=>setAccountReference(e.target.value)}/></label>
     <label>Find supplier<input value={supplierSearch} onChange={e=>{setSupplier(0);setSupplierSearch(e.target.value)}}/></label>
     <label>Utility supplier<select required value={supplier} onChange={e=>setSupplier(+e.target.value)}><option value={0} disabled>Select supplier</option>{options.suppliers.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
     {options.moreSuppliers&&<p className="small">Refine the supplier search.</p>}
     <button type="submit">Save utility account</button>
    </fieldset></form>
   </details>}
   <details><summary>New utility bill</summary><form onSubmit={e=>send(e,'bill',{accountId:account,productId:product,journalId:journal,month:month+'-01',date:billDate,due,reference,net})}>
    <fieldset disabled={blocked} className="filters">
     <label>Utility account<select required value={account} onChange={e=>setAccount(+e.target.value)}><option value={0} disabled>Select account</option>{options.accounts.map(a=><option key={a.id} value={a.id}>{a.name} · {a.kind} · {a.reference}</option>)}</select></label>
     <label>Find expense product<input value={productSearch} onChange={e=>{setProduct(0);setProductSearch(e.target.value)}}/></label>
     <label>Expense product<select required value={product} onChange={e=>setProduct(+e.target.value)}><option value={0} disabled>Select configured service product</option>{options.products.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
     {options.moreProducts&&<p className="small">Refine the product search.</p>}
     <label>Purchase journal<select required value={journal} onChange={e=>setJournal(+e.target.value)}><option value={0} disabled>Select journal</option>{options.journals.map(j=><option key={j.id} value={j.id}>{j.name}</option>)}</select></label>
     <label>Billing month<input type="month" required value={month} onChange={e=>setMonth(e.target.value)}/></label>
     <label>Bill date<input type="date" required value={billDate} onChange={e=>setBillDate(e.target.value)}/></label>
     <label>Due date<input type="date" required value={due} onChange={e=>setDue(e.target.value)}/></label>
     <label>Bill reference<input required maxLength={120} value={reference} onChange={e=>setReference(e.target.value)}/></label>
     <label>Net amount (LKR)<input required type="number" min="0.01" step="0.01" value={net} onChange={e=>setNet(e.target.value)}/></label>
     <p className="small">Review the native tax-inclusive total before posting.</p><button type="submit">Create draft utility bill</button>
    </fieldset></form></details>
   {canPurchase&&purchases&&<details><summary>Bill received materials</summary>
    <form onSubmit={e=>{const row=purchases.rows.find(p=>p.id===purchase);if(row)send(e,'purchase-bill',{orderId:row.id,snapshot:row.snapshot});else e.preventDefault()}}><fieldset className="filters" disabled={blocked}>
     <label>Purchase order<select required value={purchase} onChange={e=>setPurchase(+e.target.value)}><option value={0} disabled>Select received purchase</option>{purchases.rows.map(p=><option key={p.id} value={p.id}>{p.name} · {p.status}</option>)}</select></label>
     <button type="button" className="secondary" disabled={purchasePage===1} onClick={()=>{setPurchase(0);setPurchasePage(n=>n-1)}}>Previous purchases</button>
     <button type="button" className="secondary" disabled={!purchases.more} onClick={()=>{setPurchase(0);setPurchasePage(n=>n+1)}}>Next purchases</button>
     <button type="submit">Create or reopen supplier bill</button>
    </fieldset></form></details>}
   {bill&&<section>
    <h3>{bill.name} · {bill.supplier}</h3><p>{bill.reference} · {bill.state} · Total {amount(bill.currency,bill.total)} · Outstanding {amount(bill.currency,bill.outstanding)}</p>
    {bill.state==='draft'&&<form onSubmit={e=>{if(confirm('Post this native bill at the displayed total?'))send(e,'post',{billId:bill.id,reference:postRef,date:postDate,due:postDue,total:bill.total.toFixed(2)});else e.preventDefault()}}>
     <fieldset className="filters" disabled={blocked}><label>Supplier bill reference<input required maxLength={120} value={postRef} onChange={e=>setPostRef(e.target.value)}/></label>
     <label>Invoice date<input type="date" required value={postDate} onChange={e=>setPostDate(e.target.value)}/></label>
     <label>Payment due date<input type="date" required value={postDue} onChange={e=>setPostDue(e.target.value)}/></label>
     <button type="submit">Post bill</button></fieldset></form>}
    {bill.state==='posted'&&bill.outstanding>0&&bill.currency==='LKR'&&<form onSubmit={e=>send(e,'payment',{billId:bill.id,amount:payAmount,methodId:method,date:payDate,reference:voucher})}>
     <fieldset className="filters" disabled={blocked}><label>Payment amount (LKR)<input required type="number" min="0.01" step="0.01" max={bill.outstanding} value={payAmount} onChange={e=>setPayAmount(e.target.value)}/></label>
     <label>Payment method<select required value={method} onChange={e=>setMethod(+e.target.value)}><option value={0} disabled>Select method</option>{options.methods.map(m=><option key={m.id} value={m.id}>{m.name}</option>)}</select></label>
     <label>Payment date<input required type="date" value={payDate} onChange={e=>setPayDate(e.target.value)}/></label>
     <label>Unique voucher / cheque reference<input required maxLength={80} value={voucher} onChange={e=>setVoucher(e.target.value)}/></label>
     <button type="submit">Record payment</button></fieldset></form>}
    <h4>Payment history</h4><div className="table-wrap" role="region" aria-label="Supplier bill payment history table" tabIndex={0}><table aria-label="Supplier bill payment history"><thead><tr><th>Date</th><th>Voucher</th><th>Method</th><th>Payment amount</th><th>State</th></tr></thead><tbody>
     {bill.payments?.map(p=><tr key={p.id}><td>{p.date}</td><td>{p.reference}</td><td>{p.method}</td><td>{amount(p.currency,p.amount)}</td><td>{p.state} · {p.reconciled?'Reconciled':'Linked'}</td></tr>)}
     {!bill.payments?.length&&<tr><td colSpan={5}>No linked payments.</td></tr>}
    </tbody></table></div><p className="small">Amounts are full native payment values.</p>
   </section>}
   <h3>Vendor bill history{options.canConfigure?' / daily expense report':''}</h3>
   <div className="filters"><label>Find bill supplier<input value={supplierSearch} onChange={e=>{setSupplierFilter(0);setSupplier(0);setSupplierSearch(e.target.value);setPage(1)}}/></label>
    <label>Bill supplier filter<select value={supplierFilter} onChange={e=>{setSupplierFilter(+e.target.value);setPage(1)}}><option value={0}>All suppliers</option>{options.suppliers.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
    <label>Utility filter<select value={utilityFilter} onChange={e=>{setUtilityFilter(+e.target.value);setPage(1)}}><option value={0}>All supplier bills</option>{options.accounts.map(a=><option key={a.id} value={a.id}>{a.name}</option>)}</select></label>
    {options.canConfigure&&<label>Posted invoice date<input type="date" value={day} onChange={e=>{setDay(e.target.value);setPage(1)}}/></label>}
   </div>
   {bills?<><ReportExport title="Vendor bills" filename={`vendor-bills-${day||"filtered"}-page-${page}.csv`} headers={["Bill","Supplier","Reference","Utility","Month","Issued","Due","Currency","Total","Outstanding","State","Payment"]} rows={bills.rows.map(b=>[b.name,b.supplier,b.reference,b.utility,b.month,b.date,b.due,b.currency,b.total,b.outstanding,b.state,b.paymentState])}/><div className="table-wrap" role="region" aria-label="Vendor bill history table" tabIndex={0}><table aria-label="Vendor bill history"><thead><tr><th>Bill / supplier</th><th>Utility / month</th><th>Issued / due</th><th>Total</th><th>Outstanding</th><th>State</th><th></th></tr></thead><tbody>
    {bills.rows.map(b=><tr key={b.id}><td>{b.name}<br/>{b.supplier}<br/>{b.reference}</td><td>{b.utility||'—'} {b.month}</td><td>{b.date}<br/>{b.due}</td><td>{amount(b.currency,b.total)}</td><td>{amount(b.currency,b.outstanding)}</td><td>{b.state} / {b.paymentState}</td><td><button type="button" disabled={busy} className="secondary" onClick={()=>void open(b.id)}>Open</button></td></tr>)}
    {!bills.rows.length&&<tr><td colSpan={7}>No matching bills.</td></tr>}
   </tbody></table></div><div className="pagination"><button type="button" className="secondary" disabled={page===1} onClick={()=>setPage(n=>n-1)}>Previous bills</button><span>Page {page}</span><button type="button" className="secondary" disabled={!bills.more} onClick={()=>setPage(n=>n+1)}>Next bills</button></div></>:<p role="status">Loading vendor bills…</p>}
   {options.canConfigure&&<section>
    <h3>Daily supplier payments</h3><label>Payment report date<input type="date" value={paymentDay} onChange={e=>{setPaymentDay(e.target.value);setPaymentPage(1)}} required/></label>
    <p className="small">Native outbound vendor payments by payment date. In-process payments are not confirmed bank settlement.</p>
    {dailyPayments?<><ReportExport title="Supplier payments" filename={`supplier-payments-${paymentDay}-page-${paymentPage}.csv`} headers={["Supplier","Voucher","Journal","Method","Currency","Amount","State"]} rows={dailyPayments.rows.map(p=>[p.supplier,p.reference,p.journal,p.method,p.currency,p.amount,p.state])}/><div className="table-wrap" role="region" aria-label="Daily supplier payments table" tabIndex={0}><table aria-label="Daily supplier payments"><thead><tr><th>Supplier</th><th>Voucher</th><th>Journal / method</th><th>Amount</th><th>State</th></tr></thead><tbody>
      {dailyPayments.rows.map(p=><tr key={p.id}><td>{p.supplier}</td><td>{p.reference}</td><td>{p.journal} · {p.method}</td><td>{amount(p.currency,p.amount)}</td><td>{p.state}</td></tr>)}
      {!dailyPayments.rows.length&&<tr><td colSpan={5}>No supplier payments on this date.</td></tr>}
    </tbody></table></div><div className="pagination"><button type="button" className="secondary" disabled={paymentPage===1} onClick={()=>setPaymentPage(n=>n-1)}>Previous payments</button><span>Page {paymentPage}</span><button type="button" className="secondary" disabled={!dailyPayments.more} onClick={()=>setPaymentPage(n=>n+1)}>Next payments</button></div></>:<p role="status">Loading payment report…</p>}
   </section>}
  </>}
 </section>
}
