'use strict';
// What's on a pop-up. The Mac's pop-ups and the phone's chat both draw them with this.
const NS = 'http://www.w3.org/2000/svg', still = matchMedia('(prefers-reduced-motion: reduce)').matches;
const el = (tag, cls = '', text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined && text !== null) e.textContent = text; return e; };
const svg = (tag, at = {}, ...kids) => { const e = document.createElementNS(NS, tag); for (const k in at) e.setAttribute(k, at[k]); e.append(...kids); return e; };
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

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
