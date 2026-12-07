import {test} from 'node:test';
import assert from 'node:assert/strict';
import {STOCK_FRESH_MS, stockCheckKey, currentStockCheck, remainingStockFreshness, readWithDeadline} from '../frontend/src/stock-check.ts';

const key = stockCheckKey('/stock?red', 1, 0, '75');
const ready = {key, status: 'ready', checkedAt: 1000, result: {rows: [], count: 0, page: 1, pageSize: 50}};

test('previous results cannot survive filter, resume, refresh or quantity changes', () => {
  assert.equal(currentStockCheck(ready, key, true), ready);
  for (const next of [stockCheckKey('/stock?black', 1, 0, '75'), stockCheckKey('/stock?red', 2, 0, '75'), stockCheckKey('/stock?red', 1, 1, '75'), stockCheckKey('/stock?red', 1, 0, '76')]) {
    assert.equal(currentStockCheck(ready, next, true), undefined);
  }
  assert.equal(currentStockCheck(ready, key, false), undefined);
});

test('freshness is bounded from the start of a check', () => {
  assert.equal(remainingStockFreshness(1000, 1000), STOCK_FRESH_MS);
  assert.equal(remainingStockFreshness(1000, 1000 + STOCK_FRESH_MS - 1), 1);
  assert.equal(remainingStockFreshness(1000, 1000 + STOCK_FRESH_MS), 0);
  assert.equal(remainingStockFreshness(1000, 1000 + STOCK_FRESH_MS + 1000), 0);
});

function pendingRead(signal) {
  return new Promise((resolve, reject) => {
    signal.addEventListener('abort', () => reject(signal.reason), {once: true});
  });
}

test('a stalled server read is aborted and reports a retryable timeout', async () => {
  const controller = new AbortController();
  let requestSignal;
  await assert.rejects(readWithDeadline(signal => {
    requestSignal = signal;
    return pendingRead(signal);
  }, controller.signal, 15), /Business server did not respond/);
  assert.equal(requestSignal.aborted, true);
  assert.equal(controller.signal.aborted, false);
});

test('caller cancellation aborts the read without reporting a server timeout', async () => {
  const controller = new AbortController();
  const promise = readWithDeadline(pendingRead, controller.signal);
  controller.abort();
  await assert.rejects(promise, {name: 'AbortError'});
  await assert.rejects(readWithDeadline(() => assert.fail('cancelled read started'), controller.signal), {name: 'AbortError'});
});

test('server failure while online reports an error, not cached data', async () => {
  const signal = new AbortController().signal;
  await assert.rejects(readWithDeadline(async () => {throw new TypeError('Failed to fetch');}, signal), /Could not reach the business server/);
  await assert.rejects(readWithDeadline(async () => {throw new Error('Session expired. Sign in again.');}, signal), /Session expired/);
  assert.equal(await readWithDeadline(async () => 75, signal), 75);
});
