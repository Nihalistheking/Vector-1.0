'use strict';
// Keeps a copy of the page itself, so Vector still opens and says so when your Mac is asleep. Nothing you say is ever kept here.
const NAME = 'vector-page', FILES = ['./', 'phone.css', 'cards.css', 'core.js', 'cards.js', 'phone.js', 'ears.js', 'icon.png', 'manifest.json'];
addEventListener('install', e => e.waitUntil(caches.open(NAME).then(c => c.addAll(FILES)).then(() => skipWaiting())));
addEventListener('activate', e => e.waitUntil(clients.claim()));
addEventListener('fetch', e => {
  const url = new URL(e.request.url); if (e.request.method !== 'GET' || url.origin !== location.origin || url.pathname === '/events') return;
  const fresh = fetch(e.request).then(r => { if (r.ok) { const copy = r.clone(); caches.open(NAME).then(c => c.put(e.request, copy)); } return r; });
  e.respondWith(Promise.race([fresh, new Promise((_, no) => setTimeout(no, 2500))]).catch(async () => await caches.match(e.request, {ignoreSearch: true}) || fresh));
});
