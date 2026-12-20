// Réseau d'abord ; la dernière version vue sert seulement hors connexion.
const C = "parionssafe-1";
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(x => x !== C).map(x => caches.delete(x)))).then(() => clients.claim())));
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin) return;
  e.respondWith(fetch(e.request).then(r => {
    if (r.ok) { const k = r.clone(); e.waitUntil(caches.open(C).then(c => c.put(u.pathname, k))); }
    return r;
  }).catch(() => caches.open(C).then(c => c.match(u.pathname)).then(r => r || Response.error())));
});
