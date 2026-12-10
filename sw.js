// סל חכם – עבודה גם בלי אינטרנט + עדכון אוטומטי
// הקובץ הזה כמעט לא משתנה: הגרסה החדשה תמיד נטענת מהרשת, והזיכרון משמש רק כשאין אינטרנט
const CACHE = 'sal-chacham-cache';
const FILES = ['./', './index.html', './manifest.json', './icon-192.png', './icon-512.png', './apple-touch-icon.png'];
self.addEventListener('install', e => { e.waitUntil(caches.open(CACHE).then(c => c.addAll(FILES)).catch(() => {})); self.skipWaiting(); });
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))));
  self.clients.claim();
});
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin) return;
  const fresh = e.request.mode === 'navigate' || /\.(html|json|js)$/.test(u.pathname) || u.pathname.endsWith('/');
  // קודם רשת – בלי זיכרון הדפדפן לקבצי האפליקציה, כדי שכל עדכון יגיע מיד
  e.respondWith(fetch(e.request, fresh ? {cache: 'no-store'} : {}).then(r => {
    if (r && r.ok){ const cp = r.clone(); caches.open(CACHE).then(c => c.put(e.request, cp)); }
    return r;
  }).catch(() => caches.match(e.request, {ignoreSearch: true}).then(r => r || caches.match('./index.html'))));
});
