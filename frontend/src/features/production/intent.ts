export interface ProductionEntry {
  kind?:undefined;
  requestKey: string; companyId: number; userId: number; date: string;
  productId: number; warehouseId: number; employeeId: number;
  produced: number; rejected: number; damaged: number; materials: Record<string, number>;
}

export interface DamageEntry {
  kind:'damage'; requestKey:string; companyId:number; userId:number; batchId:number; quantity:number; locationId?:number; packageId?:number;
}
export interface MaterialTransferEntry {
  kind:'material-transfer'; requestKey:string; companyId:number; userId:number;
  warehouseId:number; productId:number; employeeId:number; direction:'issue'|'return'; quantity:number;
}
export type Entry = ProductionEntry | DamageEntry | MaterialTransferEntry;

export class RequestError extends Error {
  readonly recordedFalse: boolean;
  constructor(message: string, recordedFalse: boolean) {
    super(message); this.recordedFalse = recordedFalse;
  }
}

export function pendingKey(scope: string): string {
  if (!/^[a-f0-9]{64}$/.test(scope)) throw new Error('Invalid production account scope.');
  return 'sat.production.pending.v2:' + scope;
}

export function parseEntry(raw: string): Entry {
  const value: unknown = JSON.parse(raw);
  if (typeof value !== 'object' || value === null) throw new Error('Invalid pending production entry.');
  const entry = value as Record<string, unknown>;
  const positive = (n: unknown) => typeof n === 'number' && Number.isSafeInteger(n) && n > 0;
  const nonnegative = (n: unknown) => typeof n === 'number' && Number.isSafeInteger(n) && n >= 0;
  if(entry.kind==='material-transfer'){
    if(typeof entry.requestKey!=='string'||!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(entry.requestKey)
       || !['companyId','userId','warehouseId','productId','employeeId'].every(key=>positive(entry[key]))
       || !['issue','return'].includes(String(entry.direction)) || typeof entry.quantity!=='number'
       || !Number.isFinite(entry.quantity) || entry.quantity<=0)throw new Error('Invalid pending material transfer.');
    return value as MaterialTransferEntry;
  }
  if(entry.kind==='damage'){
    if(typeof entry.requestKey!=='string'||!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(entry.requestKey)
       || !['companyId','userId','batchId','quantity'].every(key=>positive(entry[key]))
       || (entry.locationId!==undefined&&!positive(entry.locationId))
       || (entry.packageId!==undefined&&!nonnegative(entry.packageId)))throw new Error('Invalid pending damage entry.');
    return value as DamageEntry;
  }
  if (entry.kind!==undefined || typeof entry.requestKey !== 'string' || !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(entry.requestKey)
      || !['companyId', 'userId', 'productId', 'warehouseId', 'employeeId', 'produced'].every(key => positive(entry[key]))
      || !nonnegative(entry.rejected) || !nonnegative(entry.damaged)
      || typeof entry.date !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(entry.date)
      || typeof entry.materials !== 'object' || entry.materials === null || Array.isArray(entry.materials)
      || !Object.keys(entry.materials).length
      || !Object.entries(entry.materials).every(([id, qty]) => /^[1-9]\d*$/.test(id) && typeof qty === 'number' && Number.isFinite(qty) && qty >= 0)) {
    throw new Error('Invalid pending production entry.');
  }
  return value as Entry;
}

export function loadPending(storage: Storage, scope: string): Entry | undefined {
  const raw = storage.getItem(pendingKey(scope));
  return raw === null ? undefined : parseEntry(raw);
}

export function savePending(storage: Storage, scope: string, entry: Entry): void {
  const existing = loadPending(storage, scope);
  if (existing && JSON.stringify(existing) !== JSON.stringify(entry)) throw new Error('Retry the unresolved production entry first.');
  const raw = JSON.stringify(entry);
  parseEntry(raw);
  storage.setItem(pendingKey(scope), raw);
  if (storage.getItem(pendingKey(scope)) !== raw) throw new Error('Could not safely save production entry.');
}

function clearPending(storage: Storage, scope: string, entry: Entry): void {
  if (JSON.stringify(loadPending(storage, scope)) !== JSON.stringify(entry)) throw new Error('Saved production entry changed. Refresh first.');
  storage.removeItem(pendingKey(scope));
  if (loadPending(storage, scope)) throw new Error('Could not clear the confirmed production entry.');
}

export async function executePending<T>(storage: Storage, scope: string, entry: Entry,
  send: () => Promise<T>, onSaved: () => void): Promise<T> {
  const recovered = loadPending(storage, scope);
  savePending(storage, scope, entry);
  onSaved();
  let result: T;
  try {
    result = await send();
  } catch (error) {
    // A rejection on retry cannot prove the earlier attempt did not commit.
    if (!recovered && error instanceof RequestError && error.recordedFalse) clearPending(storage, scope, entry);
    throw error;
  }
  clearPending(storage, scope, entry);
  return result;
}

export async function sendEntry(entry: Entry, csrf: string, scope: string): Promise<{id: number; name: string}> {
  const response = await fetch('/sat/api/production/'+(entry.kind??'record'), {
    method: 'POST', credentials: 'same-origin', cache: 'no-store',
    body: new URLSearchParams({csrf_token: csrf, payload: JSON.stringify(entry), scope}),
    headers: {Accept: 'application/json'},
  });
  if (response.redirected || !response.headers.get('content-type')?.includes('application/json')) {
    throw new RequestError('No confirmed result. Sign in or reconnect, then retry.', false);
  }
  const result: unknown = await response.json();
  if (typeof result !== 'object' || result === null) throw new RequestError('Invalid production response. Retry the same entry.', false);
  const data = result as Record<string, unknown>;
  const matching = data.requestKey === entry.requestKey && data.scope === scope;
  if (!response.ok) throw new RequestError(typeof data.error === 'string' ? data.error : 'Production request failed.',
    matching && response.status < 500 && response.status !== 403 && data.recorded === false);
  if (!matching || data.recorded !== true || typeof data.id !== 'number' || !Number.isSafeInteger(data.id)
      || data.id <= 0 || typeof data.name !== 'string' || !data.name) {
    throw new RequestError('Invalid production receipt. Retry the same entry.', false);
  }
  return {id: data.id, name: data.name};
}
