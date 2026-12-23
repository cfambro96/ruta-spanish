/* Offline support: page is network-first (updates arrive), audio is cache-first (works in dead zones). */
const CACHE = 'ruta-2';   // bump when audio files change
const nn = Array.from({ length: 32 }, (_, i) => String(i + 1).padStart(2, '0'));
const CUES = ['go', 'good1', 'good2', 'good3', 'again', 'next', 'done', 'silent', 'placement', 'test', 'pass', 'fail', 'placed', 'retry'];
const FILES = ['./', ...nn.flatMap(n => ['.mp3', '-en.mp3', '-es.mp3', '-slow.mp3'].map(s => 'audio/' + n + s)), ...CUES.map(c => 'audio/cue-' + c + '.mp3')];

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
    e.respondWith(caches.match(r.url).then(hit => !hit ? fetch(r) : r.headers.has('range') ? partial(r, hit) : hit));
  }
});
/* Media players ask for byte ranges, and Safari refuses a plain 200 in reply. */
async function partial(r, hit) {
  const buf = await hit.arrayBuffer(), m = /bytes=(\d*)-(\d*)/.exec(r.headers.get('range')) || [];
  const start = m[1] ? +m[1] : m[2] ? Math.max(0, buf.byteLength - m[2]) : 0;
  const end = m[1] && m[2] ? Math.min(+m[2], buf.byteLength - 1) : buf.byteLength - 1;
  return new Response(buf.slice(start, end + 1), { status: 206, headers: {
    'Content-Type': 'audio/mpeg', 'Accept-Ranges': 'bytes', 'Content-Length': end - start + 1,
    'Content-Range': 'bytes ' + start + '-' + end + '/' + buf.byteLength } });
}
