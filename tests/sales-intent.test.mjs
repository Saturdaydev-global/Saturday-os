import {test} from 'node:test';
import assert from 'node:assert/strict';
import {loadIntent,saveIntent,clearIntent,intentStorageKey} from '../frontend/src/features/sales/intent.ts';
import {mutate,MutationError} from '../frontend/src/features/sales/api.ts';

function storage(){
  const values=new Map();
  return {getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value),removeItem:key=>values.delete(key)};
}
const scope='a'.repeat(64), other='b'.repeat(64);
const key='00000000-0000-4000-8000-000000000001';
const bill={id:1,invoiceId:2,invoice:'INV/1',number:'S1',customer:'Synthetic',date:'2026-12-07',total:200,outstanding:150,fulfillment:'reserved',paymentState:'partial',currency:'LKR'};
const intent=action=>({action,payload:action==='generate'?{key,warehouseId:1,customerId:2,items:[{productId:3,quantity:1,price:null}]}:{key,orderId:1,amount:'50',methodId:3}});
for(const action of ['generate','payment']){
  test(action+' lost response preserves exact request across reload and re-authentication',async t=>{
    const db=storage(), first=intent(action);
    let calls=0, submitted;
    t.mock.method(globalThis,'fetch',async (_url,options)=>{
      const data=JSON.parse(options.body.get('payload'));
      assert.deepEqual(data,{...first.payload,scope});
      if(++calls===1){submitted=data;throw new TypeError('lost response after commit')}
      assert.deepEqual(data,submitted);
      assert.equal(options.body.get('csrf_token'),'new-session');
      return Response.json({...bill,scope,requestKey:key,outcome:'committed'});
    });
    saveIntent(db,scope,first);
    await assert.rejects(mutate(first,'old-session',scope),/lost response/);
    const recovered=loadIntent(db,scope);
    assert.deepEqual(recovered,first);
    assert.equal(loadIntent(db,other),undefined);
    await assert.rejects(async()=>saveIntent(db,scope,{...first,payload:{...first.payload,key:'00000000-0000-4000-8000-000000000002'}}),/unresolved/);
    assert.equal((await mutate(recovered,'new-session',scope)).id,bill.id);
    clearIntent(db,scope,recovered);
    assert.equal(loadIntent(db,scope),undefined);
    assert.equal(calls,2);
  });
}
test('only a matching explicit rollback receipt can be considered definite for the initial attempt',async t=>{
  const first=intent('payment');
  for(const [status,data,expected] of [
    [400,{outcome:'rolled_back',requestKey:key,scope,error:'Invalid amount'},true],
    [409,{outcome:'unknown',requestKey:key,scope},false],
    [400,{outcome:'rolled_back',requestKey:'other',scope},false],
    [400,{outcome:'rolled_back',requestKey:key,scope:other},false],
    [403,{outcome:'rolled_back',requestKey:key,scope},false],
    [500,{outcome:'rolled_back',requestKey:key,scope},false],
  ]){
    const mock=t.mock.method(globalThis,'fetch',async()=>Response.json(data,{status}));
    await assert.rejects(mutate(first,'token',scope),e=>e instanceof MutationError&&e.rolledBack===expected);
    mock.mock.restore();
  }
});
test('unbound or malformed success is not confirmation',async t=>{
  t.mock.method(globalThis,'fetch',async()=>Response.json({...bill,scope:other,requestKey:key,outcome:'committed'}));
  await assert.rejects(mutate(intent('generate'),'token',scope),e=>e instanceof MutationError&&!e.rolledBack);
});
test('invalid or inaccessible storage fails closed',()=>{
  const db=storage();
  db.setItem(intentStorageKey(scope),'{');
  assert.throws(()=>loadIntent(db,scope));
  assert.throws(()=>saveIntent(db,scope,intent('generate')));
  assert.throws(()=>saveIntent({...storage(),setItem(){throw new Error('quota')}},scope,intent('generate')),/quota/);
});
