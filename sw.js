// Service worker: lets the site install as an app and open offline.
// Online: every request goes to the network first, so the data is fresh, and the response is saved.
// Offline: the last saved copy is served.

const CACHE = "crypto-tracker-v1";
const SHELL = [
  "./",
  "index.html",
  "browse.html",
  "trends.html",
  "manifest.webmanifest",
  "assets/css/style.css",
  "assets/js/common.js",
  "assets/vendor/chart.umd.min.js",
  "assets/icons/icon-192.png",
  "assets/icons/icon-512.png",
  "data/status.json",
  "data/history.csv",
];

self.addEventListener("install", event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", event => {
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", event => {
  const req = event.request;
  if (req.method !== "GET" || new URL(req.url).origin !== self.location.origin) return;
  // Ignore query strings so the offline copy is always found.
  const key = new URL(req.url);
  key.search = "";
  event.respondWith(
    fetch(req)
      .then(res => {
        if (res.ok) {
          const copy = res.clone();
          caches.open(CACHE).then(cache => cache.put(key.href, copy));
        }
        return res;
      })
      .catch(() => caches.match(key.href).then(hit => hit || caches.match("index.html")))
  );
});
