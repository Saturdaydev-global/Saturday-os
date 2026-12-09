import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import {test} from 'node:test';
import assert from 'node:assert/strict';

const source = readFileSync(new URL('../frontend/public/sw.js', import.meta.url), 'utf8');
const origin = 'https://operations.example.test';
function worker(network) {
  const handlers = new Map();
  const calls = [];
  runInNewContext(source, {
    self: {location: {origin}, addEventListener: (name, callback) => handlers.set(name, callback)},
    URL, Response,
    fetch: (request, options) => { calls.push({request, options}); return network(); },
  });
  return {calls, navigate(path, method = 'GET', mode = 'navigate') {
    let response;
    handlers.get('fetch')({request: {url: new URL(path, origin).href, method, mode}, respondWith: value => {response = value;}});
    return response;
  }};
}

test('offline fallback covers each Operations page without exposing records', async () => {
  const w = worker(() => Promise.reject(new TypeError('network down')));
  for (const path of ['/sat/', '/sat/?view=sales', '/sat/?production=1', '/sat/?area=purchasing', '/sat/employees', '/sat/employees/directory', '/sat/employees/attendance-history', '/sat/employees/wages']) {
    const pending = w.navigate(path);
    assert.ok(pending, `no offline navigation handler for ${path}`);
    const response = await pending;
    assert.match(await response.text(), /No connection/);
    assert.equal(response.headers.get('cache-control'), 'no-store');
  }
  assert.ok(w.calls.every(call => call.options.cache === 'no-store'));
});

test('network responses, including permission denials, remain authoritative', async () => {
  const denied = new Response('Forbidden', {status: 403});
  const w = worker(() => Promise.resolve(denied));
  assert.equal(await w.navigate('/sat/employees/wages'), denied);
  assert.equal(w.calls.length, 1);
});

test('API requests, writes, assets and unrelated origins bypass the worker', () => {
  const w = worker(() => Promise.reject(new Error('unexpected interception')));
  for (const [path, method, mode] of [
    ['/sat/api/stock', 'GET', 'navigate'], ['/sat/', 'POST', 'navigate'],
    ['/sat/api/employees', 'GET', 'cors'], ['/sat/sw.js', 'GET', 'navigate'],
    ['/saturday_ops/static/app/icon-192.png', 'GET', 'no-cors'],
    ['https://foreign.example.test/sat/', 'GET', 'navigate'],
    ['/web/login', 'GET', 'navigate'], ['/sat/unknown', 'GET', 'navigate'],
  ]) assert.equal(w.navigate(path, method, mode), undefined, path);
  assert.equal(w.calls.length, 0);
});


test('gateway outage gives explicit no-connection recovery without caching', async () => {
  for (const code of [502, 503, 504]) {
    const w = worker(() => Promise.resolve(new Response('Proxy unavailable', {status: code})));
    for (const path of ['/sat/', '/sat/?view=dashboard', '/sat/employees/wages']) {
      const response = await w.navigate(path);
      assert.equal(response.status, 503);
      assert.match(await response.text(), /No connection/);
      assert.equal(response.headers.get('cache-control'), 'no-store');
    }
  }
});

test('permission and other application errors remain authoritative', async () => {
  for (const code of [401, 403, 404, 500]) {
    const original = new Response('Application response', {status: code});
    assert.equal(await worker(() => Promise.resolve(original)).navigate('/sat/'), original);
  }
});
