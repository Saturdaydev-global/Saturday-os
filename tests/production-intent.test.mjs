import {test} from 'node:test';
import assert from 'node:assert/strict';
import {executePending,loadPending,pendingKey,savePending,sendEntry,RequestError} from '../frontend/src/features/production/intent.ts';

const scope='a'.repeat(64), other='b'.repeat(64);
const entry={requestKey:'00000000-0000-4000-8000-000000000001',companyId:1,userId:2,date:'2026-12-07',
  productId:3,warehouseId:4,employeeId:5,produced:10,rejected:1,damaged:0,materials:{6:10}};
const receipt={id:7,name:'Synthetic MO',recorded:true,requestKey:entry.requestKey,scope};
function storage(){
  const data=new Map();
  return {getItem:key=>data.get(key)??null,setItem:(key,value)=>data.set(key,value),removeItem:key=>data.delete(key)};
}
test('production saves the exact request before POST and recovers across a new tab and session',async t=>{
  const db=storage();let calls=0;
  t.mock.method(globalThis,'fetch',async (_url,options)=>{
    assert.deepEqual(loadPending(db,scope),entry);
    assert.deepEqual(JSON.parse(options.body.get('payload')),entry);
    assert.equal(options.body.get('scope'),scope);
    if(++calls===1)throw new TypeError('response lost');
    assert.equal(options.body.get('csrf_token'),'new');
    return Response.json(receipt);
  });
  await assert.rejects(executePending(db,scope,entry,()=>sendEntry(entry,'old',scope),()=>{}),/response lost/);
  const recovered=loadPending(db,scope);
  assert.deepEqual(recovered,entry);
  assert.equal(loadPending(db,other),undefined);
  assert.throws(()=>savePending(db,scope,{...entry,produced:11}),/unresolved/);
  assert.deepEqual(await executePending(db,scope,recovered,()=>sendEntry(recovered,'new',scope),()=>{}),{id:7,name:'Synthetic MO'});
  assert.equal(loadPending(db,scope),undefined);
});
test('only a matching initial rollback clears the request; recovered rejection does not',async t=>{
  const db=storage();
  t.mock.method(globalThis,'fetch',async()=>Response.json({recorded:false,requestKey:entry.requestKey,scope,error:'Shortage'},{status:400}));
  const reject=()=>sendEntry(entry,'token',scope);
  await assert.rejects(executePending(db,scope,entry,reject,()=>{}),/Shortage/);
  assert.equal(loadPending(db,scope),undefined);
  await assert.rejects(executePending(db,scope,entry,async()=>{throw Error('unknown')},()=>{}),/unknown/);
  await assert.rejects(executePending(db,scope,entry,reject,()=>{}),/Shortage/);
  assert.deepEqual(loadPending(db,scope),entry);
});
test('production refuses a receipt for a different request or identity',async t=>{
  for(const data of [{...receipt,scope:other},{...receipt,requestKey:'other'},{...receipt,recorded:false}]){
    const mock=t.mock.method(globalThis,'fetch',async()=>Response.json(data));
    await assert.rejects(sendEntry(entry,'token',scope),e=>e instanceof RequestError&&!e.recordedFalse);
    mock.mock.restore();
  }
});
test('unavailable or corrupt storage blocks new production writes',async()=>{
  const db=storage();db.setItem(pendingKey(scope),'{');
  assert.throws(()=>loadPending(db,scope));
  let sent=false;
  await assert.rejects(executePending({...storage(),setItem(){throw Error('quota')}},scope,entry,async()=>{sent=true;return receipt},()=>{}),/quota/);
  assert.equal(sent,false);
});
