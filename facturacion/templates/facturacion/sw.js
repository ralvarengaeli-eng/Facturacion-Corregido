// Service Worker mínimo para habilitar instalación PWA en Chrome (Comedor A.R.M.)
// Siempre usa la red (network-first) para no cachear datos viejos de ventas/caja.
self.addEventListener('install', (event) => {
    self.skipWaiting();
});

self.addEventListener('activate', (event) => {
    event.waitUntil(self.clients.claim());
});

self.addEventListener('fetch', (event) => {
    if (event.request.method !== 'GET') return;
    event.respondWith(fetch(event.request));
});
