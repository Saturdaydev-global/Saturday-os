import {MutationError,type Bill,type Pending} from './api.ts';

const prefix='sat.sales.pending.v1:';
const actions=['generate','payment','cancel','dispatch','correct','return','refund'];

export function intentStorageKey(scope:string):string {
  if(!/^[a-f0-9]{64}$/.test(scope)) throw new Error('Invalid sales account scope.');
  return prefix+scope;
}

export function loadIntent(storage:Storage,scope:string):Pending|undefined {
  const raw=storage.getItem(intentStorageKey(scope));
  if(raw===null)return;
  const value:unknown=JSON.parse(raw);
  if(typeof value!=='object'||value===null||!('action' in value)||typeof value.action!=='string'
      ||!actions.includes(value.action)||!('payload' in value)||typeof value.payload!=='object'
      ||value.payload===null||!('key' in value.payload)||typeof value.payload.key!=='string'
      ||!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value.payload.key)){
    throw new Error('Saved sales request is invalid. Contact Management before submitting another.');
  }
  return value as Pending;
}

export function saveIntent(storage:Storage,scope:string,pending:Pending):void {
  const existing=loadIntent(storage,scope);
  if(existing&&JSON.stringify(existing)!==JSON.stringify(pending)){
    throw new Error('An unresolved sales request already exists. Retry it first.');
  }
  storage.setItem(intentStorageKey(scope),JSON.stringify(pending));
  if(JSON.stringify(loadIntent(storage,scope))!==JSON.stringify(pending)){
    throw new Error('Could not save the sales request safely.');
  }
}

export function clearIntent(storage:Storage,scope:string,pending:Pending):void {
  const existing=loadIntent(storage,scope);
  if(!existing||JSON.stringify(existing)!==JSON.stringify(pending)){
    throw new Error('Saved sales request changed. Refresh before continuing.');
  }
  storage.removeItem(intentStorageKey(scope));
  if(loadIntent(storage,scope))throw new Error('Could not clear the confirmed request.');
}

export async function executeIntent(
  storage:Storage,scope:string,pending:Pending,send:()=>Promise<Bill>,onSaved:()=>void
):Promise<Bill> {
  const recovered=loadIntent(storage,scope);
  saveIntent(storage,scope,pending);
  onSaved();
  let result:Bill;
  try{
    result=await send();
  }catch(error){
    // A rollback of a retry does not prove the earlier unknown attempt failed.
    if(!recovered&&error instanceof MutationError&&error.rolledBack){
      clearIntent(storage,scope,pending);
    }
    throw error;
  }
  clearIntent(storage,scope,pending);
  return result;
}
