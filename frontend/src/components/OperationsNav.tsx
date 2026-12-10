import {useEffect,useState} from 'react';

const destinations=[
  {key:'stock',href:'/sat/',name:'Stock finder'},
  {key:'dashboard',href:'/sat/?view=dashboard',name:'Dashboard'},
  {key:'production',href:'/sat/?production=1',name:'Production'},
  {key:'sales',href:'/sat/?view=sales',name:'Sales & billing'},
  {key:'purchasing',href:'/sat/?area=purchasing',name:'Purchasing and expenses'},
  {key:'attendance',href:'/sat/employees',name:'Employees'},
  {key:'directory',href:'/sat/employees/directory',name:'Employee directory'},
  {key:'attendanceHistory',href:'/sat/employees/attendance-history',name:'Attendance reports'},
  {key:'salary',href:'/sat/employees/wages',name:'Salary records'},
  {key:'updates',href:'/sat/?view=updates',name:'Updates'},
] as const;
type Destination=typeof destinations[number]['key'];
type Capabilities=Record<Destination,boolean>;

function isCapabilities(value:unknown):value is Capabilities {
  return typeof value==='object'&&value!==null&&destinations.every(d=>typeof (value as Record<string,unknown>)[d.key]==='boolean');
}

export function OperationsNav({active}:{active:Destination}){
  const [capabilities,setCapabilities]=useState<Capabilities>();
  const [expanded,setExpanded]=useState(false);
  useEffect(()=>{
    let request:AbortController|undefined;
    function reload(){
      request?.abort();setCapabilities(undefined);
      if(!navigator.onLine||document.hidden)return;
      const controller=new AbortController();request=controller;
      fetch('/sat/api/navigation',{credentials:'same-origin',cache:'no-store',signal:controller.signal})
        .then(async r=>{if(!r.ok||r.redirected||!r.headers.get('content-type')?.includes('application/json'))throw Error('Navigation unavailable');return r.json() as Promise<unknown>})
        .then(data=>{if(!controller.signal.aborted&&isCapabilities(data))setCapabilities(data)})
        .catch(()=>{if(!controller.signal.aborted)setCapabilities(undefined)});
    }
    reload();
    window.addEventListener('online',reload);window.addEventListener('offline',reload);
    document.addEventListener('visibilitychange',reload);
    return()=>{request?.abort();window.removeEventListener('online',reload);window.removeEventListener('offline',reload);document.removeEventListener('visibilitychange',reload)};
  },[]);
  return <>
    <div className="nav-title">Operations</div>
    {capabilities?.stock&&<a className={'nav mobile-stock-shortcut'+(active==='stock'?' active':'')} href="/sat/" aria-current={active==='stock'?'page':undefined}>Stock finder</a>}
    <button className="secondary mobile-nav-toggle" aria-controls="operations-nav" aria-expanded={expanded} onClick={()=>setExpanded(v=>!v)}>Menu</button>
    <nav id="operations-nav" className={'app-nav operations-nav'+(expanded?' expanded':'')} aria-label="Main navigation">
      {destinations.filter(d=>capabilities?.[d.key]||(!capabilities&&d.key===active)).map(d=>
        <a key={d.key} href={d.href} className={'nav'+(active===d.key?' active':'')+(d.key==='stock'&&capabilities?.stock?' stock-nav-link':'')} aria-current={active===d.key?'page':undefined}>{d.name}</a>)}
      {capabilities&&<a className="nav" href="/odoo">Management ↗</a>}
    </nav>
  </>
}
