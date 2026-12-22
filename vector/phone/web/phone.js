'use strict';
{
// Vector on your phone. It hears what your Mac says as a stream of [what, value], and answers with small posts.
const $ = q => document.querySelector(q), root = document.documentElement, body = document.body;
const app = $('#app'), door = $('#door'), chat = $('#chat'), thread = $('#thread'), box = $('#text'), callPage = $('#calling');
const holo = Hologram($('#holo'), {points: 5200, traces: 220, dust: 90, dpr: 2, solid: .6, rest: 24}) || {at() {}, start() {}, stop() {}, once() {}, pulse() {}, goal: {}};
const saved = {get(k) { try { return localStorage.getItem(k) || ''; } catch { return ''; } }, set(k, v) { try { v ? localStorage.setItem(k, v) : localStorage.removeItem(k); } catch {} }};
const own = navigator.standalone || matchMedia('(display-mode: standalone)').matches, apple = /iPhone|iPad/.test(navigator.userAgent);
let key = saved.get('vector.key'), state = 'idle', on = false, heardAt = 0, tries = 0, live = null;

// ---- reaching the Mac
const post = async (where, data, more = {}) => {
  const raw = data instanceof ArrayBuffer, r = await fetch(where, {method: 'POST', body: raw ? data : JSON.stringify(data), headers: {Authorization: `Bearer ${key}`, 'Content-Type': raw ? 'application/octet-stream' : 'application/json'}, ...more});
  if (r.status === 401) letGo(); if (!r.ok) throw new Error(r.status); return r;
};
const act = (what, more) => post('do', {do: what, ...more});
async function connect() {
  live?.abort(); const mine = live = new AbortController(); heardAt = Date.now();
  try {
    const r = await fetch('events', {headers: {Authorization: `Bearer ${key}`}, signal: mine.signal, cache: 'no-store'}); if (r.status === 401) return letGo(); if (!r.ok) throw 0;
    const from = r.body.getReader(), words = new TextDecoder(); let text = '';
    while (true) {
      const {done, value} = await from.read(); if (done || live !== mine) break; heardAt = Date.now(); text += words.decode(value, {stream: true});
      for (let at; (at = text.indexOf('\n\n')) >= 0; text = text.slice(at + 2)) if (text.startsWith('data: ')) { const [what, v] = JSON.parse(text.slice(6, at)); HEAR[what]?.(v); }
    }
  } catch {}
  if (live !== mine || !key) return; reached(false); setTimeout(() => { if (live === mine) connect(); }, Math.min(8000, 600 * 2 ** tries++));
}
const reached = yes => { on = yes; if (yes) tries = 0; how(); };
setInterval(() => { if (key && !document.hidden && Date.now() - heardAt > 38000) connect(); }, 4000);
document.addEventListener('visibilitychange', () => { if (!document.hidden && key && (!on || Date.now() - heardAt > 16000)) connect(); if (!document.hidden && call) awake(); if (!document.hidden && on) looked(); });
addEventListener('online', () => key && connect());

const HOW = {idle: 'Connected to your Mac', listening: 'Listening', thinking: 'Thinking', loading: 'Waking up'};
function how(text) { const p = $('#how'); p.className = on ? '' : 'off'; p.textContent = text || (on ? HOW[state] || HOW.idle : tries > 1 ? 'Can’t reach your Mac. Is it awake, with Vector open?' : 'Connecting'); if (!call) holo.state = !on ? 'loading' : state === 'thinking' ? 'thinking' : 'idle'; }

// ---- the chat
const near = () => chat.scrollHeight - chat.scrollTop - chat.clientHeight < 120, down = () => { chat.scrollTop = chat.scrollHeight; };
const change = (make, always) => { const follow = always || near(); make(); if (follow) down(); };
const tidy = t => t.replace(/\*\*([^*]+)\*\*/g, '$1').replace(/^#{1,6}\s+/gm, '').replace(/^\s*[-*]\s+/gm, '• ').replace(/`([^`\n]+)`/g, '$1').replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '$1: $2').trim();
function words(node, text) {
  const out = []; let at = 0; text = tidy(text);
  for (const m of text.matchAll(/https?:\/\/[^\s<>"]+[^\s<>".,;:!?)\]]/g)) { const a = el('a', '', m[0].replace(/^https?:\/\/(www\.)?/, '').slice(0, 60)); a.href = m[0]; a.target = '_blank'; a.rel = 'noopener'; out.push(text.slice(at, m.index), a); at = m.index + m[0].length; }
  node.replaceChildren(...out, text.slice(at));
}
let answer = null, lastAt = 0;  // the answer being written right now
function say(who, text, at = Date.now() / 1000) {
  $('.hello')?.remove(); const e = el('div', who); if (at - lastAt > 1200) { const d = new Date(at * 1000), today = new Date().toDateString() === d.toDateString(); thread.append(el('p', 'when', `${today ? '' : `${d.toLocaleDateString([], {weekday: 'long'})} `}${d.toLocaleTimeString([], {hour: 'numeric', minute: '2-digit'})}`)); }
  lastAt = at; e.raw = text; words(e, text); const busy = $('#thread>.doing'); busy ? busy.before(e) : thread.append(e); return e;
}
function draw(c) {
  if (!KINDS[c.kind]) return null; const e = el('section', c.warn ? 'card warn' : 'card'), inside = el('div', 'in'); e.data = c;
  if (c.title) { const h = el('h2', '', c.title); if (c.corner) h.append(el('b', '', c.corner)); inside.append(h); }
  const parts = KINDS[c.kind](c).filter(Boolean); e.tick = parts.find(p => p.tick)?.tick; inside.append(...parts); e.append(inside); return e;
}
function card(c) { const e = draw(c); if (!e) return; const old = [...thread.querySelectorAll('.card')].find(o => o.data.id === c.id); $('.hello')?.remove(); if (old) return old.replaceWith(e); const busy = $('#thread>.doing'); busy ? busy.before(e) : thread.append(e); if (call) $('#shown').replaceChildren(draw(c)); }
setInterval(() => { for (const e of document.querySelectorAll('.card')) e.tick?.(); }, 1000);
function doing(text) { $('#thread>.doing')?.remove(); if (!text) return; const e = el('div', 'doing'); e.append(el('div', '', text)); thread.append(e); }
function question(q) {
  const where = $('#waiting'); where.replaceChildren(); $('#shown .warn')?.remove(); if (!q) return;
  const make = () => { const e = el('section', 'card warn'), i = el('div', 'in'), b = el('div', 'answer'); i.append(el('p', 'big', q.text)); if (q.detail) i.append(el('div', 'quote', q.detail)); for (const [t, yes] of [['Yes', true], ['No', false]]) { const x = el('button', yes ? 'main' : '', t); x.onclick = () => { act('answer', {yes}).catch(lost); question(null); }; b.append(x); } i.append(b); e.append(i); return e; };
  where.append(make()); if (call) $('#shown').replaceChildren(make()); down();
}
const lost = () => how('That didn’t go through. Is your Mac awake?');
function hello() {
  const e = el('div', 'hello'); e.append(el('p', '', 'Text me anything you’d ask at your Mac, or tap Call and just talk.'));
  for (const t of ['What’s next today?', 'What’s due tomorrow?', 'Any new emails?']) { const b = el('button', '', t); b.onclick = () => send(t); e.append(b); } thread.append(e);
}

const HEAR = {
  before(all) {
    thread.replaceChildren(); answer = null; lastAt = 0; state = all.state;
    for (const [what, v, at] of all.chat) what === 'card' ? card(v) : say(what, v, at); if (all.saying) answer = say('vector', all.saying); if (!all.chat.length && !all.saying) hello();
    question(all.asking); reached(true); pushKey = all.push || ''; if (!document.hidden) looked(); offer(); buzz().catch(() => {}); down(); if (call && !all.call && call.began) over('The call dropped.');
  },
  you(t) { change(() => say('you', t), true); if (call) { $('#heard').textContent = t; $('#says').textContent = ''; $('#shown').replaceChildren(); } },
  you_again(t) { const e = [...thread.querySelectorAll('.you')].at(-1); if (e) words(e, t); $('#heard').textContent = t; },
  piece(t) { change(() => { doing(); answer ??= say('vector', ''); answer.raw += t; words(answer, answer.raw); }); if (call && t.trim()) $('#says').textContent = t.trim(); },
  vector(t) { change(() => say('vector', t)); if (call) $('#says').textContent = t; },
  card(c) { change(() => card(c)); }, ask(q) { question(q); },
  step(t) { change(() => doing(t)); if (call && !playing.size) $('#says').textContent = t; },
  state(s) { state = s; if (s !== 'thinking') doing(); how(); },
  done() { answer = null; doing(); },
  seen(n) { if (!document.hidden) act('got', {n}).catch(() => {}); },
  audio(b) { if (call) play(b); }, hush() { quiet(); }, ended() { if (call) setTimeout(() => over(), Math.max(0, (until - (sound?.currentTime ?? 0)) * 1000) + 350); },
};
async function send(text) {
  text = text.trim(); if (!text) return; box.value = ''; grow(); const about = /^\W*(?:please )?(?:(?:turn|switch) )?(?:(on|off) (?:the |my )?notifications?|(?:the |my )?notifications? (on|off))\W*$/i.exec(text); if (about) return change(() => { say('you', text); aboutBuzz((about[1] || about[2]).toLowerCase() === 'on'); }, true);
  try { await act('say', {text}); } catch { box.value = text; grow(); lost(); } }
const grow = () => { box.style.height = 'auto'; box.style.height = `${Math.min(138, box.scrollHeight + 2)}px`; $('#send').disabled = !box.value.trim(); saved.set('vector.draft', box.value); };
box.addEventListener('input', grow); box.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(box.value); } });
$('#compose').addEventListener('submit', e => { e.preventDefault(); send(box.value); });
$('#send').addEventListener('pointerdown', e => e.preventDefault());  // so the keyboard stays up
document.addEventListener('click', e => {
  const b = e.target.closest('.card button,.card .row.go'); if (!b) return; const c = b.closest('.card').data;
  if (b.dataset.open) { if (b.dataset.open.startsWith('https://')) open(b.dataset.open, '_blank', 'noopener'); } else if (b.dataset.act && c) { const [what, value] = JSON.parse(b.dataset.act); act('press', {id: c.id, what, value}).catch(lost); }
});

// ---- notifications. iPhones only allow them once Vector is on your home screen, and only ask after a tap
let pushKey = ''; const canBuzz = () => 'PushManager' in window && 'Notification' in window && navigator.serviceWorker && (own || !apple);
const raw64 = t => Uint8Array.from(atob(t.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0)), alike = (a, b) => { a = new Uint8Array(a || []); return a.length === b.length && a.every((x, i) => x === b[i]); };
function looked() { act('got', {n: 0}).catch(() => {}); navigator.serviceWorker?.ready.then(r => r.getNotifications?.()).then(list => list?.forEach(n => n.close())).catch(() => {}); }
const offer = () => { $('#offer').hidden = !(pushKey && canBuzz() && Notification.permission === 'default' && saved.get('vector.buzz') !== 'no'); };
async function buzz(first) {
  if (!pushKey || !canBuzz() || Notification.permission !== 'granted' || saved.get('vector.buzz') === 'no') return; const mine = raw64(pushKey), reg = await navigator.serviceWorker.ready; let sub = await reg.pushManager.getSubscription();
  if (sub && !alike(sub.options.applicationServerKey, mine)) { await sub.unsubscribe(); sub = null; } sub ??= await reg.pushManager.subscribe({userVisibleOnly: true, applicationServerKey: mine});
  const now = `${key.slice(0, 8)} ${sub.endpoint}`; if (first || saved.get('vector.sub') !== now) { await act('push', {sub: sub.toJSON(), first: !!first}); saved.set('vector.sub', now); }
}
function turnOn() {  // the question to your phone has to come straight from the tap
  saved.set('vector.buzz', ''); Notification.requestPermission().then(yes => { offer(); if (yes === 'granted') return buzz(true).then(() => how('Notifications are on.')); how(yes === 'denied' ? 'They’re blocked. Look in Settings, Notifications, Vector.' : ''); }).catch(() => how('Your phone wouldn’t turn them on. Try again in a moment.')); setTimeout(() => how(), 7000);
}
async function turnOff() { saved.set('vector.buzz', 'no'); saved.set('vector.sub', ''); offer(); await act('push', {sub: null}); const reg = await navigator.serviceWorker?.ready; await (await reg?.pushManager?.getSubscription())?.unsubscribe(); }
function aboutBuzz(yes) {
  if (!yes) { turnOff().catch(lost); return say('vector', 'Notifications are off.'); } if (!canBuzz()) return say('vector', apple && !own ? 'Add me to your home screen first. iPhones only allow it from there.' : 'This browser can’t do notifications.');
  saved.set('vector.buzz', ''); if (Notification.permission === 'granted') { buzz(true).catch(lost); return say('vector', 'Notifications are on.'); } if (Notification.permission === 'denied') return say('vector', 'They’re blocked on your phone. In Settings, open Notifications, then Vector, and allow them.'); offer(); say('vector', 'Tap Turn on below, and say yes when your phone asks.');
}
$('#buzzyes').onclick = turnOn; $('#buzzno').onclick = () => { saved.set('vector.buzz', 'no'); offer(); how('Okay. Text me “notifications on” any time.'); setTimeout(() => how(), 7000); };

// ---- calls
let call = null, sound = null, out = null, meter = null, until = 0, lit = null, muted = false; const playing = new Set(), going = [];
async function ring() {
  if (call) return; call = {began: 0}; callPage.hidden = false; app.hidden = true; $('#long').textContent = 'Calling'; for (const q of ['#heard', '#says']) $(q).textContent = ''; $('#shown').replaceChildren(); mute(false); fit();
  try {
    if (!navigator.mediaDevices) throw new Error('secure'); if (navigator.audioSession) navigator.audioSession.type = 'play-and-record';
    const mic = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1}}); if (!call) return mic.getTracks().forEach(t => t.stop()); call.mic = mic;
    sound = new (window.AudioContext || window.webkitAudioContext)(); await sound.resume(); await sound.audioWorklet.addModule('ears.js');
    out = sound.createGain(); meter = sound.createAnalyser(); meter.fftSize = 512; out.connect(meter); meter.connect(sound.destination);
    const ears = call.ears = new AudioWorkletNode(sound, 'ears'), silent = sound.createGain(); silent.gain.value = 0; sound.createMediaStreamSource(mic).connect(ears); ears.connect(silent); silent.connect(sound.destination);
    ears.port.onmessage = ({data}) => { if (!call) return; call.level = muted ? 0 : data.level; going.push({over: playing.size > 0 || sound.currentTime < until + .15, sound: muted ? new Int16Array(data.sound.length) : data.sound}); if (going.length > 400) going.splice(0, 200); pump(); };
    mic.getAudioTracks()[0].addEventListener('ended', () => hang()); await act('start_call'); if (!call) return; call.began = Date.now(); awake(); frame();
  } catch (e) { const why = e?.name === 'NotAllowedError' ? 'I can’t hear you without the microphone. Allow it when your phone asks, then call again.' : e?.message === 'secure' ? 'Calls only work from Vector’s private https address.' : 'The call didn’t go through. Is your Mac awake, with Vector open?'; over(why); }
}
async function pump() {
  if (call?.sending || !call) return; const mine = call; mine.sending = true;
  while (going.length && call === mine) {
    const {over} = going[0], take = []; while (going.length && going[0].over === over && take.length < 30) take.push(going.shift().sound); const all = new Int16Array(take.reduce((n, s) => n + s.length, 0)); let at = 0; for (const s of take) { all.set(s, at); at += s.length; }
    try { await post(`hear?over=${over ? 1 : 0}`, all.buffer); mine.missed = 0; } catch { if (++mine.missed > 12) over_(mine); await new Promise(r => setTimeout(r, 250)); }
  }
  mine.sending = false;
}
const over_ = mine => { if (call === mine) over('The call dropped. Your Mac can’t be reached.'); };
function play(b64) {
  if (!sound) return; const raw = atob(b64), n = raw.length >> 1; if (!n) return; const piece = sound.createBuffer(1, n, 16000), to = piece.getChannelData(0); for (let i = 0; i < n; i++) { const v = raw.charCodeAt(2 * i) | raw.charCodeAt(2 * i + 1) << 8; to[i] = (v > 32767 ? v - 65536 : v) / 32768; }
  const s = sound.createBufferSource(); s.buffer = piece; s.connect(out); until = Math.max(until, sound.currentTime + .06); s.start(until); until += piece.duration; playing.add(s); s.onended = () => playing.delete(s);
}
function quiet() { for (const s of playing) { try { s.stop(); } catch {} } playing.clear(); until = 0; }
const wave = new Uint8Array(512), loudness = () => { meter.getByteTimeDomainData(wave); let t = 0; for (const v of wave) t += (v - 128) ** 2; return Math.min(1, Math.sqrt(t / wave.length) / 26); };
function frame() {
  if (!call) return; requestAnimationFrame(frame); if (call.began) { const t = clock((Date.now() - call.began) / 1000); if ($('#long').textContent !== t) $('#long').textContent = t; }
  const talking = playing.size > 0; holo.state = talking ? 'speaking' : state === 'thinking' ? 'thinking' : muted ? 'idle' : 'listening'; holo.voice = talking ? loudness() : Math.min(1, (call.level || 0) * 7);
}
function mute(yes) { muted = yes; $('#mute').setAttribute('aria-pressed', yes); $('#mute').textContent = yes ? 'Muted' : 'Mute'; }
async function awake() { try { lit = await navigator.wakeLock?.request('screen'); } catch {} }
function over(why) {
  if (!call) return; call.mic?.getTracks().forEach(t => t.stop()); call = null; quiet(); going.length = 0; sound?.close().catch(() => {}); sound = null; lit?.release().catch(() => {}); lit = null; if (navigator.audioSession) navigator.audioSession.type = 'auto';
  callPage.hidden = true; app.hidden = false; holo.voice = 0; how(why); fit(); down(); if (why) setTimeout(() => how(), 7000);
}
function hang(quickly) { if (!call) return; act('end_call', {}).catch(() => {}); over(); }
$('#ring').onclick = ring; $('#end').onclick = () => hang(); $('#mute').onclick = () => mute(!muted);
addEventListener('pagehide', () => { if (call) fetch('do', {method: 'POST', keepalive: true, headers: {Authorization: `Bearer ${key}`, 'Content-Type': 'application/json'}, body: '{"do":"end_call"}'}).catch(() => {}); });

// ---- pairing
function knock(code) { app.hidden = true; door.hidden = false; $('#home').hidden = code; $('#pair').hidden = !code; if (code) $('#code').focus(); holo.state = 'idle'; fit(); }
function letGo() { key = ''; saved.set('vector.key', ''); live?.abort(); live = null; if (call) over(); knock(own || !apple); }
function enter() { door.hidden = true; app.hidden = false; fit(); how(); connect(); }
$('#here').onclick = () => knock(true);
$('#pair').addEventListener('submit', async e => {
  e.preventDefault(); const code = $('#code').value.replace(/\D/g, ''), wrong = $('#wrong'); if (code.length !== 6) { wrong.textContent = 'The code has six numbers.'; return; } wrong.textContent = '';
  const name = /iPad/.test(navigator.userAgent) ? 'iPad' : apple ? 'iPhone' : /Android/.test(navigator.userAgent) ? 'Android phone' : 'Browser';
  try { const r = await fetch('pair', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({code, name})}); if (!r.ok) { wrong.textContent = r.status === 403 ? 'That code didn’t work. Get a new one on your Mac and try again.' : 'Something went wrong. Try again.'; return; } key = (await r.json()).key; saved.set('vector.key', key); $('#code').value = ''; $('#code').blur(); enter(); }
  catch { wrong.textContent = 'I can’t reach your Mac. Is it awake, with Vector open?'; }
});

// ---- where everything goes, with or without the keyboard
function fit() {
  const v = window.visualViewport, high = v?.height ?? innerHeight, top = v?.offsetTop ?? 0, typing = innerHeight - high > 140, wide = innerWidth, follow = near(); root.style.setProperty('--high', `${high}px`); root.style.setProperty('--top', `${top}px`); body.classList.toggle('typing', typing);
  const notch = parseFloat(getComputedStyle(app).paddingTop) || 0;
  if (call) { const card = $('#shown').childElementCount, r = Math.min(wide * (card ? .17 : .29), high * (card ? .1 : .17), 170), y = notch + Math.max(high * (card ? .19 : .30), 52 + r * 1.5); root.style.setProperty('--under', `${Math.round(Math.min(y + r * 2.42, high * .64) - notch - 50)}px`); holo.at(wide / 2, y, r); }
  else if (!door.hidden) holo.at(wide / 2, top + high * (typing ? .2 : .3), Math.min(wide * .24, high * .13, 130));
  else { const small = typing || high < 560; root.style.setProperty('--sky', small ? '4px' : '126px'); body.classList.toggle('small', small); small ? holo.at(wide / 2, top + notch + 34, 20) : holo.at(wide / 2, top + notch + 108, 52); if (follow) down(); }
}
let was = 0; new MutationObserver(() => { const n = $('#shown').childElementCount; if (n !== was) { was = n; fit(); } }).observe($('#shown'), {childList: true});
for (const t of ['resize', 'scroll']) window.visualViewport?.addEventListener(t, fit); addEventListener('resize', fit);
box.addEventListener('focus', () => setTimeout(down, 320));

box.value = saved.get('vector.draft'); holo.start(); holo.form = 1; key ? enter() : knock(own || !apple); fit(); grow(); setTimeout(fit, 400);
navigator.serviceWorker?.register('sw.js').catch(() => {});
}
