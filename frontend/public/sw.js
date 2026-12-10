// No authenticated response or business write is cached, including navigation.
const pages = new Set(['/sat/', '/sat/employees', '/sat/employees/directory',
  '/sat/employees/attendance-history', '/sat/employees/wages']);
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));
self.addEventListener('fetch', event => {
  const url = new URL(event.request.url);
  if (event.request.method !== 'GET' || event.request.mode !== 'navigate' || url.origin !== self.location.origin || !(pages.has(url.pathname) || /^\/sat\/extensions\/[a-z][a-z0-9-]{0,62}$/.test(url.pathname))) return;
  const unavailable = () => new Response('<!doctype html><html lang="en"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Offline</title><style>body{font:18px system-ui;padding:32px;max-width:440px;margin:auto}button{font:inherit;padding:12px}</style><h1>No connection</h1><p>Connect to the business server to use Operations.</p><button onclick="location.reload()">Try again</button></html>', {status:503,headers:{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store'}});
  event.respondWith(fetch(event.request, {cache:'no-store'}).then(response =>
    [502, 503, 504].includes(response.status) ? unavailable() : response
  ).catch(unavailable));
});
