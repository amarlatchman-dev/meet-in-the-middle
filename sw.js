/* Halfwise service worker: lets the site install to the home screen and open offline.
   Pages always come from the network first (so updates show straight away); the last
   copy of the app is kept only as a fallback for when there's no connection. */
const CACHE = "hw-shell-v1";
self.addEventListener("install", (e) => {
  self.skipWaiting();
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(["./", "icon-192.png"])).catch(() => {}));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const r = e.request;
  if (r.method !== "GET" || r.mode !== "navigate") return; // maps, routing and the API go straight to the network
  e.respondWith(fetch(r).then((res) => {
    const u = new URL(r.url);
    if (res.ok && u.origin === location.origin && (u.pathname === "/" || u.pathname.endsWith("/index.html"))) {
      const copy = res.clone();
      caches.open(CACHE).then((c) => c.put("./", copy)).catch(() => {});
    }
    return res;
  }).catch(() => caches.match("./").then((m) => m || Response.error())));
});
