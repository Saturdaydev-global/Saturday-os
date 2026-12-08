export interface Named { id: number; name: string }
export interface Catalog { company:string; warehouses:Named[]; templates:Named[] }
export interface Attribute extends Named { values:Named[] }
export interface StockRow { id:number; sku:string; name:string; attributes:(Named & {value:string})[]; onHand:number; available:number; reserved:number; unit:string }
export interface StockResult {rows:StockRow[]; count:number; page:number; pageSize:number}
export async function get<T>(url:string, signal?:AbortSignal):Promise<T>{
  const response=await fetch(url,{credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'},signal});
  if(response.status===401 || response.redirected && new URL(response.url).pathname.startsWith('/web/login')) throw new Error('Session expired. Sign in again.');
  if(response.status===403) throw new Error('You do not have permission to view this information.');
  if(!response.ok || !response.headers.get('content-type')?.includes('application/json')) throw new Error('Could not load data. Check your connection or sign in again.');
  return response.json() as Promise<T>;
}
