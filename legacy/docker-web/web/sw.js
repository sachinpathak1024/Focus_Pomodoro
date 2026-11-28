// Offline support: serve from network, fall back to cache.
const CACHE = 'pomodoro-v3';
const FILES = ['./', 'index.html', 'view.html', 'panel.css', 'timer.css', 'store.js', 'shared.js', 'timer.js', 'panel.js', 'tick-worker.js', 'icon.png', 'manifest.json'];
self.addEventListener('install', (e) => { e.waitUntil(caches.open(CACHE).then(c => c.addAll(FILES))); self.skipWaiting(); });
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', (e) => {
  if (e.request.method !== 'GET' || new URL(e.request.url).pathname.includes('/api/')) return;
  e.respondWith(fetch(e.request).then(r => {
    const copy = r.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)); return r;
  }).catch(() => caches.match(e.request)));
});
