const CACHE_NAME = "stonic-core-v3";

self.addEventListener("install", (event) => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("fetch", (event) => {
  // Network-first for live API & HUD updates
  event.respondWith(fetch(event.request).catch(() => caches.match(event.request)));
});
