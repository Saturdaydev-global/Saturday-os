export type AttendanceIntent = {employee:number; attendance:number|null; key:string};

export function storageKey(scope:string):string {
  if(!/^[a-f0-9]{64}$/.test(scope))throw Error('Invalid attendance account scope.');
  return 'sat.attendance.pending.v1:'+scope;
}

export function loadIntent(storage:Storage,scope:string):AttendanceIntent|undefined {
  const raw=storage.getItem(storageKey(scope));
  if(raw===null)return;
  const entry:unknown=JSON.parse(raw);
  const positive=(n:unknown):n is number=>typeof n==='number'&&Number.isSafeInteger(n)&&n>0;
  if(typeof entry!=='object'||entry===null||!('employee' in entry)||!positive(entry.employee)
    ||!('attendance' in entry)||(entry.attendance!==null&&!positive(entry.attendance))
    ||!('key' in entry)||typeof entry.key!=='string'||!/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/.test(entry.key))
    throw Error('Invalid saved attendance request. Contact Management.');
  return {employee:entry.employee,attendance:entry.attendance,key:entry.key};
}

export function sameIntent(a:AttendanceIntent|undefined,b:AttendanceIntent):boolean {
  return !!a&&a.employee===b.employee&&a.attendance===b.attendance&&a.key===b.key;
}

export async function executeIntent(storage:Storage,scope:string,entry:AttendanceIntent,send:()=>Promise<void>,onSaved:()=>void):Promise<void> {
  const existing=loadIntent(storage,scope);
  if(existing&&!sameIntent(existing,entry))throw Error('Resolve the saved attendance request first.');
  storage.setItem(storageKey(scope),JSON.stringify(entry));
  if(!sameIntent(loadIntent(storage,scope),entry))throw Error('Could not safely save attendance request.');
  onSaved();
  await send();
  if(!sameIntent(loadIntent(storage,scope),entry))throw Error('Saved attendance request changed. Refresh.');
  storage.removeItem(storageKey(scope));
  if(loadIntent(storage,scope))throw Error('Could not clear confirmed attendance.');
}

export function confirmedReceipt(value:unknown,scope:string,entry:AttendanceIntent):boolean {
  if(typeof value!=='object'||value===null)return false;
  const receipt=value as Record<string,unknown>;
  return receipt.scope===scope&&receipt.requestKey===entry.key&&receipt.employeeId===entry.employee
    &&typeof receipt.id==='number'&&Number.isSafeInteger(receipt.id)&&receipt.id>0
    &&(entry.attendance===null||(receipt.id===entry.attendance&&typeof receipt.departure==='string'&&!!receipt.departure));
}

export function rejectedArrival(value:unknown,scope:string,entry:AttendanceIntent):string|undefined {
  if(entry.attendance!==null||typeof value!=='object'||value===null)return;
  const receipt=value as Record<string,unknown>;
  if(receipt.scope===scope&&receipt.requestKey===entry.key&&receipt.employeeId===entry.employee
    &&receipt.rejected===true&&typeof receipt.error==='string'&&receipt.error.length>0)return receipt.error;
}
