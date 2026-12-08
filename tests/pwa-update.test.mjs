import test from 'node:test';
import assert from 'node:assert/strict';
import {observeWorkerUpdates} from '../frontend/src/pwa.ts';
class Workers extends EventTarget {
  controller=null;
  claim(worker){this.controller=worker;this.dispatchEvent(new Event('controllerchange'));}
}
test('first installation never asks to reload; an actual replacement does',()=>{
  const workers=new Workers();let updates=0;
  const dispose=observeWorkerUpdates(workers,()=>updates++);
  const first={};workers.claim(first);workers.claim(first);
  assert.equal(updates,0);
  workers.claim({});
  assert.equal(updates,1);
  dispose();workers.claim({});assert.equal(updates,1);
});
test('existing controlled page detects its next worker without auto reload',()=>{
  const workers=new Workers();workers.claim({});let updates=0;
  const dispose=observeWorkerUpdates(workers,()=>updates++);
  workers.claim({});assert.equal(updates,1);dispose();
});
