/* Служебный скрипт приложения АСВТ (service worker). Делает две вещи:
   1) оболочка приложения (заставка, вход, стили, значки) открывается и без сети — тогда вход честно скажет «нет связи»;
   2) повторные запуски быстрее: картинки и шрифты берутся из памяти устройства.
   Чего он НЕ делает: не трогает /api (личные данные и деньги всегда свежие, только с сервера) и не держит старые страницы и скрипты —
   страницы, стили и код берутся из сети (так правки видны сразу), а память нужна лишь когда сети нет. */
const VERSION = "asvt-app-2";
const SHELL = ["app.html", "css/site.css?v=8", "css/login.css?v=3", "css/appshell.css?v=2", "js/app.js?v=2", "js/app-mode.js", "js/cab/apploader.js", "js/glass-logo.js?v=9",
  "geologica.css", "img/asvt-logo.svg", "icons/app-192.png", "manifest.webmanifest"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => Promise.allSettled(SHELL.map((u) => c.add(u)))).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});

self.addEventListener("fetch", (e) => {
  const req = e.request, url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/")) return;   // чужое и API — мимо
  const still = /\.(woff2?|ttf|png|webp|jpg|svg|ico)$/i.test(url.pathname);
  if (still) {
    // картинки и шрифты: сначала память, в фоне обновляем
    e.respondWith(caches.open(VERSION).then(async (c) => {
      const hit = await c.match(req);
      const net = fetch(req).then((r) => { if (r.ok) c.put(req, r.clone()); return r; }).catch(() => hit);
      return hit || net;
    }));
    return;
  }
  // страницы, стили, скрипты: сначала сеть (свежее), при отсутствии сети — из памяти
  e.respondWith(fetch(req).then((r) => {
    if (r.ok && !req.headers.has("range")) { const copy = r.clone(); caches.open(VERSION).then((c) => c.put(req, copy)); }
    return r;
  }).catch(() => caches.match(req, { ignoreSearch: false }).then((hit) => hit || (req.mode === "navigate" ? caches.match("app.html") : Response.error()))));
});
