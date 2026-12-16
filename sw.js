/* sw.js - Cache tệp tĩnh để app mở được khi mạng chập chờn (PWA).
 * Không bao giờ cache /api/* và /ws (dữ liệu thiết bị phải luôn mới).
 * Đổi VERSION mỗi lần phát hành để điện thoại tải bản mới. */
const VERSION = "airguard-v2";
const ASSETS = [
  "./", "index.html", "css/style.css", "manifest.webmanifest",
  "js/main.js", "js/app.js", "js/config.js",
  "js/backend/device.js", "js/backend/sim.js",
  "js/sim/device.js", "js/sim/environment.js", "js/sim/alert.js", "js/sim/ai.js",
  "vendor/chart.umd.min.js", "icons/icon-192.png", "icons/icon-512.png", "icons/qr.svg",
];
self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll(ASSETS)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});
/* Mạng trước, cache dự phòng: luôn lấy bản mới khi có mạng. */
self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin || u.pathname.includes("/api/") || u.pathname.endsWith("/ws")) return;
  e.respondWith(
    fetch(e.request).then((r) => {
      const copy = r.clone();
      caches.open(VERSION).then((c) => c.put(e.request, copy));
      return r;
    }).catch(() => caches.match(e.request, { ignoreSearch: true }))
  );
});
