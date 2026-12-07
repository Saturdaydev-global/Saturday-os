import {useEffect, useRef, useState, type FormEvent} from 'react';
import {get, type Named} from '../../api';
import {formatQuantity} from '../../domain';

interface Receipt extends Named {
  supplier: string; origin: string; state: string; deliveryNote: string; representative: string;
  employeeId: number; canReceive: boolean; keepsBackorders: boolean; backorders: Named[];
  moves: (Named & {unit: string; ordered: number; quantity: number})[];
}
interface Options {csrf: string; scope: string; rows: Receipt[]; employees: Named[]; count: number; pageSize: number}

export function Receiving({warehouseId, onReceived,purchaseRefresh}: {warehouseId: number; onReceived: () => void;purchaseRefresh:number}) {
  const [options,setOptions]=useState<Options>();
  const [selected,setSelected]=useState<Receipt>();
  const [page,setPage]=useState(1);
  const [refresh,setRefresh]=useState(0);
  const [note,setNote]=useState('');
  const [representative,setRepresentative]=useState('');
  const [employee,setEmployee]=useState(0);
  const [quantities,setQuantities]=useState<Record<number,string>>({});
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const writing=useRef(false);
  const scope=options?.scope;
  const storageKey=scope?'sat.receiving.pending.v1:'+scope:'';
  const params=new URLSearchParams({warehouse_id:String(warehouseId),page:String(page)});
  const listUrl='/sat/api/purchasing/receipts?'+params;

  function populate(receipt:Receipt) {
    setSelected(receipt);setNote(receipt.deliveryNote);setRepresentative(receipt.representative);
    setEmployee(receipt.employeeId);
    setQuantities(Object.fromEntries(receipt.moves.map(move=>[move.id,receipt.state==='done'?String(move.quantity):''])));
  }

  useEffect(()=>{
    const c=new AbortController();
    setOptions(undefined);setError('');
    get<Options>(listUrl,c.signal).then(async data=>{
      if(c.signal.aborted)return;
      const pending=localStorage.getItem('sat.receiving.pending.v1:'+data.scope);
      if(pending){
        const saved=JSON.parse(pending) as {id:number;warehouseId:number};
        if(saved.warehouseId!==warehouseId)throw Error('An unresolved receipt is in another warehouse. Select that warehouse before continuing.');
        if(!Number.isSafeInteger(saved.id)||saved.id<=0)throw Error('Invalid saved receipt. Contact Management.');
        const receipt=await get<Receipt>(listUrl+'&receipt_id='+saved.id,c.signal);
        if(c.signal.aborted)return;
        populate(receipt);
        if(receipt.state==='done')localStorage.removeItem('sat.receiving.pending.v1:'+data.scope);
      }
      if(!c.signal.aborted)setOptions(data);
    }).catch(e=>{if(!c.signal.aborted)setError(e instanceof Error?e.message:'Could not load receipts.');});
    return()=>c.abort();
  },[listUrl,refresh,warehouseId,purchaseRefresh]);

  async function open(id:number) {
    if(writing.current||!options)return;
    setError('');setBusy(true);
    try{
      const saved=localStorage.getItem(storageKey);
      if(saved&&JSON.parse(saved).id!==id)throw Error('Reopen the unresolved receipt before selecting another.');
      populate(await get<Receipt>(listUrl+'&receipt_id='+id));
    }catch(e){setError(e instanceof Error?e.message:'Could not load receipt.')}
    finally{setBusy(false)}
  }

  async function receive(event:FormEvent) {
    event.preventDefault();
    if(writing.current||!options||!selected?.canReceive)return;
    if(!navigator.onLine||!navigator.locks){setError('Reconnect in a supported secure browser before receiving.');return}
    if(!selected.moves.every(m=>quantities[m.id]?.trim()))return;
    const receiptId=selected.id;
    const values=Object.fromEntries(selected.moves.map(m=>[String(m.id),Number(quantities[m.id])]));
    writing.current=true;setBusy(true);setError('');
    try{
      await navigator.locks.request(storageKey,{ifAvailable:true},async lock=>{
        if(!lock)throw Error('Another tab is receiving goods. Reopen the same receipt.');
        const saved=localStorage.getItem(storageKey);
        if(saved&&JSON.parse(saved).id!==receiptId)throw Error('Reopen the unresolved receipt before receiving another.');
        localStorage.setItem(storageKey,JSON.stringify({id:receiptId,warehouseId}));
        const response=await fetch('/sat/api/purchasing/receive',{
          method:'POST',credentials:'same-origin',cache:'no-store',
          headers:{Accept:'application/json'},
          body:new URLSearchParams({csrf_token:options.csrf,scope:options.scope,payload:JSON.stringify({
            receiptId,deliveryNote:note,representative,employeeId:employee,quantities:values,
          })}),
        });
        if(response.redirected||!response.headers.get('content-type')?.includes('application/json'))throw Error('No confirmed result. Reopen this receipt before entering another.');
        const result=await response.json() as Receipt & {recorded?:boolean;error?:string};
        if(!response.ok){
          if(!saved&&result.recorded===false&&response.status===400)localStorage.removeItem(storageKey);
          throw Error(result.error||'Receipt not confirmed. Reopen this receipt.');
        }
        if(result.recorded!==true||result.id!==receiptId||result.state!=='done')throw Error('Receipt not confirmed. Reopen this receipt.');
        localStorage.removeItem(storageKey);populate(result);
        setRefresh(n=>n+1);onReceived();
      });
    }catch(e){setError(e instanceof Error?e.message:'Receipt not confirmed. Reopen this receipt.')}
    finally{writing.current=false;setBusy(false)}
  }
  return <section>
    <div className="list-header"><h2>Receive raw materials</h2><button className="secondary" disabled={busy} onClick={()=>setRefresh(n=>n+1)}>Refresh receipts</button></div>
    {error&&<p className="error" role="alert">{error}</p>}
    {!options&&!error&&<p role="status">Loading receipts…</p>}
    {options&&<>
      <label>Purchase receipt<select value={selected?.id||0} disabled={busy} onChange={e=>void open(Number(e.target.value))}>
        <option value={0} disabled>Select receipt</option>
        {selected&&!options.rows.some(row=>row.id===selected.id)&&<option value={selected.id}>{selected.name}</option>}
        {options.rows.map(row=><option key={row.id} value={row.id}>{row.name} · {row.supplier} · {row.state}</option>)}
      </select></label>
      <div className="pagination"><button className="secondary" disabled={page===1||busy} onClick={()=>setPage(n=>n-1)}>Previous receipts</button><span>Page {page}</span><button className="secondary" disabled={page*options.pageSize>=options.count||busy} onClick={()=>setPage(n=>n+1)}>Next receipts</button></div>
      {!options.rows.length&&!selected&&<p>No confirmed raw material receipts in this warehouse.</p>}
      {selected&&<form onSubmit={receive}>
        <h3>{selected.name} — {selected.supplier}</h3>
        <p className="small">{selected.origin} · {selected.state==='done'?'Received':selected.state}</p>
        <fieldset disabled={busy||!selected.canReceive} style={{border:0,padding:0,margin:0,minWidth:0}}>
          <section className="filters">
            <label>Delivery note<input required maxLength={120} value={note} onChange={e=>setNote(e.target.value)}/></label>
            <label>Supplier representative<input required maxLength={120} value={representative} onChange={e=>setRepresentative(e.target.value)}/></label>
            <label>Receiving employee<select required value={employee} onChange={e=>setEmployee(Number(e.target.value))}>
              <option value={0} disabled>Select employee</option>{options.employees.map(row=><option key={row.id} value={row.id}>{row.name}</option>)}
            </select></label>
          </section>
          {selected.moves.map(move=><label key={move.id}>{move.name} ({move.unit}) — {selected.state==='done'?'Received':'Ordered '+formatQuantity(move.ordered)}
            <input aria-label={`Received quantity for ${move.name}`} required type="number" min="0" max={move.ordered} step="any" value={quantities[move.id]??''} onChange={e=>setQuantities(old=>({...old,[move.id]:e.target.value}))}/>
          </label>)}
          {selected.canReceive&&<><p className="small">{selected.keepsBackorders?'Unreceived quantities will stay open as a native backorder.':'This receipt type requires the full ordered quantity.'}</p><button type="submit">Confirm receipt</button></>}
        </fieldset>
        {selected.state==='done'&&<p role="status">Receipt {selected.name} recorded.</p>}
        {selected.state!=='done'&&!selected.canReceive&&<p>Specialized or unavailable transfer. Ask an authorized inventory manager.</p>}
        {selected.backorders.map(row=><button key={row.id} type="button" className="secondary" disabled={busy} onClick={()=>void open(row.id)}>Open backorder {row.name}</button>)}
      </form>}
    </>}
  </section>;
}
