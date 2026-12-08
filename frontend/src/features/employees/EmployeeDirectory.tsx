import {useEffect,useRef,useState,type FormEvent} from 'react';

type Employee={id:number;name:string;active:boolean;revision:string};
type Directory={rows:Employee[];count:number;csrf:string};
type Draft={id?:number;name:string;active:boolean;revision?:string;key:string};

export function EmployeeDirectory({online}:{online:boolean}){
  const [query,setQuery]=useState('');
  const [status,setStatus]=useState('active');
  const [page,setPage]=useState(1);
  const [revision,setRevision]=useState(0);
  const [data,setData]=useState<Directory>();
  const [draft,setDraft]=useState<Draft>();
  const [error,setError]=useState('');
  const [message,setMessage]=useState('');
  const [busy,setBusy]=useState(false);
  const submitting=useRef(false);
  useEffect(()=>{
    const controller=new AbortController();
    setData(undefined);setError('');
    if(!online)return;
    fetch('/sat/api/employees/directory?'+new URLSearchParams({query,status,page:String(page)}),{credentials:'same-origin',cache:'no-store',signal:controller.signal})
      .then(async r=>{
        if(!r.ok||r.redirected||!r.headers.get('content-type')?.includes('application/json'))throw Error(r.status===403?'Employee management access is required.':'Directory unavailable. Sign in or refresh.');
        return r.json() as Promise<Directory>;
      })
      .then(r=>{if(!controller.signal.aborted)setData(r)})
      .catch(e=>{if(!controller.signal.aborted)setError(e.message)});
    return ()=>controller.abort();
  },[query,status,page,revision,online]);
  async function save(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(!draft||!data||!online||submitting.current)return;
    submitting.current=true;setBusy(true);setError('');setMessage('');
    const body=new URLSearchParams({name:draft.name,active:String(draft.active),request_key:draft.key,csrf_token:data.csrf});
    if(draft.id){body.set('employee_id',String(draft.id));body.set('revision',draft.revision||'')}
    try{
      const response=await fetch('/sat/api/employees/directory/save',{method:'POST',credentials:'same-origin',cache:'no-store',body});
      if(!response.ok||response.redirected||!response.headers.get('content-type')?.includes('application/json'))throw Error(response.status===409?'Employee changed or is still checked in. Refresh before editing.':'Save not confirmed. Retry the same details or search for the existing record before creating another.');
      const result=await response.json() as Employee;
      if(!Number.isInteger(result.id)||result.id<=0)throw Error('Save not confirmed. Retry the same details.');
      setDraft(undefined);setMessage('Employee saved.');setRevision(n=>n+1);
    }catch(e){setError(e instanceof Error?e.message:'Save not confirmed.')}
    finally{submitting.current=false;setBusy(false)}
  }
  return <div className="shell"><a className="skip-link" href="#main">Skip to content</a><aside><div className="nav-title">Operations</div><nav className="app-nav" aria-label="Operations"><a className="nav" href="/sat/">Stock finder</a><a className="nav" href="/sat/employees">Attendance</a><a className="nav active" aria-current="page" href="/sat/employees/directory">Employee directory</a><a className="nav" href="/sat/employees/wages">Salary records</a></nav><div className="nav-bottom"><a href="/web/session/logout?redirect=/sat/">Sign out</a></div></aside><main id="main" tabIndex={-1}>
    <header><h1>Employee directory</h1><button className="secondary" disabled={busy||!!draft||!data||!online} onClick={()=>setDraft({name:'',active:true,key:crypto.randomUUID()})}>New employee</button></header>
    <section className="filters"><label>Search employee<input value={query} maxLength={100} disabled={busy||!!draft} onChange={e=>{setQuery(e.target.value);setPage(1)}}/></label><label>Status<select value={status} disabled={busy||!!draft} onChange={e=>{setStatus(e.target.value);setPage(1)}}><option value="active">Active</option><option value="inactive">Inactive</option><option value="all">All</option></select></label><button className="secondary" disabled={busy||!online} onClick={()=>setRevision(n=>n+1)}>Refresh</button></section>
    {!online&&<p role="status">No connection. Employee records cannot be changed offline.</p>}
    {error&&<p className="error" role="alert">{error} <a href="/web/login?redirect=/sat/employees/directory">Sign in</a></p>}
    {message&&<p role="status">{message}</p>}
    {draft&&<form onSubmit={e=>void save(e)}><h2>{draft.id?'Edit employee':'Create employee'}</h2><fieldset disabled={busy||!online||!data} style={{border:0,padding:0,margin:0}}><section className="filters"><label>Name<input value={draft.name} required maxLength={120} onChange={e=>setDraft({...draft,name:e.target.value})}/></label>{draft.id&&<label>Status<select value={String(draft.active)} onChange={e=>setDraft({...draft,active:e.target.value==='true'})}><option value="true">Active</option><option value="false">Inactive</option></select></label>}</section><button type="submit" className="secondary">Save employee</button>{' '}<button type="button" className="secondary" onClick={()=>setDraft(undefined)}>Cancel</button></fieldset></form>}
    {data&&<><div className="table-wrap" role="region" aria-label="Employee records" tabIndex={0}><table><thead><tr><th scope="col">Name</th><th scope="col">Status</th><th scope="col">Action</th></tr></thead><tbody>{data.rows.map(e=><tr key={e.id}><td>{e.name}</td><td>{e.active?'Active':'Inactive'}</td><td><button className="secondary" aria-label={'Edit '+e.name} disabled={busy||!!draft} onClick={()=>setDraft({...e,key:crypto.randomUUID()})}>Edit</button></td></tr>)}{!data.rows.length&&<tr><td colSpan={3}>No employees found.</td></tr>}</tbody></table></div>
    <div className="pagination"><button className="secondary" disabled={busy||!!draft||page===1} onClick={()=>setPage(n=>n-1)}>Previous</button><span>Page {page}</span><button className="secondary" disabled={busy||!!draft||page*50>=data.count} onClick={()=>setPage(n=>n+1)}>Next</button></div></>}
    {!data&&online&&!error&&<p role="status">Loading employees…</p>}
    <p className="small">Inactive employees are retained for salary and attendance history. Use Salary records for financial details.</p>
  </main></div>
}
