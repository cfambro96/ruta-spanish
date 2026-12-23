/* Offline support: page is network-first (updates arrive), audio is cache-first (works in dead zones). */
importScripts('phrases.js');
const CACHE = 'ruta-3';   // bump when audio, pictures or phrases change
const CUES = ['go', 'good1', 'good2', 'good3', 'again', 'next', 'done', 'silent', 'placement', 'test', 'pass', 'fail', 'placed', 'retry'];
const FILES = ['./', 'phrases.js', ...self.RUTA_LEVELS.map((_, i) => 'img/l' + (i + 1) + '.jpg'), ...CUES.map(c => 'audio/cue-' + c + '.mp3'), ...self.RUTA_FILES(1)];
// Levels 2+ are cached as the page asks for them, so installing does not download everything at once.

self.addEventListener('install', e => {
  self.skipWaiting();
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(FILES)));
});
self.addEventListener('activate', e => e.waitUntil((async () => {
  for (const k of await caches.keys()) if (k.startsWith('ruta-') && k !== CACHE) await caches.delete(k);
  await self.clients.claim();
})()));
self.addEventListener('fetch', e => {
  const r = e.request;
  if (r.method !== 'GET' || new URL(r.url).origin !== location.origin) return;
  if (r.mode === 'navigate') {
    e.respondWith(fetch(r).then(res => {
      if (res.ok) { const copy = res.clone(); e.waitUntil(caches.open(CACHE).then(c => c.put('./', copy))); }
      return res;
    }).catch(() => caches.match('./')));
  } else if (r.url.includes('/audio/')) {
    e.respondWith(audio(r));
  } else {
    e.respondWith(caches.match(r).then(hit => hit || fetch(r)));
  }
});
async function audio(r) {
  const c = await caches.open(CACHE);
  let hit = await c.match(r.url);
  if (!hit) {
    hit = await fetch(r.url);
    if (!hit.ok) return hit;
    await c.put(r.url, hit.clone());
  }
  return r.headers.has('range') ? partial(r, hit) : hit;
}
/* Media players ask for byte ranges, and Safari refuses a plain 200 in reply. */
async function partial(r, hit) {
  const buf = await hit.arrayBuffer(), m = /bytes=(\d*)-(\d*)/.exec(r.headers.get('range')) || [];
  const start = m[1] ? +m[1] : m[2] ? Math.max(0, buf.byteLength - m[2]) : 0;
  const end = m[1] && m[2] ? Math.min(+m[2], buf.byteLength - 1) : buf.byteLength - 1;
  return new Response(buf.slice(start, end + 1), { status: 206, headers: {
    'Content-Type': 'audio/mpeg', 'Accept-Ranges': 'bytes', 'Content-Length': end - start + 1,
    'Content-Range': 'bytes ' + start + '-' + end + '/' + buf.byteLength } });
}
