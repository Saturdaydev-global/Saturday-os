import {test} from 'node:test';
import assert from 'node:assert/strict';
import {subscribeToConnection} from '../frontend/src/connection.ts';

test('connection changes notify subscribers and cleanup stops notifications', () => {
  const target = new EventTarget();
  let changes = 0;
  const unsubscribe = subscribeToConnection(() => changes++, target);
  target.dispatchEvent(new Event('offline'));
  target.dispatchEvent(new Event('online'));
  assert.equal(changes, 2);
  unsubscribe();
  target.dispatchEvent(new Event('offline'));
  target.dispatchEvent(new Event('online'));
  assert.equal(changes, 2);
});
