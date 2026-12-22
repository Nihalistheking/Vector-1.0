'use strict';
// Pop-ups that draw themselves onto your real screen, out of the orb.
// The app says what to show. This page decides where each one goes, how it moves, and when it leaves.
const NS = 'http://www.w3.org/2000/svg', still = matchMedia('(prefers-reduced-motion: reduce)').matches;
const tell = (what, value) => window.webkit?.messageHandlers?.vector?.postMessage(JSON.stringify({what, value})) ?? window.demoTell?.(what, value);
const room = document.getElementById('room'), beams = document.getElementById('beams'), root = document.documentElement;
const el = (tag, cls = '', text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined && text !== null) e.textContent = text; return e; };
const svg = (tag, at = {}, ...kids) => { const e = document.createElementNS(NS, tag); for (const k in at) e.setAttribute(k, at[k]); e.append(...kids); return e; };
const cards = new Map(), clamp = (v, a, b) => Math.max(a, Math.min(b, v)), CUT = 13, EDGE = 24, GAP = 26;
let orb = {x: innerWidth - 84, y: innerHeight - 84, r: 46}, mouse = null, state = 'idle', level = 0, told = '';

// What each kind looks like. Everything from outside goes in as plain text, never as code.
const ring = (part, big, small, lg) => { const r = 44, all = 2 * Math.PI * r, e = el('div', lg ? 'ring lg' : 'ring'), s = svg('svg', {viewBox: '0 0 100 100'}, svg('circle', {cx: 50, cy: 50, r}), svg('circle', {class: 'ticks', cx: 50, cy: 50, r: 36}), svg('circle', {class: 'fill', cx: 50, cy: 50, r, 'stroke-dasharray': all, 'stroke-dashoffset': all * (1 - clamp(part, 0, 1))})), t = el('div', '', big); if (small) t.append(el('small', '', small)); e.append(s, t); return e; };
const rows = list => { const box = el('div', 'rows'); for (const x of list || []) { const r = el('div', x.open ? 'row go' : 'row'); r.append(el('span', '', x.text), el('i', '', x.side ?? '')); if (x.sub) r.append(el('small', '', x.sub)); if (x.open) r.dataset.open = x.open; box.append(r); } return box; };
const buttons = list => { const box = el('div', 'buttons'); for (const b of list || []) { const e = el('button', b.main ? 'main' : '', b.text); e.dataset.act = JSON.stringify([b.do, b.value ?? null]); box.append(e); } return box; };
const clock = s => { s = Math.max(0, Math.round(s)); const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60; return `${h ? `${h}:${String(m).padStart(2, '0')}` : m}:${String(s % 60).padStart(2, '0')}`; };
const until = m => m < 1 ? ['Now', ''] : m < 100 ? [Math.round(m), 'min'] : m < 1440 ? [`${Math.round(m / 60)}`, m < 90 ? 'hour' : 'hours'] : [Math.round(m / 1440), m < 2160 ? 'day' : 'days'];
const KINDS = {
  list: c => [rows(c.items), c.more && el('p', 'tiny', c.more), c.buttons && buttons(c.buttons)],
  number: c => [el('div', 'huge', c.value), c.label && el('p', 'big', c.label), c.note && el('p', 'soft', c.note), c.buttons && buttons(c.buttons)],
  text: c => [c.big && el('p', 'big', c.big), c.text && el('p', '', c.text), c.buttons && buttons(c.buttons)],
  steps: c => { const o = el('ol'); for (const s of c.items || []) { const li = el('li'); li.append(el('span', '', s)); o.append(li); } return [o, c.note && el('p', 'soft', c.note)]; },
  compare: c => { const t = el('table'), head = el('tr'); for (const h of c.columns || []) head.append(el('th', '', h)); t.append(head); for (const r of c.rows || []) { const tr = el('tr'); for (const v of r) tr.append(el('td', '', v)); t.append(tr); } return [t]; },
  chart: c => [chart(c), c.note && el('p', 'soft', c.note)],
  day: c => { const [a, b] = until(c.minutes), box = el('div', 'ringed'), t = el('div'); t.append(el('p', 'big', c.next), el('p', 'soft', c.when)); box.append(ring(1 - clamp(c.minutes / 180, 0, 1), String(a), b), t); return [box, c.items?.length && rows(c.items)]; },
  timer: c => { const box = el('div', 'ringed'), t = el('div'), left = () => Math.max(0, c.ends - Date.now() / 1000), r = ring(left() / c.length, clock(left()), '', true); t.append(el('p', 'big', c.name), buttons([{text: 'Stop it', do: 'stop_timer', value: c.name}])); box.append(r, t); box.tick = () => { const s = left(); r.lastChild.textContent = clock(s); r.querySelector('.fill').setAttribute('stroke-dashoffset', 2 * Math.PI * 44 * (1 - s / c.length)); }; return [box]; },
  grades: c => { const box = el('div'); for (const g of c.items || []) { const r = el('div', g.low ? 'gauge low' : 'gauge'), bar = el('div', 'bar'); bar.style.setProperty('--to', clamp(g.value, 0, 100)); r.append(el('span', '', g.name), bar, el('b', '', g.shown)); box.append(r); } return [c.value && el('div', 'huge', c.value), c.label && el('p', 'soft', c.label), box, c.note && el('p', 'soft', c.note)]; },
  music: c => { const eq = el('div', c.playing ? 'eq' : 'eq off'); for (let i = 0; i < 34; i++) { const b = el('i'); b.style.setProperty('--n', (i * 7919 % 34)); eq.append(b); } return [el('p', 'big', c.track), el('p', 'soft', c.artist), eq, buttons([{text: 'Back', do: 'music', value: 'back'}, {text: c.playing ? 'Pause' : 'Play', do: 'music', value: c.playing ? 'pause' : 'play', main: true}, {text: 'Next', do: 'music', value: 'next'}])]; },
  message: c => [el('p', 'big', c.who), el('p', '', c.text), c.replies?.length && replies(c), c.buttons && buttons(c.buttons)],
  job: c => { const t = el('div', c.part === undefined || c.part === null ? 'track busy' : 'track'), s = el('div', 'doing'); if (c.done) t.className = 'track'; t.style.setProperty('--to', c.done ? 100 : (c.part || 0) * 100); for (const x of (c.steps || []).slice(-3)) s.append(el('div', '', x)); return [el('p', 'big', c.what), s, t, c.note && el('p', 'soft', c.note), c.buttons && buttons(c.buttons)]; },
  note: c => [web(c), c.about && el('p', '', c.about), ...(c.facts || []).slice(0, 4).map(f => el('p', 'fact', f)), c.links?.length && chips(c.links)],
  ask: c => [el('p', 'big', c.text), c.detail && el('div', 'quote', c.detail), buttons([{text: 'Yes', do: 'answer', value: true, main: true}, {text: 'No', do: 'answer', value: false}])],
  picture: c => { const i = el('img'); i.src = c.src; i.alt = c.title || ''; i.style.cssText = 'width:100%;display:block'; return [i, c.note && el('p', 'soft', c.note)]; },
};
const chips = list => { const box = el('div', 'chips'); for (const x of list.slice(0, 7)) box.append(el('span', 'chip', x)); return box; };
const replies = c => { const box = el('div', 'rows'); c.replies.slice(0, 3).forEach((r, i) => { const e = el('div', 'row go'); e.append(el('span', '', r), el('i', '', 'Send')); e.dataset.act = JSON.stringify(['reply', {to: c.to, app: c.app, text: r}]); box.append(e); }); return box; };
function web(c) {
  const n = Math.min(12, c.links?.length || 0), s = svg('svg', {class: 'web', viewBox: '0 0 300 108'}); if (!n) return null;
  for (let i = 0; i < n; i++) { const a = i * 2.39996 + .6, r = 26 + 20 * (i % 3), x = 150 + Math.cos(a) * r * 2.5, y = 54 + Math.sin(a) * r * .82; s.append(svg('line', {x1: 150, y1: 54, x2: x, y2: y}), svg('circle', {cx: x, cy: y, r: 3.4})); }
  s.append(svg('circle', {class: 'c', cx: 150, cy: 54, r: 7})); return s;
}
function chart(c) {
  const v = (c.values || []).map(Number).filter(Number.isFinite).slice(0, 14), W = 300, H = 96, hi = Math.max(...v, 0), lo = c.line ? Math.min(...v) - (hi - Math.min(...v)) * .25 : Math.min(0, ...v), y = q => 12 + (H - 12) * (1 - (q - lo) / (hi - lo || 1)), s = svg('svg', {class: 'chart', viewBox: `0 0 ${W} 128`}), step = W / v.length, unit = c.unit || '';
  if (c.line) { const at = v.map((q, i) => [step * (i + .5), y(q)]); s.append(svg('path', {d: 'M' + at.map(p => p.map(Math.round).join(' ')).join('L'), pathLength: 1})); at.forEach(([x, q], i) => { if (!i || i === v.length - 1) { s.append(svg('circle', {cx: x, cy: q, r: 4})); const t = svg('text', {class: 'v', x, y: q - 11}); t.textContent = v[i] + unit; s.append(t); } }); }
  else v.forEach((q, i) => { const r = svg('rect', {x: step * i + step * .16, y: y(Math.max(q, 0)), width: step * .68, height: Math.max(2, Math.abs(y(q) - y(0))), class: i === v.length - 1 ? 'last' : ''}); r.style.setProperty('--n', i); const t = svg('text', {class: 'v', x: step * (i + .5), y: y(Math.max(q, 0)) - 6}); t.textContent = q + unit; s.append(r); if (v.length < 9) s.append(t); });
  (c.labels || []).slice(0, v.length).forEach((l, i) => { if (v.length > 7 && i % 2) return; const t = svg('text', {x: step * (i + .5), y: 118}); t.textContent = String(l).slice(0, 12); s.append(t); }); return s;
}
// Titles decode into place
function decode(node, text) {
  if (still) { node.textContent = text; return; } const from = performance.now(), marks = 'ABCDEFGHKLMNPRSTUVXYZ0123456789/<>=+';
  (function go(t) { const k = clamp((t - from - 260) / 420, 0, 1), n = Math.floor(text.length * k); node.textContent = text.slice(0, n) + [...text.slice(n)].map(c => c === ' ' ? ' ' : t - from < 200 ? ' ' : marks[Math.random() * marks.length | 0]).join(''); if (k < 1 && node.isConnected) requestAnimationFrame(go); else node.textContent = text; })(from);
}

// One pop-up's life
function pop(c) {
  if (!KINDS[c.kind] && c.id !== 'say') return; c.id ||= `${c.kind}:${c.title || ''}`; let k = cards.get(c.id);
  if (k && !k.leaving) { k.data = c; k.old = false; fill(k); k.stay = c.stay ?? k.stay; k.left = k.stay; measure(k); layout(); return k; }
  const box = el('section', `card new ${c.id === 'say' ? 'say' : `is-${c.kind}`}${c.warn ? ' warn' : ''}`), float = el('div', 'float'), inside = el('div', 'in'), tools = el('div', 'tools'); box.setAttribute('aria-label', c.title || 'Vector'); if (c.wide) box.style.setProperty('--w', `${c.wide}px`);
  for (const [cls, text, act] of [['pin', 'Keep', 'pin'], ['x', 'Close', 'close']]) { const b = el('button', cls, text); b.dataset.tool = act; tools.append(b); }
  k = {id: c.id, data: c, box, inside, float, stay: c.stay ?? 9, left: c.stay ?? 9, born: performance.now(), w: 336, h: 100, x: 0, y: 0, moved: false, pinned: !!c.pinned};
  const frame = svg('svg', {class: 'frame'}), back = svg('svg', {class: 'back'}); k.frame = frame; k.back = back; float.append(back, el('div', 'glass'), frame, inside, el('div', 'scan'), tools); box.append(float); if (k.pinned) box.classList.add('pinned'); room.append(box);
  cards.set(c.id, k); fill(k); measure(k); const waiting = [...cards.values()].filter(o => o !== k && !o.leaving && performance.now() - o.born < 400).length; box.style.setProperty('--at', `${(waiting * .13).toFixed(2)}s`); box.style.setProperty('--late', `${-(cards.size * 1.7) % 6}s`);
  place(k); box.getBoundingClientRect(); layout(true); spark(k, waiting * 130); tell('pop_up', c.id);
  setTimeout(() => box.classList.remove('new'), 1500 + waiting * 130); setTimeout(() => box.classList.add('calm'), 24000);
  const spare = [...cards.values()].filter(o => !o.leaving && !o.pinned && !o.moved && o.id !== 'say' && !o.data.must); if (spare.length > 5) drop(spare[0].id); return k;
}
function fill(k) {
  const c = k.data, parts = (c.id === 'say' ? sayParts(k) : KINDS[c.kind](c)).filter(Boolean), kept = k.inside.querySelector('h2'); let head = kept;
  if (c.title) { if (!head) { head = el('h2'); head.append(el('span')); } const t = head.firstChild; if (t.dataset.t !== c.title) { t.dataset.t = c.title; decode(t, c.title); } head.querySelector('b')?.remove(); if (c.corner) head.append(el('b', '', c.corner)); }
  k.inside.replaceChildren(...(c.title ? [head] : []), ...parts); [...k.inside.children].forEach((e, i) => e.style.setProperty('--n', i)); k.tick = parts.find(p => p.tick)?.tick;
}
const cut = (w, h) => `M${CUT} .5H${w - .5}V${h - CUT}L${w - CUT} ${h - .5}H.5V${CUT}Z`;
function measure(k) {
  const w = k.float.offsetWidth, h = k.float.offsetHeight; if (k.w === w && k.h === h && k.frame.firstChild) return; k.w = w; k.h = h;
  k.frame.replaceChildren(svg('path', {d: cut(w, h), pathLength: 1}), svg('path', {class: 'tab', d: `M${CUT + 9} .5H${CUT + 55}`, pathLength: 1}), svg('path', {class: 'tab', d: `M${w - CUT - 55} ${h - .5}H${w - CUT - 7}`, pathLength: 1})); k.back.replaceChildren(svg('path', {d: cut(w, h)}));
}
function drop(id, fling) {
  const k = cards.get(id); if (!k || k.leaving) return; k.leaving = true; k.box.classList.remove('hover', 'held'); k.beam?.classList.add('gone');
  if (fling) { k.box.classList.add('flung'); k.box.style.transform = `translate3d(${k.x + fling[0] * .35}px,${k.y + fling[1] * .35}px,-120px) rotateY(${clamp(fling[0] / 40, -50, 50)}deg) rotateX(${clamp(-fling[1] / 40, -40, 40)}deg)`; }
  else k.box.classList.add('out');
  setTimeout(() => { k.box.remove(); k.beam?.remove(); if (cards.get(id) === k) cards.delete(id); layout(); tell('pop_gone', id); if (!cards.size) tell('pop_none'); }, still ? 60 : fling ? 560 : 430);
}

// Where they go: the words beside the orb, everything else stacked above it
function layout() {
  const right = orb.x > innerWidth / 2, low = orb.y > innerHeight / 2, say = cards.get('say'), live = [...cards.values()].filter(k => !k.leaving), narrow = innerWidth < 700, top = 44;
  if (say && !say.leaving && !say.moved) place(say, narrow ? 16 : right ? orb.x - orb.r - 46 - say.w : orb.x + orb.r + 46, low ? Math.min(innerHeight - EDGE - say.h, narrow ? orb.y - orb.r - 24 - say.h : orb.y + orb.r * .72 - say.h) : Math.max(top, orb.y - orb.r * .72));
  const words = Math.max(150, say && !say.leaving && !say.moved ? say.h : 0) + GAP, start = low ? Math.min(orb.y - orb.r - 34, Math.min(innerHeight - EDGE, orb.y + orb.r * .72) - words) : Math.max(orb.y + orb.r + 34, orb.y - orb.r * .72 + words);  // room for the words is always kept, so nothing jumps when they change
  let edge = right ? innerWidth - EDGE : EDGE, y = start, wide = 0, column = 0;
  for (const k of live) {
    if (k === say || k.moved) continue;
    if (wide && (low ? y - k.h < top : y + k.h > innerHeight - EDGE)) { edge += (right ? -1 : 1) * (wide + GAP); y = start; wide = 0; column++; }
    k.column = column; place(k, narrow ? 16 : right ? edge - k.w : edge, low ? Math.max(top, y - k.h) : y); y += (low ? -1 : 1) * (k.h + GAP); wide = Math.max(wide, k.w);
  }
  live.forEach(drawBeam); share();
}
function place(k, x = k.x, y = k.y) {
  k.x = x; k.y = y; const s = k.box.style, lean = (x + k.w / 2) / innerWidth - .5; s.setProperty('--x', `${Math.round(x)}px`); s.setProperty('--y', `${Math.round(y)}px`); s.setProperty('--ry', `${(-lean * (k.id === 'say' ? 9 : 19)).toFixed(1)}deg`); s.setProperty('--rx', `${(((y + k.h / 2) / innerHeight - .5) * 7).toFixed(1)}deg`); s.setProperty('--from', lean > 0 ? '16px' : '-16px');
}
// The light that ties each one to the orb
function wire(k) {
  const right = orb.x > innerWidth / 2, low = orb.y > innerHeight / 2, r = orb.r + 9;
  if (k.moved) { const cx = clamp(orb.x, k.x, k.x + k.w), cy = clamp(orb.y, k.y, k.y + k.h), a = Math.atan2(cy - orb.y, cx - orb.x); return [`M${orb.x + Math.cos(a) * r} ${orb.y + Math.sin(a) * r}L${cx} ${cy}`, cx, cy]; }
  if (k.id === 'say') { const x = right ? k.x + k.w : k.x, y = clamp(orb.y, k.y + 18, k.y + k.h - 18); return [`M${orb.x + (right ? -r : r)} ${orb.y}L${(orb.x + x) / 2} ${y}H${x}`, x, y]; }
  const rail = k.column ? (right ? k.x + k.w + GAP / 2 : k.x - GAP / 2) : right ? innerWidth - EDGE / 2 : EDGE / 2, x = right ? k.x + k.w : k.x, y = low ? k.y + k.h - 22 : k.y + 22, from = orb.y + (low ? -r : r), turn = from + (low ? -14 : 14);
  return [`M${orb.x} ${from}V${turn}L${rail} ${turn + (low ? -1 : 1) * Math.min(26, Math.abs(rail - orb.x))}V${y}H${x}`, x, y];
}
function drawBeam(k) {
  const [d, x, y] = wire(k); let g = k.beam; if (!g) { g = k.beam = svg('g', {}, svg('path', {class: 'under'}), svg('path', {class: 'glow'}), svg('path', {class: 'core'}), svg('path', {class: 'spark', opacity: 0}), svg('circle', {r: 3}), svg('circle', {class: 'ring', r: 6.5})); beams.append(g); }
  g.querySelectorAll('path').forEach(p => p.setAttribute('d', d)); g.querySelectorAll('circle').forEach(c => { c.setAttribute('cx', x); c.setAttribute('cy', y); }); g.style.opacity = k.pinned || k.moved ? .28 : .8;
}
function spark(k, wait = 0) {
  const g = k.beam; if (!g || still) return; const core = g.querySelector('.core'), glow = g.querySelector('.glow'), s = g.querySelector('.spark'), n = core.getTotalLength() || 1, go = {duration: 300, delay: wait, easing: 'cubic-bezier(.4,0,.3,1)', fill: 'backwards'};
  for (const p of [core, glow]) p.animate([{strokeDasharray: `${n}`, strokeDashoffset: n}, {strokeDasharray: `${n}`, strokeDashoffset: 0}], go); g.querySelectorAll('circle').forEach(c => c.animate([{opacity: 0}, {opacity: 0, offset: .7}, {opacity: 1}], {duration: 420, delay: wait, fill: 'backwards'}));
  s.animate([{opacity: 1, strokeDasharray: `26 ${n + 40}`, strokeDashoffset: 26}, {opacity: 1, strokeDasharray: `26 ${n + 40}`, strokeDashoffset: -n + 20, offset: .92}, {opacity: 0, strokeDasharray: `26 ${n + 40}`, strokeDashoffset: -n}], {duration: 380, delay: wait});
}

// The words beside the orb
const talk = {you: '', was: '', now: '', secs: 0, steps: [], wave: false};
function sayParts() {
  const out = []; if (talk.you) out.push(el('p', 'you', talk.you)); if (talk.was) out.push(el('p', 'was', talk.was));
  if (talk.now) { const p = el('p', 'now'), words = talk.now.split(/\s+/), all = Math.max(1, talk.now.length); let n = 0; words.forEach((w, i) => { const s = el('span', 'w', w); s.style.transitionDelay = `${(talk.secs * .96 * n / all).toFixed(2)}s`; n += w.length + 1; p.append(s, i < words.length - 1 ? ' ' : ''); }); out.push(p); requestAnimationFrame(() => requestAnimationFrame(() => p.classList.add('lit'))); if (!talk.secs) p.classList.add('lit'); }
  else if (talk.steps.length) { const s = el('div', 'doing'); talk.steps.slice(-3).forEach(t => s.append(el('div', '', t))); out.push(s); }
  if (talk.wave) out.push(svg('svg', {class: 'wave', viewBox: '0 0 430 26', preserveAspectRatio: 'none'}, svg('path', {id: 'wavy', d: 'M0 13H430'}))); return out;
}
const say = () => pop({id: 'say', kind: 'say', stay: 4.5});
function hush() { Object.assign(talk, {was: '', now: '', secs: 0, steps: []}); }

// Time, waves, hovering and leaving
let last = performance.now(), phase = 0;
setInterval(() => {
  const now = performance.now(), dt = Math.min(1, (now - last) / 1000), busy = /listening|thinking|speaking/.test(state); last = now;
  for (const k of cards.values()) { if (k.leaving) continue; k.tick?.(); if (k.stay <= 0 || k.pinned || k.moved || k.hover || k.data.must) { k.left = Math.max(k.left, 2.5); continue; } if (busy && (k.id === 'say' || k.data.talk !== false)) { k.left = Math.max(k.left, k.stay); continue; } if ((k.left -= dt) <= 0) drop(k.id); }
}, 250);
(function wave() { requestAnimationFrame(wave); const p = document.getElementById('wavy'); if (!p) return; phase += .16; let d = 'M0 13'; for (let x = 6; x <= 430; x += 6) { const e = Math.sin(Math.PI * x / 430); d += `L${x} ${(13 + Math.sin(x * .055 + phase) * Math.sin(x * .017 - phase * .6) * (1.2 + 11 * level) * e).toFixed(1)}`; } p.setAttribute('d', d); })();
const under = (x, y) => [...cards.values()].reverse().find(k => !k.leaving && x > k.x - 6 && x < k.x + k.w + 6 && y > k.y - 18 && y < k.y + k.h + 6);
function point(x, y) {
  mouse = [x, y]; root.style.setProperty('--mx', (x / innerWidth * 2 - 1).toFixed(3)); root.style.setProperty('--my', (y / innerHeight * 2 - 1).toFixed(3)); const at = held?.k || under(x, y);
  for (const k of cards.values()) { const on = k === at; if (k.hover !== on) { k.hover = on; k.box.classList.toggle('hover', on); } } room.querySelectorAll('.on').forEach(e => e.classList.remove('on')); if (at) document.elementFromPoint(x, y)?.closest('button,.row.go')?.classList.add('on');
}
let shared = ''; function share() { const all = [...cards.values()].filter(k => !k.leaving).map(k => [Math.round(k.x - 8), Math.round(k.y - 20), Math.round(k.w + 16), Math.round(k.h + 28)]), s = JSON.stringify(all); if (s !== shared) { shared = s; tell('pop_rects', all); } }

// Grab one to move it, flick it to throw it away
let held = null;
addEventListener('pointermove', e => { point(e.clientX, e.clientY); if (!held) return; const {k} = held, dx = e.clientX - held.x, dy = e.clientY - held.y; if (!held.far && Math.hypot(dx, dy) < 5) return; if (!held.far) { held.far = true; k.moved = true; k.box.classList.add('held'); } held.trail.push([e.clientX, e.clientY, performance.now()]); held.trail = held.trail.slice(-6); place(k, held.kx + dx, held.ky + dy); drawBeam(k); });
addEventListener('pointerdown', e => { const k = under(e.clientX, e.clientY); if (!k || e.button || e.target.closest('button,.row.go,.quote')) return; held = {k, x: e.clientX, y: e.clientY, kx: k.x, ky: k.y, far: false, trail: []}; room.append(k.box); });
addEventListener('pointerup', () => { if (!held) return; const {k, far, trail} = held; held = null; k.box.classList.remove('held'); if (!far) return; const a = trail[0], b = trail.at(-1), t = Math.max(16, b[2] - a[2]) / 1000, v = [(b[0] - a[0]) / t, (b[1] - a[1]) / t]; if (Math.hypot(...v) > 950 && performance.now() - b[2] < 90) return drop(k.id, v); layout(); });
addEventListener('click', e => {
  const b = e.target.closest('button,.row.go'), k = b && [...cards.values()].find(c => c.box.contains(b)); if (!k) return;
  if (b.dataset.tool === 'close') return drop(k.id); if (b.dataset.tool === 'pin') { k.pinned = !k.pinned; k.box.classList.toggle('pinned', k.pinned); b.textContent = k.pinned ? 'Kept' : 'Keep'; k.left = k.stay; return drawBeam(k); }
  if (b.dataset.open) return tell('pop_open', b.dataset.open); if (b.dataset.act) { const [what, value] = JSON.parse(b.dataset.act); k.data.part ? tell('part', {name: k.data.part, what, value}) : tell(what, value); if (!/music|timer/.test(what)) drop(k.id); }
});
addEventListener('resize', layout);

const HEAR = {
  setup() {}, orb(o) { orb = o; layout(); }, mouse([x, y]) { if (!held) point(x, y); }, level(v) { level = v; },
  pop, drop(id) { drop(id); }, clear() { [...cards.keys()].forEach((id, i) => setTimeout(() => drop(id), i * 70)); },
  keep() { const k = [...cards.values()].filter(c => c.id !== 'say' && !c.leaving).at(-1); if (k && !k.pinned) k.box.querySelector('.pin').click(); },
  state(name) {
    const was = state; state = name; if (name === 'listening') { hush(); talk.you = ''; talk.wave = true; talk.steps = ['Listening']; say(); }
    else if (name === 'thinking') { talk.wave = false; if (was !== 'speaking') { hush(); talk.steps = ['Thinking']; } if (cards.has('say')) say(); }
    else if (name === 'stopped') { hush(); talk.wave = false; drop('say'); } else if (name === 'idle' || name === 'loading') { talk.wave = false; const k = cards.get('say'); if (k) { if (!talk.now && !k.pinned) drop('say'); else k.left = k.stay; } }
  },
  heard(text) { for (const k of cards.values()) k.old = k.id !== 'say' && !k.pinned && !k.moved && !k.data.must && k.data.talk !== false; setTimeout(() => [...cards.values()].forEach(k => k.old && !k.leaving && !k.pinned && drop(k.id)), 450); hush(); talk.you = text; talk.wave = false; talk.steps = ['Thinking']; say(); },
  step(text) { if (state === 'idle') return; if (talk.steps.at(-1) !== text) talk.steps.push(text); talk.now = ''; talk.was = ''; say(); if (/^(Looking at your screen|Reading the window)/.test(text) && !still) { document.getElementById('sweep')?.remove(); const s = el('div'); s.id = 'sweep'; document.body.append(s); setTimeout(() => s.remove(), 1300); } },
  voice(s) { talk.secs = s; },
  caption(text) { if (!text) return; if (state !== 'speaking' && !cards.has('say') && state !== 'idle') return; if (told === text && talk.now === text) return; told = text; talk.was = talk.now; talk.now = text; if (state !== 'speaking') talk.secs = 0; say(); },
  target(t) { document.getElementById('aim')?.remove(); if (!t) return; const e = el('div'); e.id = 'aim'; e.style.cssText = `left:${t.x - 5}px;top:${t.y - 5}px;width:${t.w + 10}px;height:${t.h + 10}px`; if (t.ask) e.className = 'waits'; document.body.append(e); if (!t.ask) setTimeout(() => e.remove(), 1100); },
};
window.hear = (topic, value) => HEAR[topic]?.(value);
tell('ready');
