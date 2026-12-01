/* Seth.iOS: only verified same-version app shell assets are stored offline.
 * Private API responses are always passed through and never cached. */
const VERSION = '0.5.1';
const CACHE = 'seth-ios-shell-v0.5.1';
const ASSETS = ['/', '/index.html', '/style.css', '/app.js', '/manifest.webmanifest', '/icon-192.png', '/icon-512.png', '/icon.svg'];

async function verifiedShell(cache) {
  // A manifest and all assets are fetched before any cache entry is updated.
  // This rejects a mixed release if Seth.main switches versions mid-install.
  const manifestRes = await fetch('/update-manifest.json', {cache:'no-store'});
  if (!manifestRes.ok) throw new Error('Missing Seth.iOS release manifest');
  const manifest = await manifestRes.json();
  if (manifest.format !== 'seth-ios-release-v1' || manifest.version !== VERSION ||
      !manifest.files || typeof manifest.files !== 'object') {
    throw new Error('Incorrect Seth.iOS release identity');
  }
  const responses = await Promise.all(ASSETS.map(path => fetch(path, {cache:'no-store'})));
  if (responses.some(r => !r.ok)) throw new Error('Incomplete Seth.iOS app shell');
  if (!crypto.subtle) throw new Error('Secure asset verification is unavailable');
  const checks = await Promise.all(responses.map(async (response, i) => {
    const file = ASSETS[i] === '/' ? 'index.html' : ASSETS[i].slice(1);
    const digest = await crypto.subtle.digest('SHA-256', await response.clone().arrayBuffer());
    const hex = Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2,'0')).join('');
    return manifest.files[file] === hex;
  }));
  if (checks.some(ok => !ok)) throw new Error('Inconsistent Seth.iOS release assets');
  // Only now store the fully checked shell. A failed install never activates.
  await Promise.all(responses.map((response, i) => cache.put(ASSETS[i], response)));
}

self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(verifiedShell).then(() => self.skipWaiting()));
});
self.addEventListener('activate', event => {
  event.waitUntil(Promise.all([
    caches.keys().then(keys => Promise.all(keys.filter(key => key !== CACHE && key.startsWith('seth-ios-shell-')).map(key => caches.delete(key)))),
    self.clients.claim()
  ]));
});
self.addEventListener('fetch', event => {
  const url = new URL(event.request.url);
  if (event.request.method !== 'GET' || url.origin !== self.location.origin || url.pathname.startsWith('/api/')) return;
  if (!ASSETS.includes(url.pathname)) return;
  // Read one consistent shell offline or online. Do not mix page script versions.
  event.respondWith(caches.open(CACHE).then(cache =>
    cache.match(url.pathname).then(cached => cached || fetch(event.request, {cache:'no-store'}))));
});
