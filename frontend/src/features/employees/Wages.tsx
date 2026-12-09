import {ReportExport} from '../../components/ReportExport';
import {OperationsNav} from '../../components/OperationsNav';
import {useEffect,useRef,useState,type FormEvent} from 'react';

type Employee={id:number;name:string};
type Wage={id:number;day:string;base:number;overtimeHours:number;overtime:number;gross:number;paid:number;deducted:number;outstanding:number};
type Advance={id:number;day:string;reference:string;amount:number;remaining:number;voided:boolean;accounting:string};
type Settlement={id:number;day:string;wageDay:string;reference:string;paid:number;deduction:number;advance:string|null;voided:boolean;accounting:string;allocationCount:number;paymentNumber:string|null};
type Correction={id:number;kind:Kind;reference:string;reason:string;before:string;after:string;date:string;target:number};
type Review={mode:'correct'|'verify';kind:Kind;id:number;label:string};
type SalaryAmounts={gross:number;paid:number;deducted:number;outstanding:number;advanceRemaining:number};
type FactorySummary={count:number;pageSize:number;rows:(Employee&SalaryAmounts&{active:boolean})[];totals:SalaryAmounts};
type Report={summary?:FactorySummary;employees:Employee[];employeesTruncated:boolean;csrf:string;wages:Wage[];advances:Advance[];settlements:Settlement[];outstanding:number;count:number;advanceCount:number;settlementCount:number;openWages:Wage[];openAdvances:Advance[];corrections:Correction[];correctionCount:number;unmatchedAdvances:number;unmatchedPayments:number;canVerify:boolean};
type Kind='wage'|'advance'|'settlement';
type SalaryIntent={key:string;action:string;state:'pending'|'done'|'rejected';employee:string;receiptId:number|null;error:string|null;payload:Record<string,string>|null};
type IntentStatus={scope:string;csrf:string;intent:SalaryIntent|null};
const money=(cents:number)=>new Intl.NumberFormat('en-LK',{style:'currency',currency:'LKR'}).format(cents/100);
const today=()=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Colombo',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());

function formatCorrection(kind:Kind,value:string){
  if(value==='Voided')return value;
  const [first,second,third]=value.split('/').map(Number);
  if(kind==='wage')return money(first)+' + '+money(third)+' OT ('+second+'h)';
  if(kind==='settlement')return money(first)+' paid / '+money(second)+' deducted';
  return money(first);
}

export function Wages(){
  const [query,setQuery]=useState('');
  const [employee,setEmployee]=useState(0);
  const [page,setPage]=useState(1);
  const [start,setStart]=useState('');
  const [end,setEnd]=useState('');
  const [review,setReview]=useState<Review>();
  const [revision,setRevision]=useState(0);
  const [report,setReport]=useState<Report>();
  const [kind,setKind]=useState<Kind>('wage');
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [message,setMessage]=useState('');
  const submitting=useRef(false);
  const [intentStatus,setIntentStatus]=useState<IntentStatus>();
  const [online,setOnline]=useState(navigator.onLine);
  const [intentRevision,setIntentRevision]=useState(0);
  useEffect(()=>{
    const update=()=>setOnline(navigator.onLine);
    window.addEventListener('online',update);window.addEventListener('offline',update);
    return ()=>{window.removeEventListener('online',update);window.removeEventListener('offline',update)};
  },[]);
  useEffect(()=>{
    const controller=new AbortController();setIntentStatus(undefined);
    if(!online)return;
    fetch('/sat/api/employees/wages/intent',{credentials:'same-origin',cache:'no-store',signal:controller.signal})
      .then(async r=>{
        if(!r.ok||r.redirected||!r.headers.get('content-type')?.includes('application/json'))throw Error('Could not check pending salary requests. Sign in or refresh.');
        const status=await r.json() as IntentStatus;
        const key=localStorage.getItem('sat.salary.last.v1:'+status.scope);
        if(key&&status.intent?.state!=='pending'&&status.intent?.key!==key){
          const exact=await fetch('/sat/api/employees/wages/intent?'+new URLSearchParams({key}),{credentials:'same-origin',cache:'no-store',signal:controller.signal});
          if(!exact.ok||exact.redirected||!exact.headers.get('content-type')?.includes('application/json'))throw Error('Could not check saved salary receipt. Refresh or sign in.');
          const result=await exact.json() as IntentStatus;
          if(result.scope!==status.scope)throw Error('Account changed. Refresh before recording.');
          if(result.intent)return result;
        }
        return status;
      })
      .then(r=>{if(!controller.signal.aborted)setIntentStatus(r)})
      .catch(e=>{if(!controller.signal.aborted)setError(e.message)});
    return ()=>controller.abort();
  },[online,intentRevision]);
  const blocked=!online||!intentStatus||intentStatus.intent?.state==='pending';
  async function commitIntent(status:IntentStatus,key:string){
    const body=new URLSearchParams({csrf_token:status.csrf,account_scope:status.scope,request_key:key});
    const r=await fetch('/sat/api/employees/wages/intent/commit',{method:'POST',credentials:'same-origin',cache:'no-store',body});
    if(!r.ok||r.redirected||!r.headers.get('content-type')?.includes('application/json'))throw Error('Salary result not confirmed. Refresh and retry the saved request.');
    const result=await r.json() as {scope:string;intent:SalaryIntent};
    if(result.scope!==status.scope||result.intent?.key!==key||!['done','rejected'].includes(result.intent.state))throw Error('Salary result not confirmed. Refresh and retry the saved request.');
    setIntentStatus({...status,intent:result.intent});
    if(result.intent.state==='rejected'){setError(result.intent.error||'Salary request rejected.');return false}
    setMessage('Record confirmed. Receipt #'+result.intent.receiptId);setReview(undefined);setReport(undefined);setPage(1);setRevision(n=>n+1);
    return true;
  }
  async function retryIntent(){
    const status=intentStatus;if(!status?.intent||status.intent.state!=='pending'||!online||submitting.current)return;
    submitting.current=true;setBusy(true);setError('');setMessage('');
    try{localStorage.setItem('sat.salary.last.v1:'+status.scope,status.intent.key);await commitIntent(status,status.intent.key)}
    catch(e){setError(e instanceof Error?e.message:'Salary result not confirmed.')}
    finally{submitting.current=false;setBusy(false);setIntentRevision(n=>n+1)}
  }
  useEffect(()=>{
    const controller=new AbortController();
    setReport(undefined);
    if(!online)return;
    const params=new URLSearchParams({query,page:String(page)});
    if(employee)params.set('employee_id',String(employee));
    if(start)params.set('start',start);
    if(end)params.set('end',end);
    fetch('/sat/api/employees/wages?'+params,{credentials:'same-origin',cache:'no-store',signal:controller.signal})
      .then(async r=>{if(!r.ok||!r.headers.get('content-type')?.includes('application/json'))throw new Error(r.status===403?'Salary access is required.':'Could not load salary records.');return r.json() as Promise<Report>})
      .then(r=>{if(!controller.signal.aborted)setReport(r)})
      .catch(e=>{if(!controller.signal.aborted)setError(e.message)});
    return ()=>controller.abort();
  },[query,employee,page,revision,start,end,online]);
  async function save(event:FormEvent<HTMLFormElement>, action?:Review){
    event.preventDefault();
    if(!report||!employee||submitting.current||blocked||!intentStatus)return;
    const form=event.currentTarget;
    const body=new URLSearchParams();
    for(const [key,value] of new FormData(form))if(typeof value==='string')body.set(key,value);
    const extra=new FormData(form).getAll('additional_ids').filter(v=>typeof v==='string');
    if(extra.length)body.set('additional_ids',extra.join(','));
    body.set('kind',action?.kind??kind);if(action)body.set('record_id',String(action.id));body.set('employee_id',String(employee));body.set('csrf_token',intentStatus.csrf);
    submitting.current=true;setBusy(true);setError('');setMessage('');
    try{
      const key=crypto.randomUUID();
      localStorage.setItem('sat.salary.last.v1:'+intentStatus.scope,key);
      body.set('request_key',key);body.set('action',action?.mode??'record');body.set('account_scope',intentStatus.scope);
      const response=await fetch('/sat/api/employees/wages/intent/stage',{method:'POST',credentials:'same-origin',cache:'no-store',body});
      if(!response.ok||response.redirected||!response.headers.get('content-type')?.includes('application/json'))throw Error('Salary request not confirmed. Refresh to check for a saved request before trying again.');
      const staged=await response.json() as {scope:string;intent:SalaryIntent};
      if(staged.scope!==intentStatus.scope||staged.intent?.key!==key)throw Error('Salary request not confirmed. Refresh to check for a saved request.');
      setIntentStatus({...intentStatus,intent:staged.intent});
      if(await commitIntent(intentStatus,key))form.reset();
    }catch(e){setError(e instanceof Error?e.message:'Record not confirmed.')}
    finally{submitting.current=false;setBusy(false);setIntentRevision(n=>n+1)}
  }
  async function discardIntent(){
    const status=intentStatus;if(!status?.intent||status.intent.state!=='pending'||!online||submitting.current)return;
    if(!window.confirm('Discard this unsubmitted salary request? A confirmed native transaction will not be undone.'))return;
    submitting.current=true;setBusy(true);setError('');
    try{
      const body=new URLSearchParams({csrf_token:status.csrf,account_scope:status.scope,request_key:status.intent.key});
      const r=await fetch('/sat/api/employees/wages/intent/discard',{method:'POST',credentials:'same-origin',cache:'no-store',body});
      if(!r.ok||r.redirected||!r.headers.get('content-type')?.includes('application/json'))throw Error('Discard not confirmed. Refresh saved requests.');
      const result=await r.json() as {scope:string;intent:SalaryIntent};
      if(result.scope!==status.scope||result.intent?.key!==status.intent.key)throw Error('Discard not confirmed.');
      setMessage(result.intent.state==='done'?'Request was already confirmed; no transaction was undone.':'Unsubmitted request discarded.');
      setReport(undefined);setRevision(n=>n+1);
    }catch(e){setError(e instanceof Error?e.message:'Discard not confirmed.')}
    finally{submitting.current=false;setBusy(false);setIntentRevision(n=>n+1)}
  }
  const number=(name:string,label:string,required=false)=><label>{label}<input name={name} type="number" min="0" max="10000000" step="0.01" defaultValue={required?'':'0'} required={required}/></label>;
  return <div className="shell"><a className="skip-link" href="#main-content">Skip to content</a><aside><OperationsNav active="salary"/><div className="nav-bottom"><a href="/web/session/logout?redirect=/sat/">Sign out</a></div></aside><main id="main-content" tabIndex={-1}>
    <header><h1>Salary records</h1><button className="secondary" disabled={busy} onClick={()=>{setError('');setReport(undefined);setRevision(n=>n+1);setIntentRevision(n=>n+1)}}>Refresh</button></header>
    <section className="filters"><label>Search employee<input value={query} maxLength={100} disabled={busy} onChange={e=>{setReview(undefined);setQuery(e.target.value);setEmployee(0);setPage(1);setReport(undefined);setError('')}}/></label><label>Employee<select aria-label="Employee" value={employee} disabled={busy||!report} onChange={e=>{setReview(undefined);setEmployee(Number(e.target.value));setPage(1);setReport(undefined);setError('')}}><option value={0}>All employees</option>{report?.employees.map(e=><option key={e.id} value={e.id}>{e.name}</option>)}</select></label><label>Report from<input type="date" value={start} disabled={busy} onChange={e=>{setReport(undefined);setReview(undefined);setError('');setPage(1);setStart(e.target.value)}}/></label><label>Report to<input type="date" value={end} disabled={busy} onChange={e=>{setReport(undefined);setReview(undefined);setError('');setPage(1);setEnd(e.target.value)}}/></label></section>
    {error&&<p role="alert" className="error">{error} <a href="/web/login?redirect=/sat/employees/wages">Sign in</a></p>}{message&&<p role="status">{message}</p>}
    {!online&&<p role="status">No connection. Salary changes are disabled.</p>}
    {online&&!intentStatus&&<p role="status">Checking saved salary requests…</p>}
    {intentStatus?.intent?.state==='pending'&&<section><h2>Pending salary request</h2><p>{intentStatus.intent.employee} · {intentStatus.intent.action} · {intentStatus.intent.payload?.kind} · {intentStatus.intent.payload?.day||''} · {intentStatus.intent.payload?.reference||intentStatus.intent.payload?.payment_number||''}</p><p className="small">This request is saved securely on the server. Retry the same request before recording anything else.</p><button className="secondary" disabled={busy||!online} onClick={()=>void retryIntent()}>Retry saved salary request</button>{' '}<button className="secondary" disabled={busy||!online} onClick={()=>void discardIntent()}>Discard unsubmitted request</button></section>}
    {intentStatus?.intent?.state==='done'&&<p role="status">Last salary request confirmed: receipt #{intentStatus.intent.receiptId}.</p>}
    {intentStatus?.intent?.state==='rejected'&&<p role="status">Last salary request rejected: {intentStatus.intent.error}.</p>}
    {!report&&!error&&<p role="status">Loading salary records…</p>}{report?.employeesTruncated&&<p className="small">Search to find more employees.</p>}
    {!employee&&report?.summary&&<section className="salary-summary" aria-label="Factory salary report">
      <style>{'@media print{.salary-summary button,.salary-summary .pagination,aside,header .secondary,.filters{display:none!important}.shell{display:block}main{padding:0;max-width:none}.table-wrap{overflow:visible}table{white-space:normal}th,td{padding:4px}}'}</style>
      <div className="list-header"><h2>Factory salary report</h2><button className="secondary" onClick={()=>window.print()}>Print current page</button></div>
      <p>Employee search: {query||'All employees'} · Wage dates: {start||'All earlier dates'} to {end||'All later dates'}</p>
      <p className="small">Current recorded balances for selected wage dates, not historical balances or verified accounting totals. Outstanding advances include all issue dates. Totals cover all matching employees, including inactive employees.</p>
      <ReportExport title="Factory salary" filename={`factory-salary-page-${page}.csv`} headers={["Employee","Status","Gross wages (LKR)","Recorded paid (LKR)","Advance deductions (LKR)","Outstanding salary (LKR)","Outstanding advances all dates (LKR)"]} rows={report.summary.rows.map(row=>[row.name,row.active?"Active":"Inactive",money(row.gross),money(row.paid),money(row.deducted),money(row.outstanding),money(row.advanceRemaining)])}/><div className="table-wrap" tabIndex={0} role="region" aria-label="Factory salary report table"><table aria-label="Factory salaries"><thead><tr><th>Employee</th><th>Gross wages</th><th>Recorded paid</th><th>Advance deductions</th><th>Outstanding salary</th><th>Outstanding advances (all dates)</th></tr></thead>
      <tbody>{report.summary.rows.map(row=><tr key={row.id}><td>{row.name}{!row.active&&' (Inactive)'}</td><td className="number">{money(row.gross)}</td><td className="number">{money(row.paid)}</td><td className="number">{money(row.deducted)}</td><td className="number">{money(row.outstanding)}</td><td className="number">{money(row.advanceRemaining)}</td></tr>)}{!report.summary.rows.length&&<tr><td colSpan={6}>No matching employees.</td></tr>}</tbody>
      <tfoot><tr><th scope="row">All matching employees</th><td className="number">{money(report.summary.totals.gross)}</td><td className="number">{money(report.summary.totals.paid)}</td><td className="number">{money(report.summary.totals.deducted)}</td><td className="number">{money(report.summary.totals.outstanding)}</td><td className="number">{money(report.summary.totals.advanceRemaining)}</td></tr></tfoot></table></div>
      <div className="pagination"><button className="secondary" disabled={page===1} onClick={()=>{setReport(undefined);setPage(p=>p-1)}}>Previous</button><span>Page {page} · {report.summary.count} employees</span><button className="secondary" disabled={page*report.summary.pageSize>=report.summary.count} onClick={()=>{setReport(undefined);setPage(p=>p+1)}}>Next</button></div>
    </section>}
    {!!employee&&report&&<>
      <h2>Recorded outstanding wages (selected dates): {money(report.outstanding)}</h2>
      <p className="small">Balances include recorded amounts, not only reconciled accounting payments. Unmatched in selected dates: {report.unmatchedAdvances} advances, {report.unmatchedPayments} salary payments. Check linked entries marked review.</p>
      <form onSubmit={e=>void save(e)} key={kind+'-'+employee}>
        <fieldset disabled={busy||blocked} style={{border:0,padding:0,margin:0}}>
          <section className="filters">
            <label>Record type<select aria-label="Record type" value={kind} onChange={e=>{setKind(e.target.value as Kind);setError('')}}><option value="wage">Daily wage</option><option value="advance">Advance issued</option><option value="settlement">Salary payment / deduction</option></select></label>
            <label>Date<input name="day" type="date" defaultValue={today()} max={today()} required/></label>
            {kind==='wage'&&<>{number('base','Approved daily wage (LKR)',true)}<label>Approved overtime hours<input name="overtime_hours" type="number" min="0" max="24" step="0.01" defaultValue="0" required/></label>{number('overtime','Approved overtime pay (LKR)')}</>}
            {kind==='advance'&&<>{number('advance','Amount issued (LKR)',true)}<label>Advance reference<input name="reference" required maxLength={100}/></label></>}
            {kind==='settlement'&&<><label>Wage date<select aria-label="Wage date" name="wage_id" defaultValue=""><option value="">Enter a wage date below</option>{report.openWages.map(w=><option key={w.id} value={w.id}>{w.day} — {money(w.outstanding)} due</option>)}</select></label><label>Other wage date<input name="wage_day" type="date" max={today()}/></label>{number('payment','Amount paid (LKR)')}<label>Advance<select aria-label="Advance" name="advance_id" defaultValue=""><option value="">No advance deduction</option>{report.openAdvances.map(a=><option key={a.id} value={a.id}>{a.reference} — {money(a.remaining)} left</option>)}</select></label><label>Other advance reference<input name="advance_reference" maxLength={100}/></label>{number('deduction','Approved advance deduction (LKR)')}<label>Payment / deduction reference<input name="reference" required maxLength={100}/></label></>}
          </section>
          <button type="submit" className="secondary">{busy?'Saving…':'Save record'}</button>
        </fieldset>
      </form>
      {review&&<form key={review.mode+'-'+review.kind+'-'+review.id} onSubmit={e=>void save(e,review)} style={{marginTop:24}}>
        <h2>{review.mode==='verify'?'Match native payment':'Correct recording'} — {review.label}</h2>
        <fieldset disabled={busy||blocked} style={{border:0,padding:0,margin:0}}>
          <section className="filters">
            {review.mode==='verify'?<><label>Odoo payment number<input name="payment_number" required maxLength={100}/></label>{review.kind==='settlement'&&<div><p>Optional: include other recorded payments on the same payment date. The sum of selected paid amounts must equal the native Odoo payment exactly.</p>{report.settlements.filter(s=>s.id!==review.id&&!s.voided&&s.paid>0&&s.accounting==='unverified'&&s.day===report.settlements.find(r=>r.id===review.id)?.day).map(s=><label className="choice" key={s.id}><input type="checkbox" name="additional_ids" value={s.id}/>{s.reference} — wage {s.wageDay}: {money(s.paid)}</label>)}</div>}</>:<>
              <label>Correction reference<input name="reference" required maxLength={100}/></label><label>Reason<input name="reason" required maxLength={500}/></label>
              {review.kind==='wage'&&<>{number('base','Corrected approved wage (LKR)',true)}<label>Approved overtime hours<input name="overtime_hours" type="number" min="0" max="24" step="0.01" defaultValue="0" required/></label>{number('overtime','Corrected overtime pay (LKR)')}</>}
              {review.kind!=='wage'&&<p className="small">Void an erroneous recording only. Linked payments must first be canceled or fully reversed in Odoo Accounting. This does not return money. Correcting a grouped native payment voids all of its recorded allocations together after full native reversal.</p>}
            </>}
          </section>
          <button type="submit" className="secondary">{busy?'Saving…':review.mode==='verify'?'Verify payment':review.kind==='wage'?'Save correction':'Void recording'}</button>{' '}
          <button type="button" className="secondary" onClick={()=>setReview(undefined)}>Cancel</button>
        </fieldset>
      </form>}
      <h2 style={{marginTop:24}}>Daily wages</h2><div className="table-wrap" role="region" tabIndex={0} aria-label="Daily wages table"><table aria-label="Daily wages"><thead><tr><th>Date</th><th>Wage</th><th>OT hours</th><th>OT pay</th><th>Total</th><th>Paid</th><th>Advance deducted</th><th>Outstanding</th><th>Action</th></tr></thead><tbody>{report.wages.map(w=><tr key={w.id}><td>{w.day}</td><td>{money(w.base)}</td><td>{w.overtimeHours}</td><td>{money(w.overtime)}</td><td>{money(w.gross)}</td><td>{money(w.paid)}</td><td>{money(w.deducted)}</td><td>{money(w.outstanding)}</td><td><button className="secondary" disabled={busy} onClick={()=>setReview({mode:'correct',kind:'wage',id:w.id,label:w.day})}>Correct</button></td></tr>)}{!report.wages.length&&<tr><td colSpan={9}>No wages on this page.</td></tr>}</tbody></table></div>
      <h2 style={{marginTop:24}}>Advances</h2><div className="table-wrap" role="region" tabIndex={0} aria-label="Advances table"><table aria-label="Advances"><thead><tr><th>Date</th><th>Reference</th><th>Issued</th><th>Remaining</th><th>Accounting</th><th>Action</th></tr></thead><tbody>{report.advances.map(a=><tr key={a.id}><td>{a.day}</td><td>{a.reference}</td><td>{money(a.amount)}</td><td>{money(a.remaining)}</td><td>{a.accounting}</td><td>{!a.voided&&(a.accounting==='unverified'||(report.canVerify&&a.accounting==='review'))&&<><button className="secondary" disabled={busy} onClick={()=>setReview({mode:'correct',kind:'advance',id:a.id,label:a.reference})}>Void entry</button>{' '}{report.canVerify&&a.accounting==='unverified'&&<button className="secondary" disabled={busy} onClick={()=>setReview({mode:'verify',kind:'advance',id:a.id,label:a.reference})}>Match payment</button>}</>}</td></tr>)}{!report.advances.length&&<tr><td colSpan={6}>No advances on this page.</td></tr>}</tbody></table></div>
      <h2 style={{marginTop:24}}>Salary payment history</h2><div className="table-wrap" role="region" tabIndex={0} aria-label="Salary payment history table"><table aria-label="Salary payment history"><thead><tr><th>Date</th><th>Wage date</th><th>Reference</th><th>Paid</th><th>Advance</th><th>Deducted</th><th>Accounting</th><th>Action</th></tr></thead><tbody>{report.settlements.map(s=><tr key={s.id}><td>{s.day}</td><td>{s.wageDay}</td><td>{s.reference}</td><td>{money(s.paid)}</td><td>{s.advance||'—'}</td><td>{money(s.deduction)}</td><td>{s.accounting}{s.paymentNumber&&<small> · {s.paymentNumber}</small>}{s.allocationCount>1&&<small> · {s.allocationCount} allocations</small>}</td><td>{!s.voided&&(s.accounting==='unverified'||s.accounting==='not applicable'||(report.canVerify&&s.accounting==='review'))&&<><button className="secondary" disabled={busy} onClick={()=>setReview({mode:'correct',kind:'settlement',id:s.id,label:s.reference})}>Void entry</button>{' '}{report.canVerify&&s.paid>0&&s.accounting==='unverified'&&<button className="secondary" disabled={busy} onClick={()=>setReview({mode:'verify',kind:'settlement',id:s.id,label:s.reference})}>Match payment</button>}</>}</td></tr>)}{!report.settlements.length&&<tr><td colSpan={8}>No payments on this page.</td></tr>}</tbody></table></div>
      <h2 style={{marginTop:24}}>Correction history</h2><div className="table-wrap" role="region" tabIndex={0} aria-label="Correction history table"><table aria-label="Correction history"><thead><tr><th>Date</th><th>Record</th><th>Reference</th><th>Reason</th><th>Before / after</th></tr></thead><tbody>{report.corrections.map(c=><tr key={c.id}><td>{new Date(c.date).toLocaleString('en-LK',{timeZone:'Asia/Colombo'})}</td><td>{c.kind} #{c.target}</td><td>{c.reference}</td><td>{c.reason}</td><td>{formatCorrection(c.kind,c.before)} → {formatCorrection(c.kind,c.after)}</td></tr>)}{!report.corrections.length&&<tr><td colSpan={5}>No corrections on this page.</td></tr>}</tbody></table></div>
      <div className="pagination"><button className="secondary" disabled={busy||page===1} onClick={()=>{setReport(undefined);setPage(p=>p-1)}}>Previous</button><span>Page {page}</span><button className="secondary" disabled={busy||page*50>=Math.max(report.count,report.advanceCount,report.settlementCount,report.correctionCount)} onClick={()=>{setReport(undefined);setPage(p=>p+1)}}>Next</button></div>
    </>}
  </main></div>
}
