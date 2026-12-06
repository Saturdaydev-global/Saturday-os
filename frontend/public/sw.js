// Network-first navigation. Never cache authenticated API data, login pages or writes.
// Hashed frontend files are immutable and handled by ordinary HTTP caching.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));
self.addEventListener('fetch', event => {
  const url = new URL(event.request.url);
  if (event.request.mode !== 'navigate' || url.origin !== self.location.origin || url.pathname !== '/sat/') return;
  event.respondWith(fetch(event.request).catch(() => new Response('<!doctype html><html lang="en"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Offline</title><style>body{font:18px system-ui;padding:32px;max-width:440px;margin:auto}button{font:inherit;padding:12px}</style><h1>No connection</h1><p>Connect to the business server to check current stock.</p><button onclick="location.reload()">Try again</button></html>', {headers:{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store'}})));
});
