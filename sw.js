/* ============================================================================
 * NexusERP SAT - Service Worker (PWA) v2
 * REGLA ESTRICTA: Solo cachea activos estáticos del shell (Network-First).
 * NUNCA intercepta ni cachea APIs (/api/*), Supabase Auth ni datos de negocio.
 * ============================================================================ */

const STATIC_CACHE = "nexuserp-static-v2";
const STATIC_ASSETS = [
  "./",
  "./index.html",
  "./manifest.json",
  "./css/styles.css",
  "./js/config.js",
  "./js/auth.js",
  "./js/api.js",
  "./js/qr-scanner.js",
  "./js/sat-lookup.js",
  "./js/app.js",
  "./icons/icon-192.svg",
  "./icons/icon-512.svg"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(STATIC_CACHE).then((cache) => cache.addAll(STATIC_ASSETS))
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((key) => key !== STATIC_CACHE)
          .map((key) => caches.delete(key))
      )
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);

  // Dejar pasar directo al navegador cualquier petición de API, Supabase o no-GET
  const isApiOrAuth =
    request.method !== "GET" ||
    url.origin !== self.location.origin ||
    url.pathname.startsWith("/api") ||
    url.hostname.includes("supabase.co") ||
    url.hostname.includes("onrender.com") ||
    request.headers.has("Authorization");

  if (isApiOrAuth) {
    return;
  }

  // Activos estáticos propios: Network-First para reflejar cambios al instante
  event.respondWith(
    fetch(request)
      .then((networkRes) => {
        if (networkRes && networkRes.ok) {
          const copy = networkRes.clone();
          caches.open(STATIC_CACHE).then((cache) => cache.put(request, copy));
        }
        return networkRes;
      })
      .catch(() => caches.match(request))
  );
});
