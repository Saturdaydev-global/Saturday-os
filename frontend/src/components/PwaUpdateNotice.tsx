import {useEffect,useState} from 'react';
import {observeWorkerUpdates} from '../pwa';

export function PwaUpdateNotice(){
  const [available,setAvailable]=useState(false);
  useEffect(()=>{
    if(!('serviceWorker' in navigator)||!location.pathname.startsWith('/sat/'))return;
    const worker=navigator.serviceWorker;
    const stop=observeWorkerUpdates(worker,()=>setAvailable(true));
    let registration:ServiceWorkerRegistration|undefined;
    let lastCheck=Date.now();
    let stopped=false;
    const check=()=>{
      if(!registration||!navigator.onLine||document.hidden||Date.now()-lastCheck<60_000)return;
      lastCheck=Date.now();
      void registration.update().catch(()=>{/* A later navigation may retry. */});
    };
    void worker.register('/sat/sw.js',{scope:'/sat/',updateViaCache:'none'}).then(r=>{
      if(!stopped)registration=r;
    }).catch(()=>{/* The online application still works without installation. */});
    document.addEventListener('visibilitychange',check);
    window.addEventListener('online',check);
    return()=>{stopped=true;stop();document.removeEventListener('visibilitychange',check);window.removeEventListener('online',check);};
  },[]);
  if(!available)return null;
  return <section className="pwa-update-notice" aria-label="Application update"><p role="status">An application update is available. Finish or recover pending transactions and save unfinished work before reloading.</p><button className="secondary" onClick={()=>{if(window.confirm('Reload after saving work and resolving pending requests?'))location.reload();}}>Reload when ready</button></section>;
}
