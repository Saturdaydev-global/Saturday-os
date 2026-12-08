import {test} from 'node:test';
import assert from 'node:assert/strict';
import {storageKey,loadIntent,executeIntent,confirmedReceipt,rejectedArrival} from '../frontend/src/features/employees/intent.ts';

function storage(){
 const values=new Map();
 return {getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value),removeItem:key=>values.delete(key)};
}
const scope='a'.repeat(64),other='b'.repeat(64);
const entry={employee:7,attendance:null,key:'12345678-1234-1234-1234-123456789abc'};
test('attendance survives an unknown response and retries the original action',async()=>{
 const s=storage();
 await assert.rejects(executeIntent(s,scope,entry,async()=>{throw Error('response lost')},()=>{}));
 assert.deepEqual(loadIntent(s,scope),entry);
 assert.equal(loadIntent(s,other),undefined);
 let sent=false;
 await assert.rejects(executeIntent(s,scope,{...entry,attendance:12},async()=>{sent=true},()=>{}));
 assert.equal(sent,false);
 await executeIntent(s,scope,loadIntent(s,scope),async()=>{sent=true},()=>{});
 assert.equal(sent,true);
 assert.equal(loadIntent(s,scope),undefined);
});
test('attendance validates receipts and fails closed on malformed local state',()=>{
 const receipt={scope,requestKey:entry.key,employeeId:7,id:12,departure:null};
 assert.equal(confirmedReceipt(receipt,scope,entry),true);
 assert.equal(confirmedReceipt(receipt,other,entry),false);
 assert.equal(confirmedReceipt({...receipt,employeeId:9},scope,entry),false);
 assert.equal(confirmedReceipt(receipt,scope,{...entry,attendance:12}),false);
 assert.equal(confirmedReceipt({...receipt,departure:'2026-12-08T03:00:00Z'},scope,{...entry,attendance:12}),true);
 const s=storage();s.setItem(storageKey(scope),'{}');
 assert.throws(()=>loadIntent(s,scope));
});

test('only a scoped definite arrival rejection resolves a saved arrival',async()=>{
 const s=storage(),receipt={scope,requestKey:entry.key,employeeId:7,rejected:true,error:'Already recorded'};
 assert.equal(rejectedArrival(receipt,scope,entry),'Already recorded');
 assert.equal(rejectedArrival(receipt,other,entry),undefined);
 assert.equal(rejectedArrival({...receipt,requestKey:'other'},scope,entry),undefined);
 assert.equal(rejectedArrival(receipt,scope,{...entry,attendance:12}),undefined);
 await executeIntent(s,scope,entry,async()=>{assert.ok(rejectedArrival(receipt,scope,entry))},()=>{});
 assert.equal(loadIntent(s,scope),undefined);
});
