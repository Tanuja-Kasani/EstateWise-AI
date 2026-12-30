const VERSION = "estatewise-static-2026.12.28-discovery.2";
const OFFLINE = "/static/pwa/offline.html";
const ASSETS = new Set([
    "/static/js/buyer.js", "/static/js/buyer-tools.mjs", "/static/css/buyer.css",
    "/static/css/navigation.css", "/static/css/blue.css", "/static/css/market-design.css",
    "/static/css/tutorial.css", "/static/js/tutorial.js", "/static/js/nearby.js", "/static/css/discover.css", "/static/js/architecture-3d.js",
    "/static/css/villa-tour.css", "/static/css/account.css", "/static/js/account.js",
    OFFLINE, "/static/css/style.css", "/static/js/script.js", "/static/js/ui.js",
    "/static/js/locations.js", "/static/js/wizard.js", "/static/js/properties.js", "/static/js/market.js", "/static/js/marketplace.js",
    "/static/js/decision.js", "/static/js/decision-report.js", "/static/css/decision.css",
    "/static/vendor/chart.umd.js", "/static/images/estate-hero.webp",
    ...[768,1440,2048,2880,3600].map(w => `/static/images/estate/hero-${w}.webp`),
    ...["house","apartment","villa","plot","farm","commercial"].flatMap(name => [
        ...[480,800,1280,1920].map(w => `/static/images/estate/card-${name}-${w}.webp`),
        ...[640,1280,1920,2560].map(w => `/static/images/estate/${name}-${w}.webp`)
    ]),
    ...[180, 192, 512].map(size => `/static/pwa/icon-${size}.png`)
]);

self.addEventListener("install", event => {
    event.waitUntil(caches.open(VERSION).then(cache =>
        cache.addAll([OFFLINE, "/static/css/style.css", "/static/css/blue.css"])
    ).then(() => self.skipWaiting()));
});
self.addEventListener("activate", event => {
    event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key =>
        key.startsWith("estatewise-static-") && key !== VERSION).map(key => caches.delete(key))))
        .then(() => self.clients.claim()));
});
self.addEventListener("fetch", event => {
    const { request } = event;
    const url = new URL(request.url);
    if (request.method !== "GET" || url.origin !== self.location.origin) return;
    // HTML with session data and every API response stay out of Cache Storage.
    if (request.mode === "navigate") {
        event.respondWith(fetch(request).catch(() => caches.match(OFFLINE)));
        return;
    }
    if (url.search || !ASSETS.has(url.pathname)) return;
    event.respondWith((async () => {
        const cache = await caches.open(VERSION);
        try {
            const response = await fetch(request, {cache:"no-cache"});
            if (response.ok) await cache.put(request, response.clone());
            return response;
        } catch {
            return (await cache.match(request)) ?? Response.error();
        }
    })());
});
