import type {Named} from '../../api';

export interface Options {
  csrf: string;
  canEditPrice: boolean;
  canCreateCustomer: boolean;
  customers: Named[];
  moreCustomers: boolean;
  methods: Named[];
}
export interface Variant extends Named {available:number; unit:string; price:number}
export interface Variants {rows:Variant[]; more:boolean}
export interface Bill {
  id:number; number:string; customer:string; date:string; fulfillment:string;
  invoiceId:number; invoice:string; total:number; outstanding:number; paymentState:string; currency:string;
}
export interface History {rows:Bill[]; more:boolean}
export type Action = 'generate'|'dispatch'|'cancel'|'payment';
export interface Pending {action:Action; payload:Record<string,unknown>}

export class MutationError extends Error {
  constructor(message:string, readonly retry:boolean) {super(message)}
}
export async function mutate(pending:Pending, csrf:string):Promise<Bill> {
  const response=await fetch('/sat/api/sales/'+pending.action,{
    method:'POST',credentials:'same-origin',cache:'no-store',
    body:new URLSearchParams({csrf_token:csrf,payload:JSON.stringify(pending.payload)}),
    headers:{Accept:'application/json'},
  });
  if(response.status===403) throw new MutationError('Permission denied or session expired.',false);
  if(!response.headers.get('content-type')?.includes('application/json')){
    throw new MutationError('No confirmed result. Sign in if needed, then retry the same request.',true);
  }
  const data:unknown=await response.json();
  if(typeof data!=='object'||data===null) throw new MutationError('Invalid response. Retry the same request.',true);
  if(!response.ok){
    const message='error' in data && typeof data.error==='string'?data.error:'Request failed.';
    throw new MutationError(message, response.status>=500 || ('retry' in data && data.retry===true));
  }
  if(!('id' in data)||typeof data.id!=='number'||!('invoice' in data)||typeof data.invoice!=='string'
     ||!('total' in data)||typeof data.total!=='number'||!('outstanding' in data)||typeof data.outstanding!=='number'
     ||!('fulfillment' in data)||typeof data.fulfillment!=='string'||!('paymentState' in data)||typeof data.paymentState!=='string'
     ||!('currency' in data)||data.currency!=='LKR'||!('number' in data)||typeof data.number!=='string'
     ||!('customer' in data)||typeof data.customer!=='string'||!('date' in data)||typeof data.date!=='string'
     ||!('invoiceId' in data)||typeof data.invoiceId!=='number'){
    throw new MutationError('Invalid bill response. Retry the same request.',true);
  }
  return data as Bill;
}
