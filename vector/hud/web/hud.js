'use strict';
{
// Vector's screens. The same page is the app window and the web preview. What shows over your desktop is in popups.js.
// The Mac app calls hear(topic, value). This page answers with tell(what, value).
const $ = (q, el = document) => el.querySelector(q), all = (q, el = document) => [...el.querySelectorAll(q)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const bridge = window.webkit?.messageHandlers?.vector, body = document.body;
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;

let choices = {panels: true, name: '', use_name: true, sounds: true, calm: false, brain: 'auto', wake: false, nap: false, mail: true, big_read: true, brain_texts: true, at_login: true, speaker: 'mac', phone: false, phone_awake: true, texts: false, qwen: 'away', voice: 'bm_george', pace: 'normal', talk: 'right_option', corner: 'bottom_right', sample: false, blocked: []};
let alerts = {groups: [
    {id: 'family', name: 'Family', people: [], apps: 'any', do: {any: 'read'}},
    {id: 'friends', name: 'Close friends', people: [], apps: 'any', do: {any: 'name'}},
    {id: 'teachers', name: 'Teachers', people: [], apps: 'gmail', do: {any: 'read'}},
    {id: 'reminders', name: 'Reminders', fixed: true, do: {any: 'read'}},
    {id: 'others', name: 'Everyone else', fixed: true, do: {any: 'card'}}],
  situations: [{id: 'any', name: 'Any time'}]};
const live = {state: 'loading', brain: 'Qwen4', mode: null, keys: true, mic: true, claude: null, mac: null, turn: null, talks: [], did: [], memory: []};
const sample = () => !bridge || choices.sample;
const data = k => live[k] ?? (sample() ? SAMPLE[k] : null);
if (!bridge) for (const g of alerts.groups) if (g.people) g.people = [...SAMPLE.people[g.id]];

const phone = Math.min(innerWidth, innerHeight) < 600;
const holo = Hologram($('#holo'), {points: phone ? 6000 : 12000, floor: true, dust: phone ? 160 : 420, dpr: 2, solid: .55})
  || {at() {}, start() {}, stop() {}, once() {}, mouse: {}, beams: [], goal: {}};  // no WebGL: everything else still works
const pretend = bridge ? null : Pretend((t, v) => hear(t, v), () => choices, id => focus(id));
const tell = (what, value) => bridge ? bridge.postMessage(JSON.stringify({what, value})) : pretend.tell(what, value);
// ---- parts: grades, assignments, study and people. See vector/parts/README.md
const ORDER = ['grades', 'work', 'study', 'people', 'care'], onTab = {school: 'overview', people: 'people', care: 'care'};
const partsOn = page => ORDER.filter(n => PARTS[n]?.place === page);
const nav = {home: 'Home', chat: 'Chat', mind: 'Brain', school: 'School', ...(partsOn('people').length ? {people: 'People'} : {}), ...(partsOn('care').length ? {care: 'Care'} : {}), activity: 'Activity', workflow: 'Workflow', alerts: 'Alerts', controls: 'Controls'};
let screen = 'home', focused = null, booted = false;

// ---- time
const opened = Date.now(), clock = () => sample() ? new Date(SAMPLE.start.getTime() + Date.now() - opened) : new Date();
const starts = e => mins(e.at) + (e.day || 0) * 1440, stops = e => e.to ? mins(e.to) + (e.day || 0) * 1440 + (mins(e.to) < mins(e.at) ? 1440 : 0) : starts(e);
const mins = t => { const [h, m] = t.split(':'); return h * 60 + +m; }, minute = () => clock().getHours() * 60 + clock().getMinutes();
const pretty = m => `${(m / 60 | 0) % 12 || 12}:${String(m % 60).padStart(2, '0')} ${m % 1440 >= 720 ? 'PM' : 'AM'}`;
const greeting = () => { const h = clock().getHours(); return (h < 5 ? 'Still up' : h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening') + (choices.use_name && choices.name ? `, ${choices.name}` : '') + (h < 5 ? '?' : '.'); };

// ---- small drawings
const row = (a, b, cls = 'soft') => `<div class="row"><span>${esc(a)}</span><span class="${cls}">${esc(b)}</span></div>`;
const bar = (v, mark) => `<div class="bar"><i style="width:${+v}%"></i>${mark ? `<u style="left:${+mark}%"></u>` : ''}</div>`;
const dial = (v, label, warn) => `<div><svg viewBox="0 0 64 64" role="img" aria-label="${label} ${v} percent"><circle class="k" cx="32" cy="32" r="29.5" pathLength="60"/><circle class="t" cx="32" cy="32" r="23"/><circle class="g${warn ? ' w' : ''}" cx="32" cy="32" r="23" pathLength="100" stroke-dasharray="${v} 100" transform="rotate(-90 32 32)"/><text x="32" y="38">${v}</text></svg>${label}</div>`;
const span = left => left < 60 ? `${left}<small>min</small>` : `${left / 60 | 0}<small>h</small> ${left % 60}<small>min</small>`;
const spark = (v, warn) => { const lo = Math.min(...v), hi = Math.max(...v), at = v.map((y, i) => `${i / (v.length - 1) * 88 + 1},${20 - (y - lo) / (hi - lo || 1) * 17}`); return `<svg viewBox="0 0 92 23" width="92" height="23" role="img" aria-label="${warn ? 'Going down' : 'Going up'}"><polyline points="${at.join(' ')}" fill="none" stroke="var(--${warn ? 'warn' : 'ice'})" stroke-width="1.8"/><circle cx="${at.at(-1).split(',')[0]}" cy="${at.at(-1).split(',')[1]}" r="2.6" fill="var(--${warn ? 'warn' : 'ice'})"/></svg>`; };
const arcs = s => `<svg class="arcs" viewBox="0 0 262 196" role="img" aria-label="${esc(s.classes.map(c => `${c.name} ${c.grade}`).join(', '))}">${s.classes.slice(0, 5).map((c, i) => { const r = 92 - i * 16, ring = `cx="160" cy="98" r="${r}" pathLength="100" stroke-width="7" transform="rotate(-90 160 98)"`; return `<circle class="t" ${ring} stroke-dasharray="75 100"/><circle class="g${c.slipping ? ' w' : ''}" ${ring} stroke-dasharray="${c.grade * .75} 100"/><text class="lb" x="152" y="${98 - r + 5}">${esc(c.name)} <tspan font-weight="600">${c.grade.toFixed(1)}</tspan></text>`; }).join('')}<text x="160" y="103" text-anchor="middle" font-size="24" font-weight="200">${esc(s.gpa)}</text><text x="160" y="119" text-anchor="middle" font-size="13" style="fill:var(--soft)">GPA</text></svg>`;
const steps = list => `<ol class="steps">${list.length > 7 ? `<li class="did">${list.length - 6} earlier steps</li>` : ''}${(list.length > 7 ? list.slice(-6) : list).map(s => `<li class="${s.did ? 'did' : s.doing ? 'doing' : ''}">${esc(s.what)}<span>${esc(s.took || '')}</span></li>`).join('')}</ol>`;

// ---- panels
const PANELS = {
  setup: {title: 'Finish setting up', body: () => { const list = todo(); return list.slice(0, 2).map(p => `<div class="row" style="align-items:center"><span>${esc(p.title)}<br><span class="soft" style="font-size:14px">${esc(p.why)}</span></span><button ${p.toggle ? `data-toggle="${p.toggle}"` : `data-tell="${p.tell}" data-value="${esc(p.value)}"`}>${p.button}</button></div>`).join('') + `<div class="row"><span class="soft" style="font-size:14px">${list.length > 2 ? `${list.length - 2} more after ${list.length > 3 ? 'these' : 'this'}` : ''}</span><button class="slight" style="margin:0" data-later>Not now</button></div>`; }},
  today: {title: 'Today', big: true, empty: 'Your calendar, reminders and timers show up here once they’re connected.', body(d) {
    const t = minute(), list = d.filter(e => !e.all_day && starts(e) > t), next = list[0], all = d.filter(e => e.all_day && !e.day || e.late), extra = all.length ? `<div class="soft">${all.slice(0, 2).map(e => esc(e.what)).join(', ')}${all.length > 2 ? ` and ${all.length - 2} more` : ''}</div>` : '';
    if (!next) return `<p class="soft">Nothing left today, and tomorrow is clear.</p>${extra}`;
    const later = e => (e.day ? 'Tomorrow, ' : '') + pretty(mins(e.at));
    return `<div class="next"><div class="hero">${span(starts(next) - t)}</div><strong>${esc(next.what)}</strong><span class="soft">${later(next)}${next.to ? ` to ${pretty(mins(next.to))}` : ''}</span></div>` + list.slice(1, 4).map(e => row(e.what, later(e))).join('') + extra; }},
  school: {title: 'School', big: true, empty: 'Grades, due dates and what-if grades show up here once StudentVUE and Schoology are connected.', body: d => (d.classes.length ? arcs(d) : '') + `<div class="few">${d.classes.slice(0, 4).map(c => `<span>${esc(c.name)}</span><span class="${c.slipping ? 'warn' : ''}">${c.grade.toFixed(1)}</span>`).join('')}</div>` + d.due.map(e => `<div>${row(e.what, e.when, e.soon ? 'warn' : 'soft')}${e.done ? bar(e.done).replace('"bar"', '"bar due"') : ''}</div>`).join('')},
  job: {title: 'What Vector’s doing', big: true, empty: 'Ask something and each step shows up here as it happens.', body: d => { const c = data('claude'); return `<div><div style="font-size:19px;line-height:1.25">${esc(d.title)}</div><div class="soft">${esc(d.brain)}</div></div>${steps(d.steps)}` + (c?.left == null ? '' : `<div>${row('Claude limit', `${c.left}% left`, '')}${bar(c.left, 10)}</div>`); }},
  talks: {title: 'Conversation', empty: 'What you say, and what Vector says back, shows up here.', body: d => d.slice(-3).map(t => `<div><div class="soft">${esc(t.you)}</div><div>${esc(t.say)}</div></div>`).join('')},
  messages: {title: 'Messages', empty: 'Your latest texts show up here once Full Disk Access is on. They never leave this Mac.', body: d => d.map(m => `<div class="row"><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap"><b>${esc(m.who)}</b> ${esc(m.text)}</span><span class="soft">${esc(m.at)}</span></div>`).join('')},
  mac: {title: 'This Mac', empty: 'Checking…', body: d => `<div class="dials">${dial(d.memory, 'Memory', d.memory > 90)}${dial(d.cpu, 'CPU')}${dial(d.gpu, 'GPU')}${d.battery == null ? '' : dial(d.battery, 'Battery', d.battery < 15)}</div>`},
  music: {title: 'Music', body: d => `<div class="row"><span>${esc(d.title)}<br><span class="soft">${esc(d.by)}</span></span><span class="eq" style="width:58px">${Array.from({length: 9}, (_, i) => `<i style="animation-duration:${.5 + (i * 37 % 50) / 70}s"></i>`).join('')}</span></div>${bar(d.done)}`},
};
const off = () => (live.permissions || []).filter(p => !p.on);
// What's left to set up: permissions first, then school, then the name
const todo = () => [...off().map(p => ({title: p.title, why: p.why, button: 'Turn on', tell: 'permit', value: p.id})),
  ...(live.school_says && live.school_says.studentvue === 'Off' ? [{title: 'StudentVUE', why: 'For your grades, and what you need on the next test.', button: 'Connect', tell: 'connect', value: 'studentvue'}] : []),
  ...(live.school_says && live.school_says.schoology === 'Off' ? [{title: 'Schoology', why: 'For what’s due.', button: 'Connect', tell: 'connect', value: 'schoology'}] : []),
  ...(choices.wake ? [] : [{title: '“Hey Vector”', why: 'Talk without holding a key. The mic stays on.', button: 'Turn on', toggle: 'wake'}])];
const FRAME = '<svg class="fr" aria-hidden="true"><path class="a" pathLength="100"/><path class="b"/><path class="c"/><path class="d"/></svg>';
const shell = id => `<section class="panel${PANELS[id].big ? ' big' : ''}" id="p-${id}" aria-labelledby="h-${id}"><div class="bg"></div>${FRAME}<i class="pin"></i><header><h2 id="h-${id}">${PANELS[id].title}</h2><span class="meta"></span></header><div class="body"></div></section>`;
const plain = (title, html, cls = 'c12', meta = '') => `<section class="panel ${cls}"><div class="bg"></div><svg class="fr" aria-hidden="true"><path class="a" pathLength="100"/><path class="b"/><path class="c"/><path class="d"/></svg><header><h2>${title}</h2><span class="meta">${meta}</span></header><div class="body">${html}</div></section>`;
function fit() {  // in a short window panels get tighter, then the least important ones step aside
  for (const side of all('.side')) {
    const list = all('.panel', side); list.forEach(p => p.hidden = false); side.classList.remove('tight', 'tighter'); if (innerWidth <= 980) continue;
    const room = side.clientHeight, over = () => { const on = list.filter(p => !p.hidden); return on.reduce((n, p) => n + p.offsetHeight + 14, -14) > room; };
    for (const c of ['tight', 'tighter']) if (over()) side.classList.add(c); for (const id of ['music', 'messages', 'talks', 'mac', 'school']) { if (!over()) break; const p = list.find(p => p.id === `p-${id}`); if (p && list.filter(p => !p.hidden).length > 1) p.hidden = true; }
  }
}
function wanted() {
  const has = k => data(k) && (!Array.isArray(data(k)) || data(k).length);
  return [[...(bridge && booted && todo().length && !live.later ? ['setup'] : []), 'today', 'school'], ['job', has('messages') || !has('talks') ? 'messages' : 'talks', 'mac', ...(has('music') ? ['music'] : [])]];
}
function fill(id) {
  const p = $(`#p-${id}`); if (!p) return; const d = PANELS[id].empty || data(id) != null ? data(id) : {}, empty = d == null || Array.isArray(d) && !d.length;
  const html = empty && !(id === 'today' && d) ? `<div class="none"><p>${PANELS[id].empty}</p></div>` : PANELS[id].body(d); if (p.html !== html) $('.body', p).innerHTML = p.html = html;
}
function layout(show = true) {
  const [l, r] = wanted(), key = [l, r].join(); if (layout.key !== key) { layout.key = key; $('#left').innerHTML = l.map(shell).join(''); $('#right').innerHTML = r.map(shell).join(''); [...l, ...r].forEach(fill); all('#stage [data-name=home] .panel').forEach(p => sizes.observe(p)); if (show && booted) reveal($('[data-name=home]')); }
  else [...l, ...r].forEach(fill);
  fit();
}
// Side panels curve around the sphere like the inside of a visor. Everything else is a plain plate with two cut corners.
function frame(p) {
  const w = p.offsetWidth, h = p.offsetHeight, side = innerWidth > 980 && p.closest('.side'), bg = $('.bg', p), set = (k, d, style = '') => { const e = $(`.fr .${k}`, p); if (e) { e.setAttribute('d', d); e.style.stroke = style; } }; if (!w) return;
  if (!side) { const c = 16; bg.style.clipPath = ''; p.style.removeProperty('--in'); set('a', `M${c} .5H${w - .5}V${h - c}L${w - c} ${h - .5}H.5V${c}Z`); set('b', `M${c + 8} .5h34M${w - c - 8} ${h - .5}h-34`); set('c', ''); set('d', ''); return; }
  const left = side.id === 'left', H = side.clientHeight, top = p.offsetTop, mid = Math.max(H * .38, Math.min(H * .62, holo.goal.y - 74)), R = Math.max(560, H * 1.25), n = v => v.toFixed(1);
  const bulge = y => R - Math.sqrt(Math.max(0, R * R - (y - mid) ** 2)), most = Math.max(bulge(0), bulge(H)), x = y => left ? w - most + bulge(top + y) : most - bulge(top + y), out = left ? 1 : -1;
  const arc = (a, b) => `M${n(x(a))} ${n(a)}A${n(R)} ${n(R)} 0 0 ${left ? 0 : 1} ${n(x(b))} ${n(b)}`, inset = most - bulge(top + Math.max(0, Math.min(h, mid - top)));
  if (Math.abs(inset - (p.inset ?? -99)) > 1) p.style.setProperty('--in', `${n(p.inset = inset)}px`);
  bg.style.clipPath = `path("M${left ? 0 : w} 0L${arc(0, h).slice(1)}L${left ? 0 : w} ${h}Z")`;
  let ticks = ''; for (let y = 3; y < h - 2; y += 8) ticks += `M${n(x(y) + out * 6)} ${y}h${out * ((y - 3) % 40 ? 3 : 8)}`;
  set('a', arc(0, h)); set('b', arc(11, 43)); set('c', ticks); set('d', `M${n(x(0))} .5H${left ? 0 : w}M${n(x(h))} ${h - .5}H${n(x(h) - out * w * .5)}`, `url(#fade-${side.id})`);
  const pin = $('.pin', p); if (pin) pin.style.left = `${n(x(27) + out * 11)}px`;
}
const sizes = new ResizeObserver(list => { fit(); all('.panel').forEach(frame); list.forEach(e => frame(e.target)); wires(); });
function scramble(el) {
  if (still || choices.calm || !el || el.busy) return; const word = el.textContent, t0 = performance.now(), junk = '/\\|<>-+=*#01'; el.busy = true;
  (function go() { const k = (performance.now() - t0) / 420; if (k >= 1) { el.textContent = word; el.busy = false; return; } el.textContent = [...word].map((ch, i) => ch === ' ' || i / word.length < k ? ch : junk[Math.random() * junk.length | 0]).join(''); requestAnimationFrame(go); })();
}
function reveal(el, gap = 130) {
  const list = all('.panel', el), quick = still || choices.calm; list.forEach(p => { frame(p); p.classList.remove('on'); });
  list.forEach((p, i) => setTimeout(() => { p.classList.add('on'); scramble($('h2', p)); }, quick ? 0 : 30 + gap * i));
  $('#wires').classList.remove('on'); setTimeout(() => { wires(); $('#wires').classList.add('on'); }, quick ? 0 : 350);
}
function pins() { return screen === 'home' ? all('[data-name=home] .panel:not([hidden])').map(p => { const b = $('.pin', p).getBoundingClientRect(); return {id: p.id.slice(2), x: b.x + b.width / 2, y: b.y + b.height / 2}; }) : []; }
let strung = '';
function wires() {
  const {x, y, r} = holo.goal, far = r * 1.98, count = {}, home = screen === 'home' && innerWidth > 980 && r, list = home ? pins().filter(p => p.x) : [], key = list.map(p => p.id).join() + !!home, n = v => v.toFixed(1), svg = $('#wires');
  if (key !== strung) { strung = key; const aim = $('.aim', svg); svg.innerHTML = list.map(() => '<path pathLength="1"/><path class="go" pathLength="1"/><circle r="2.4"/>').join('') + (home ? '<path class="wing"/>' : ''); if (aim) svg.append(aim); }
  list.forEach((p, k) => {
    const s = p.x < x ? -1 : 1, i = count[s] = (count[s] ?? -1) + 1; let ex, ey, d;
    const at = Math.max(-1.05, Math.min(1.05, Math.atan2(p.y - y, Math.abs(p.x - x)))); ex = x + s * Math.cos(at) * far; ey = y + Math.sin(at) * far; const run = Math.abs(p.x - ex) - Math.abs(p.y - ey) * .6; d = run < 6 ? '' : `M${n(p.x)} ${n(p.y)}H${n(ex + s * Math.abs(p.y - ey) * .6)}L${n(ex)} ${n(ey)}`;
    const [a, go, end] = [k * 3, k * 3 + 1, k * 3 + 2].map(j => svg.children[j]); a.setAttribute('d', d); go.setAttribute('d', d); end.setAttribute('cx', ex); end.setAttribute('cy', ey); end.style.display = d ? '' : 'none';
  });
  const wing = $('.wing', svg); if (wing) { const from = r * 1.86, to = Math.min(r * 3.3, innerWidth / 2 - 60); wing.setAttribute('d', [-1, 1].map(s => `M${n(x + s * from)} ${n(y)}L${n(x + s * (from + 26))} ${n(y - 2.2)}L${n(x + s * to)} ${n(y)}L${n(x + s * (from + 26))} ${n(y + 2.2)}Z`).join('')); }
}
// The ring around the sphere is a clock face. It shows where you are now, how long until the next thing, and what comes after.
function clockface() {
  const {x, y, r} = holo.goal; if (!r) return; const big = r > 105, now = minute(), size = big ? 13 / r * 100 : 0;
  const at = (m, q) => { const a = m % 720 / 360 * Math.PI; return `${(Math.sin(a) * q).toFixed(2)} ${(-Math.cos(a) * q).toFixed(2)}`; }, arc = (a, b, q) => `M${at(a, q)}A${q} ${q} 0 ${b - a > 360 ? 1 : 0} 1 ${at(b, q)}`, xy = (m, q) => { const [a, b] = at(m, q).split(' '); return `x="${a}" y="${b}" dy=".36em"`; };
  const soon = (data('today') || []).filter(e => !e.all_day).map(e => ({...e, m: starts(e), end: Math.max(stops(e), starts(e) + 5)})).filter(e => e.end > now && e.m < now + 690), next = soon.find(e => e.m > now);
  let small = '', large = ''; for (let i = 0; i < 60; i++) i % 5 ? small += `M${at(i * 12, 160)}L${at(i * 12, 163)}` : large += `M${at(i * 12, 157)}L${at(i * 12, 164)}`;
  let out = `<path d="${small}" stroke="var(--ice)" stroke-opacity=".5" stroke-width=".7"/><path d="${large}" stroke="var(--ice)" stroke-width="1.3"/>`;
  if (next) out += `<path class="wait" d="${arc(now, next.m, 169)}" stroke-width="3.4" stroke-dasharray=".7 1.9"/>`;
  let last = -99; for (const e of soon) { out += `<path class="ev${e === next ? ' next' : ''}" d="${arc(Math.max(e.m, now), e.end, 169)}" stroke-width="4.6"/>`; if (big && e.m > now && e.m - last > 40) { out += `<text ${xy(e.m, 186)} style="fill:var(--hot)">${pretty(e.m).replace(/ .M/, '')}</text>`; last = e.m; } }
  if (big) for (const h of [12, 3, 6, 9]) if (!soon.some(e => Math.abs((e.m - h * 60) % 720) < 25 || Math.abs((e.m - h * 60) % 720) > 695)) out += `<text ${xy(h * 60, 149)}>${h}</text>`;
  out += `<path class="now" d="M${at(now, 164)}L${at(now - 5, 177)}L${at(now + 5, 177)}Z"/>`;
  const svg = $('#dial'); if (svg.drawn !== out + big) { svg.drawn = out + big; if (!svg.firstChild) svg.innerHTML = '<g></g>'; svg.firstChild.innerHTML = out; svg.setAttribute('aria-label', next ? `Next: ${next.what} at ${pretty(next.m)}` : 'Nothing left today'); }
  Object.assign(svg.firstChild.style, {transform: `translate(${x}px,${y}px) scale(${r / 100})`, opacity: booted ? 1 : 0}); svg.style.setProperty('--t', `${size}px`);
}
function focus(id) { focused = $(`#p-${id}`) ? id : null; body.classList.toggle('focusing', !!focused); all('.side .panel').forEach(p => p.classList.toggle('busy', p.id === `p-${focused}`)); }
const ABOUT = [['school', /grade|class|homework|assignment|test\b|quiz|essay|\bdue\b|study/i], ['today', /today|tonight|schedule|calendar|remind|tomorrow|next\b|busy|when\b/i], ['messages', /text|message|e-?mail|inbox/i], ['mac', /battery|memory|cpu|storage/i], ['music', /music|song|playlist|spotify|playing/i]];
const about = text => ABOUT.find(([id, words]) => words.test(text) && data(id) != null && $(`#p-${id}`))?.[0];

// ---- the sphere
function place(jump) {
  const box = $('.screen:not([hidden]) .corebox')?.getBoundingClientRect(); if (!box || !box.width) return;
  const r = Math.min(box.width / (innerWidth > 980 ? 3.7 : 4), box.height / 3.62), x = box.x + box.width / 2, y = box.y + box.height / 2;
  holo.at(x, y, r, jump); Object.assign($('#core').style, {left: `${x - r * 1.15}px`, top: `${y - r * 1.15}px`, width: `${r * 2.3}px`, height: `${r * 2.3}px`}); wires(); clockface();
}
let mx = 0, my = 0, tx = 0, ty = 0;
addEventListener('pointermove', e => { if (still || choices.calm || e.pointerType === 'touch') return; tx = e.clientX / innerWidth * 2 - 1; ty = e.clientY / innerHeight * 2 - 1; holo.mouse = {x: tx, y: ty}; });
if (bridge) { addEventListener('blur', () => { holo.fps = 20; }); addEventListener('focus', () => { holo.fps = 60; }); }  // behind another window, it can take it easy
(function loop() {
  requestAnimationFrame(loop);
  if (Math.abs(tx - mx) + Math.abs(ty - my) > .004) { mx += (tx - mx) * .07; my += (ty - my) * .07; body.style.setProperty('--mx', mx.toFixed(3)); body.style.setProperty('--my', my.toFixed(3)); if (screen === 'home') wires(); }
  if (loop.n = (loop.n | 0) + 1, loop.n % 3) return;
  const talking = /thinking|speaking|working/.test(live.state), old = new Map(holo.beams.map(b => [b.id, b.on]));
  holo.beams = innerWidth > 980 ? pins().map(p => { const goal = p.id === focused ? 1 : p.id === 'job' && (talking || sample()) ? .5 : talking ? .22 : 0, on = old.get(p.id) || 0; return {...p, on: on + (goal - on) * .14}; }) : [];
})();

// ---- words
// Words light up as they're said. `secs` is how long the voice takes to say them.
function speak(text, you, secs) {
  const each = secs ? secs / (text.length + 1) : Math.min(.03, .7 / (text?.length || 1)); let gone = 0;
  const html = still || !text ? esc(text) : text.split(' ').map(x => { const at = gone * each; gone += x.length + 1; return `<i style="animation-delay:${at.toFixed(2)}s">${esc(x)} </i>`; }).join('');
  all('.words').forEach(w => { if (you !== undefined) $('.you', w).textContent = you; $('.say', w).innerHTML = html; });
}
function rest() { if (live.state === 'idle' && (!live.note || /^(Ready|Waking up)$/.test(live.note))) speak(greeting(), ''); }

// ---- the top of the screen
function top() {
  const t = clock(); $('#clock').textContent = t.toLocaleTimeString('en-US', {hour: 'numeric', minute: '2-digit'}); $('#date').textContent = t.toLocaleDateString('en-US', {weekday: 'long', month: 'long', day: 'numeric'});
  const dot = (label, cls = '') => `<span class="${cls}">${label}</span>`;
  const phone = live.phone, calls = live.call ? dot('On a call') : phone?.call ? dot('On a call with your phone') : phone?.here ? dot('Phone connected') : '';
  $('#status').innerHTML = calls + (sample() ? dot('Sample day', 'warn') : '') + (choices.qwen === 'away' ? ((live.free || (bridge ? {} : SAMPLE.free)).on && !live.free?.says ? dot('Free model ready') : '') : dot(bridge && !ready.brain ? `Waking up ${esc(live.brain)}` : `${esc(live.brain)} ready`, bridge && !ready.brain ? 'off' : '')) + dot(!bridge ? 'Claude ready' : !live.claude ? 'Waking up Claude' : !live.claude.on ? 'Claude not signed in' : live.claude.resting ? `Claude resting until ${esc(live.claude.until)}` : 'Claude ready', !bridge || live.claude?.on && !live.claude.resting ? '' : 'off');
  clockface();
}

// ---- the other screens
const aside = (title, text, extra = '') => `<div class="aside"><div class="corebox"></div><h1>${title}</h1><p class="soft">${text}</p>${extra}<div class="words" aria-live="polite"><p class="you"></p><p class="say"></p></div></div>`;
const RUNGS = ['A free model', 'Opus 5.6, medium', 'Opus 5.6, high', 'Opus 5.6, max'];
const NODES = {you: [80, 200, 'You ask', 'Talk key or sphere'], ears: [235, 200, 'It hears you', 'On this Mac'], pick: [400, 200, 'Picks a brain', 'A step up, always'], qwen: [600, 74, 'A free model', 'Really easy things'], claude: [600, 318, 'Claude', 'Everything else'], safe: [785, 200, 'Safety check', 'Risky? Asks you'], hands: [940, 200, 'Does it', 'Apps, web, plug-ins'], out: [1100, 200, 'Tells you', 'Voice and panels'], inbox: [80, 430, 'A text comes in', 'Or Gmail, a reminder'], list: [400, 430, 'Your alert list', 'Who matters']};
const EDGES = {'you-ears': 'M108 200H207', 'ears-pick': 'M263 200H372', 'pick-qwen': 'M428 200C505 200 495 74 572 74', 'pick-claude': 'M428 200C505 200 495 318 572 318', 'qwen-safe': 'M628 74C705 74 690 200 757 200', 'claude-safe': 'M628 318C705 318 690 200 757 200', 'safe-hands': 'M813 200H912', 'hands-out': 'M968 200H1072', 'qwen-out': 'M628 74H1060Q1100 74 1100 114V172', 'claude-out': 'M628 318H1130Q1172 318 1172 276V242Q1172 200 1128 200', 'inbox-list': 'M108 430H372', 'list-out': 'M428 430H1150Q1192 430 1192 388V242Q1192 200 1128 200'};
const WORKS = ['you', 'ears', 'pick', 'qwen', 'claude', 'safe', 'hands', 'out', 'list'];
const TRIES = [
  {ask: 'What’s the capital of Peru?', path: 'you ears pick qwen out', need: 0, pick: 0, log: ['You hold the talk key and ask.', 'Your voice becomes text on this Mac.', 'That’s really easy, so a free model can take it.', 'It never hears anything about you, only the question.', '“Lima.”']},
  {ask: 'Explain this chem problem', path: 'you ears pick claude out', need: 0, pick: 1, log: ['You hold the talk key and ask.', 'Your voice becomes text on this Mac.', 'It’s a bit harder, so it goes to Claude.', 'Opus 5.6 on medium works through it.', 'Vector explains it out loud and shows the steps.']},
  {ask: 'Make a chapter 9 study guide', path: 'you ears pick claude safe hands out', need: 1, pick: 2, log: ['You hold the talk key and ask.', 'Your voice becomes text on this Mac.', 'Medium would do, so Vector picks high.', 'Claude reads your notes and writes the guide. Vector talks you through it.', 'Making a new doc is safe, so there’s no need to ask.', 'It saves the guide to your Google Docs.', '“Your study guide is ready.”']},
  {ask: 'Email my teacher about the lab', path: 'you ears pick claude safe hands out', need: 0, pick: 1, log: ['You hold the talk key and ask.', 'Your voice becomes text on this Mac.', 'Writing to a teacher matters, so it goes to Claude.', 'Claude drafts the email.', 'Sending is risky, so Vector reads it to you and waits for a yes.', 'You say yes, and it sends from your Gmail.', '“Sent to Ms. Rivera.”']},
  {ask: 'Submit my essay', path: 'you ears pick qwen safe', need: 0, pick: 0, halt: true, log: ['You hold the talk key and ask.', 'Your voice becomes text on this Mac.', 'Opening a page is really easy.', 'Vector finds the assignment page.', 'It stops here. You always press Submit yourself.']},
  {ask: 'Mom texts you', path: 'inbox list out', log: ['A text arrives. It’s read on this Mac and never sent to Claude.', 'Mom is in Family, so your list says to read it out loud.', '“Mom says, dinner at seven?”']},
  {ask: 'Claude drops under 10%', path: 'you ears pick qwen out', need: 1, pick: 0, log: ['You ask for something hard.', 'Your voice becomes text on this Mac.', 'Less than 10% of your Claude limit is left.', 'The best free model takes over until the limit resets.', '“Claude is nearly used up. I’ll use GLM for now.”']}];
const DO = {read: 'Read it out loud', name: 'Say who it’s from', card: 'Show a silent card', ignore: 'Ignore it'}, APPS = {any: 'Any app', texts: 'Texts only', gmail: 'Gmail only'}, DAYS = ['S', 'M', 'T', 'W', 'T', 'F', 'S'], DAYNAMES = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const pickOne = (id, options, now, extra = '') => `<select id="${id}" ${extra}>${Object.entries(options).map(([k, v]) => `<option value="${esc(k)}"${k === now ? ' selected' : ''}>${esc(v)}</option>`).join('')}</select>`;
const toggle = (key, label) => `<button class="switch" role="switch" data-toggle="${key}" aria-checked="${!!choices[key]}" aria-label="${label}"></button>`;

const CONNECTIONS = [['Qwen4', 'Reads and checks its own work on this Mac, while you’re away', ''], ['Claude', 'Everything else, picked a step above what it needs', ''], ['Your Mac', 'Apps, files, the window in front, calendar and reminders', ''], ['StudentVUE and Schoology', 'Grades and due dates, on the School page', ''], ['Gmail, Google Drive, Docs, Sheets and Slides', 'Through your Claude account', ''], ['Messages and WhatsApp', 'Read on this Mac. Claude only gets notes about them, if you allow it', ''], ['Spotify', 'Play, pause, skip and what’s playing', ''], ['Vector’s own browser', 'A separate Chrome that works out of sight. Open it to sign in to a site yourself.', '']];
const SAFETY = [['Never, even if you ask', 'Passwords and banking. Deleting for good. Submitting schoolwork.'], ['Asks you first', 'Sending, deleting, buying and changing accounts.'], ['Claude never sees', 'The texts themselves, passwords, or any app you block.'], ['Stops everything', bridge ? 'Control Escape, the Stop button, or saying “stop”.' : 'The Stop button, or saying “stop”.']];

const links = () => [['studentvue', 'StudentVUE', 'Grades. You type your login once into a Mac box, and it goes straight to your Keychain. No AI ever sees it.'], ['schoology', 'Schoology', 'Due dates, from the private calendar link on Schoology’s calendar page. No password needed.']].map(([id, name, about]) => { const says = live.school_says?.[id] || 'Off', on = says === 'On'; return plain(name, `<p class="soft">${about}</p>${on || says === 'Off' ? '' : `<p class="warn">${esc(says)}</p>`}<button data-tell="${on ? 'disconnect' : 'connect'}" data-value="${id}">${on ? 'Disconnect' : 'Connect'}</button>`, 'c6', on ? 'Connected' : ''); }).join('');

// What-if grades. The same sums as hands/school.py, so the slider and what Vector says always agree.
const guess = {at: null, kind: null, worth: 100, score: 92}, LETTERS = [[90, 'an A'], [80, 'a B'], [70, 'a C'], [60, 'a D']], letter = g => (LETTERS.find(([n]) => g >= n - 1e-9) || [0, 'an F'])[1];
function gradeLine(c, k, worth) {
  const mine = c.kinds[k], counted = c.kinds.filter(x => x.possible > 0 || x === mine), total = counted.reduce((a, x) => a + x.weight, 0), rest = counted.filter(x => x !== mine).reduce((a, x) => a + x.weight * x.got / x.possible, 0) / total, share = mine.weight / total / (mine.possible + worth);
  return {start: 100 * (rest + share * mine.got), each: share * worth, base: 100 * c.kinds.filter(x => x.possible > 0).reduce((a, x) => a + x.weight * x.got / x.possible, 0) / c.kinds.filter(x => x.possible > 0).reduce((a, x) => a + x.weight, 0)};
}
const lowest = (l, goal) => Math.ceil((goal - l.start) / l.each - 1e-9);
const picked = () => { const s = data('school'), i = s?.tests?.[guess.at] ? +guess.at : s?.test, c = s?.tests?.[i]; return c && {i, c, k: c.kinds[guess.kind] ? +guess.kind : c.kind}; };
function whatIf() {
  const p = picked(); if (!p) return '<p class="soft">This works once a class has some scores in it.</p>'; const {i, c, k} = p, worth = guess.worth, l = gradeLine(c, k, worth);
  const reach = goal => { const n = lowest(l, goal), pts = Math.ceil(n * worth / 100 - 1e-9); return n <= 0 ? 'Any score does it' : n > 100 ? 'More than one score can do' : `${pts} of ${worth}${worth === 100 ? '' : `, or ${n}%`}`; }, now = LETTERS.findIndex(([n]) => c.now >= n), rows = [now ? LETTERS[(now < 0 ? 4 : now) - 1] : null, now >= 0 ? LETTERS[now] : null].filter(Boolean);
  return `<div class="when"><label>Class${pickOne('ifclass', Object.fromEntries(data('school').tests.map((x, n) => [n, x.name])), String(i), 'data-if="at"')}</label>${c.kinds.length > 1 ? `<label>Counts as${pickOne('ifkind', Object.fromEntries(c.kinds.map((x, n) => [n, x.name])), String(k), 'data-if="kind"')}</label>` : ''}<label>Out of<input id="ifworth" type="text" inputmode="numeric" data-if="worth" value="${worth}" style="width:74px"></label></div>
    <label for="score">Your next score: <b id="scoreword"></b> out of ${worth}</label><input type="range" id="score" min="0" max="${worth}" value="${Math.min(guess.score, worth)}"><div class="row"><span class="big1" id="result"></span><span class="soft">Now ${c.now}%</span></div><p id="verdict"></p>
    ${rows.map(([n, name]) => row(c.now >= n ? `To keep ${name}` : `To get ${name}`, reach(n), '')).join('')}${Math.abs(l.base - c.now) > .3 ? `<p class="soft" style="font-size:14px">Your school shows ${c.now}%, but the scores it lists make ${l.base.toFixed(1)}%. It may drop or curve some.</p>` : ''}`;
}

const partData = name => live.parts?.[name] ?? (sample() ? PARTS[name]?.sample : null);
const partUi = name => ({esc, plain, row, pickOne, toggle, bridge, sample, tell: (what, value) => tell('part', {name, what, value}), redraw: () => redrawPart(name)});
const tabs = page => { const list = partsOn(page); return list.length < 2 && page !== 'school' ? '' : `<div class="tabs" role="group" aria-label="Pages">${[...(page === 'school' ? [['overview', 'Overview']] : []), ...list.map(n => [n, PARTS[n].title])].map(([n, title]) => `<button data-tab="${n}" aria-pressed="${onTab[page] === n}">${esc(title)}</button>`).join('')}</div>`; };
function partHtml(name) {
  const d = partData(name), p = PARTS[name]; let inside;
  try { inside = d ? p.draw(d, partUi(name)) : p.empty?.(partUi(name)) ?? plain(esc(p.title), '<div class="none"><p>Nothing here yet.</p></div>'); } catch (e) { console.error(name, e); inside = plain(esc(p.title), '<div class="none"><p>This page hit a problem. The rest of Vector still works.</p></div>'); }
  return `<div class="cols part part-${name}" data-part="${name}">${inside}</div>`;
}
function partReady(name) { if (!PARTS[name]) return; const box = $(`.part-${name}`), d = partData(name); if (box && d) try { PARTS[name].after?.(box, d, partUi(name)); } catch (e) { console.error(name, e); } }
// Draws it again without losing your place, what you were typing, or the scroll
function redrawPart(name) {
  const box = $(`.part-${name}`); if (!box) return; const on = document.activeElement, id = box.contains(on) ? on.id : '', spot = id ? [on.selectionStart, on.selectionEnd, on.value] : null, main = box.closest('.main'), at = main?.scrollTop;
  box.outerHTML = partHtml(name); const fresh = $(`.part-${name}`); all('.panel', fresh).forEach(p => { sizes.observe(p); frame(p); p.classList.add('on'); }); if (main) main.scrollTop = at; const field = id && document.getElementById(id);
  if (field) { field.focus(); if (spot && 'value' in field) { if (field.type === 'text' || field.tagName === 'TEXTAREA') field.value = spot[2]; try { field.setSelectionRange(spot[0], spot[1]); } catch {} } } partReady(name);
}
document.addEventListener('click', e => {
  const t = e.target.closest('[data-tab]'); if (t && onTab[screen] !== undefined) { onTab[screen] = t.dataset.tab; redraw(screen); return; }
  const b = e.target.closest('[data-do]'), box = b?.closest('[data-part]'); if (!box || b.disabled) return; const name = box.dataset.part, {do: what, value} = b.dataset;
  if (PARTS[name].press?.(what, value, partData(name), partUi(name), b) !== true) tell('part', {name, what, value: value ?? null});
});
for (const kind of ['input', 'change']) document.addEventListener(kind, e => { const box = e.target.closest?.('[data-part]'); if (box && 'in' in e.target.dataset) PARTS[box.dataset.part].input?.(e.target, partData(box.dataset.part), partUi(box.dataset.part), kind); });
document.addEventListener('submit', e => { const box = e.target.closest('[data-part]'); if (!box || !e.target.dataset.do) return; e.preventDefault(); const value = Object.fromEntries(new FormData(e.target)), name = box.dataset.part; if (PARTS[name].press?.(e.target.dataset.do, value, partData(name), partUi(name), e.target) !== true) tell('part', {name, what: e.target.dataset.do, value}); });
document.addEventListener('keydown', e => { const n = onTab[screen]; if (PARTS[n]?.key && !e.metaKey && !e.ctrlKey && !e.altKey && !/INPUT|TEXTAREA|SELECT/.test(e.target.tagName) && PARTS[n].key(e.key, partData(n), partUi(n)) === true) { e.preventDefault(); e.stopImmediatePropagation(); } }, true);

const SCREENS = {
  care: () => aside('Care', 'What Vector changed, how well it did, and what it has learned.', tabs('care')) + `<div class="main">${partHtml(onTab.care)}</div>`,
  people: () => aside('People', 'Who’s waiting for you, what you owe, and who you’re writing to.', tabs('people')) + `<div class="main">${partHtml(onTab.people)}</div>`,
  school() {
    if (PARTS[onTab.school]) return aside('School', '', tabs('school')) + `<div class="main">${partHtml(onTab.school)}</div>`;
    const s = data('school'); if (!s) return aside('School', 'Grades, due dates and what-if grades.', tabs('school')) + `<div class="main"><div class="cols">${links()}${plain('What you’ll get', '<div class="none"><p>Your grades and how they’re moving, what’s due, and the exact score you need on the next test. Vector only reads. It can’t hand anything in.</p><button data-toggle="sample">See it with sample data</button></div>', 'c12')}</div></div>`;
    return aside('School', `${s.due.length ? `${s.due.filter(d => d.soon).length || 'Nothing'} due by tomorrow.` : ''} ${s.classes.length ? `GPA ${esc(s.gpa)}.` : ''}`, tabs('school')) + `<div class="main"><div class="cols">
      ${plain('Grades', `<div class="scroll"><table style="min-width:440px"><thead><tr><th>Class</th><th>Grade</th><th>Lately</th><th>Last score</th></tr></thead><tbody>${s.classes.length ? '' : '<tr><td colspan="4" class="soft">Connect StudentVUE below to see your grades.</td></tr>'}${s.classes.map(c => `<tr${(s.tests || []).some(x => x.name === c.name) ? ` data-class="${esc(c.name)}" title="Try a what-if in ${esc(c.name)}"` : ''}><th scope="row">${esc(c.name)}</th><td class="${c.slipping ? 'warn' : ''}" style="font-size:21px;font-weight:300">${c.grade.toFixed(1)}</td><td>${spark(c.trend, c.slipping)}</td><td class="soft">${esc(c.last)}</td></tr>`).join('')}</tbody></table></div>`, 'big c7', live.school ? '' : 'Sample')}
      ${plain('What if', whatIf(), 'big c5')}
      ${plain('This week', `<div class="scroll"><div style="display:grid;grid-template-columns:repeat(5,minmax(92px,1fr));gap:12px;min-width:510px;font-size:14px">${s.week.map(([day, ...list], i) => `<div style="border-top:2px solid ${i ? 'var(--line)' : 'var(--ice)'};padding-top:8px;display:flex;flex-direction:column;gap:7px"><b>${esc(day)}</b>${list.map(x => `<div class="${x[0] === '!' ? 'warn' : ''}">${esc(x.replace('!', ''))}</div>`).join('')}</div>`).join('')}</div></div>`, 'c7')}
      ${plain('What Vector noticed', s.noticed.map(n => `<div>${esc(n[0])}<br><span class="soft">${esc(n[1])}</span></div>`).join(''), 'c5')}
      ${bridge && live.school ? links() : ''}</div></div>`; },
  activity() {
    const talks = [...(live.talks.length || !sample() ? live.talks : SAMPLE.talks)].reverse(), did = [...(live.did.length || !sample() ? live.did : SAMPLE.did)].reverse(), facts = live.memory.length || !sample() ? live.memory : SAMPLE.memory;
    const when = d => typeof d.at === 'number' ? pretty(new Date(d.at * 1000).getHours() * 60 + new Date(d.at * 1000).getMinutes()) : d.at, given = d => Object.values(d.with || {}).slice(0, 2).join(', '), name = d => { const s = d.what.replace(/_/g, ' '); return s[0].toUpperCase() + s.slice(1); };
    return aside('Activity', 'What was said, what Vector did, and what it remembers. All of it stays on this Mac.') + `<div class="main"><div class="cols">
      ${plain('Conversation', talks.length ? talks.map(t => `<div class="talk"><div class="row"><span class="soft">${esc(t.you)}</span><span class="soft" style="font-size:14px">${esc(t.at)}</span></div><div>${esc(t.say)}</div>${t.brain ? `<div class="by">${esc(t.brain)}</div>` : ''}</div>`).join('') : '<p class="soft">Nothing yet. It’s cleared each time you close Vector.</p>', 'big c7')}
      <div class="c5" style="display:flex;flex-direction:column;gap:18px">
      ${live.jobs?.length ? plain('In the background', [...live.jobs].reverse().map(j => `<div class="row" style="align-items:center"><span>${esc(j.title)}<br><span class="soft" style="font-size:14px">${esc(j.how === 'going' ? j.steps.at(-1) || 'Starting' : j.says || {done: 'Done', stopped: 'Stopped', failed: 'It ran into a problem'}[j.how])}</span></span>${j.how === 'going' ? `<button data-tell="stop_job" data-value="${j.id}">Stop</button>` : `<span class="${j.how === 'failed' ? 'warn' : 'soft'}" style="font-size:14px">${j.how === 'done' ? 'Done' : ''}</span>`}</div>`).join('')) : ''}
      ${plain('Done on your Mac', (did.length ? did.slice(0, 12).map(d => `<div class="row"><span>${esc(name(d))}<br><span class="soft" style="font-size:14px">${esc(given(d))}</span></span><span class="${d.how === 'done' ? 'soft' : 'warn'}" style="font-size:14px">${d.how === 'done' ? esc(when(d)) : esc(d.how)}</span></div>`).join('') + '<button data-tell="undo">Undo the last file change</button>' : '<p class="soft">Nothing yet. Every app, page and file it touches is listed here.</p>'), '')}
      ${plain('What Vector remembers', (facts.length ? facts.map(f => `<div class="row"><span>${esc(f)}</span><button class="slight" style="margin:0" data-tell="forget" data-value="${esc(f)}">Forget</button></div>`).join('') : '<p class="soft">Nothing yet. Say “remember that…” and it will.</p>') + '<button data-tell="open_memory">Open as a note</button>', '')}</div></div></div>`; },
  workflow: () => aside('How it works', 'Pick something, and watch where it goes.') + `<div class="main"><div class="cols">
      ${plain('One request, start to finish', `<div class="chips">${TRIES.map((t, i) => `<button data-try="${i}" aria-pressed="false">${t.ask}</button>`).join('')}</div>
        <div class="scroll"><svg id="flow" viewBox="0 0 1210 520" role="img" aria-label="You ask, Vector hears you and picks Qwen4 or Claude, checks that it is safe, does it, then tells you. Texts go through your alert list instead.">${Object.entries(EDGES).map(([k, d]) => `<path class="e" id="e-${k}" d="${d}"/>`).join('')}${Object.entries(NODES).map(([k, [x, y, a, b]]) => `<g class="n${WORKS.includes(k) ? '' : ' later'}" id="n-${k}"><circle class="o" cx="${x}" cy="${y}" r="36"/><circle cx="${x}" cy="${y}" r="27"/><circle class="d" cx="${x}" cy="${y}" r="7"/><text x="${x}" y="${y + 58}">${a}</text><text class="s" x="${x}" y="${y + 77}">${b}</text></g>`).join('')}<circle class="p" r="6" opacity="0"/></svg></div>
        <p class="soft">Solid rings work today. Dashed rings are still to build.</p>`, 'big c12')}
      ${plain('Step by step', '<ol class="steps" id="log"><li>Pick something above.</li></ol>', 'c7')}
      ${plain('Which brain it picks', `<div class="rungs">${RUNGS.map((r, i) => `<div data-rung="${i}">${r}</div>`).join('')}</div><p id="why" class="soft">Vector works out what a job needs, then goes one step higher.</p>`, 'c5')}
      ${plain('Your rules', [['Really easy things', 'A free model online'], ['Everything else', 'Claude, from Opus 5.6 medium up'], ['Under 10% of your Claude limit', 'The best free model takes over and tells you'], ['While you’re away', 'Qwen4 reads, marks its answers and looks for ideas'], ['Long jobs', 'Vector talks you through them'], ['Finished work', 'Saved to Google Docs'], ['Passwords, banking, permanent deletes, submitting schoolwork', 'Never']].map(r => row(...r)).join(''), 'c12')}</div></div>`,
  alerts: () => aside('Alerts', 'Who can interrupt you, and what Vector does about it. Names stay on this Mac.', bridge ? '<p class="soft">Reminders and timers work now. Texts start once Full Disk Access is on, under Controls.</p>' : '<p class="soft">These names are samples.</p>') + `<div class="main"><div class="cols">
      ${plain('Who matters, and what to do', `<div class="scroll"><table class="rules" style="min-width:${520 + alerts.situations.length * 150}px"><thead><tr><th>Group</th><th>People</th>${alerts.situations.map(s => `<th>${esc(s.name)}${s.from ? `<br><span class="soft">${pretty(mins(s.from))} to ${pretty(mins(s.to))}</span>` : ''}</th>`).join('')}</tr></thead><tbody>${alerts.groups.map((g, i) => `<tr><th scope="row">${esc(g.name)}${g.fixed ? '' : `<br><button data-act="drop-group" data-i="${i}" class="slight" aria-label="Remove ${esc(g.name)}">Remove</button>`}</th><td>${g.fixed ? `<span class="soft" style="display:block;padding-top:12px">${g.id === 'reminders' ? 'From your reminders and timers' : 'Anyone not listed above'}</span>` : `<div class="people">${g.people.map((p, k) => `<button data-act="drop-person" data-i="${i}" data-k="${k}" aria-label="Remove ${esc(p)}">${esc(p)} ×</button>`).join('')}<input id="add-${esc(g.id)}" data-act="person" data-i="${i}" placeholder="Add a name" aria-label="Add a name to ${esc(g.name)}"></div><div style="margin-top:8px;max-width:170px">${pickOne(`apps-${esc(g.id)}`, APPS, g.apps, `data-act="apps" data-i="${i}" aria-label="Which apps for ${esc(g.name)}"`)}</div>`}</td>${alerts.situations.map(s => `<td>${pickOne(`do-${esc(g.id)}-${esc(s.id)}`, DO, g.do[s.id] || g.do.any, `data-act="do" data-i="${i}" data-s="${esc(s.id)}" aria-label="${esc(g.name)}, ${esc(s.name)}"`)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
        <form data-form="group" class="chips"><input id="newgroup" placeholder="New group, like Cousins" aria-label="New group"><button>Add group</button></form>`, 'big c12')}
      ${plain('Situations', `<p class="soft">Give your list different rules at certain times, like during class or late at night.</p>${alerts.situations.filter(s => s.id !== 'any').map(s => `<div class="row" style="align-items:center"><span>${esc(s.name)}<br><span class="soft">${s.days.map(d => DAYNAMES[d].slice(0, 3)).join(', ')}, ${pretty(mins(s.from))} to ${pretty(mins(s.to))}</span></span><button data-act="drop-situation" data-s="${esc(s.id)}">Remove</button></div>`).join('')}
        <form data-form="situation" class="when"><label>Name<input id="sitname" placeholder="In class" style="width:150px"></label><label>From<input type="time" id="sitfrom" value="08:00"></label><label>To<input type="time" id="sitto" value="15:00"></label><div class="days" role="group" aria-label="Days">${DAYS.map((d, i) => `<button type="button" data-day="${i}" aria-pressed="${i > 0 && i < 6}" aria-label="${DAYNAMES[i]}">${d}</button>`).join('')}</div><button>Add situation</button></form>`, 'c7')}
      ${plain('Try it', `<form data-form="try" class="when"><label>From${pickOne('trywho', Object.fromEntries([...alerts.groups.flatMap(g => (g.people || []).map(p => [p, p])), ['Reminder', 'A reminder'], ['Someone else', 'Someone else']]), null)}</label><label>In${pickOne('tryapp', {Messages: 'Messages', WhatsApp: 'WhatsApp', Instagram: 'Instagram', Gmail: 'Gmail'}, 'Messages')}</label><label style="flex:1 1 100%">Message<input id="trytext" value="Dinner at 7?"></label><button>Send a test</button></form><p id="tried" class="soft" aria-live="polite"></p>`, 'c5')}
      ${plain('Routines', `<p class="soft">Things Vector does on its own at set times. Each one is just something you could have said.</p>${(live.routines ?? (sample() ? SAMPLE.routines : [])).map(r => `<div class="row" style="align-items:center"><span>${esc(r.what)}<br><span class="soft">${r.days.length === 7 ? 'Every day' : r.days.join() === '1,2,3,4,5' ? 'Every weekday' : r.days.map(d => DAYNAMES[d]).join(', ')} at ${pretty(mins(r.at))}</span></span><button data-tell="drop_routine" data-value="${esc(r.id)}">Remove</button></div>`).join('')}
        <form data-form="routine" class="chips"><input id="newroutine" placeholder="Every weekday at 7, give me my briefing" aria-label="New routine" style="flex:1;min-width:240px"><button>Add</button></form>`, 'c12')}</div></div>`,
  controls: () => {
    const line = (a, b, c) => `<div class="line"><div>${a}<p>${b}</p></div><div class="do">${c}</div></div>`, c = live.claude, limit = c?.left == null ? '' : `<div>${row(`Claude limit, ${c.window === 'five_hour' ? 'these 5 hours' : 'this week'}`, `${c.left}% left`, '')}<div style="margin:9px 0">${bar(c.left, 10)}</div><p class="soft" style="font-size:14px">Resets ${esc(c.until)}. Below 10%, a free model takes over and Vector tells you.</p></div>`, column = (span, ...list) => `<div class="${span} column">${list.join('')}</div>`;
    return aside('Controls', 'Changes are saved right away.') + `<div class="main"><div class="cols">${column('c7',
      plain('On your screen',
        line('Pop-ups on your screen', 'They fade in from the orb with what you asked about. Drag one to move it, flick it to throw it away, or say “keep that up” or “clear the screen”.', toggle('panels', 'Pop-ups on your screen')) +
        line('Orb', 'It’s always there. Choose its corner.', pickOne('corner', {bottom_right: 'Bottom right', bottom_left: 'Bottom left', top_right: 'Top right', top_left: 'Top left'}, choices.corner, 'data-choice="corner" aria-label="Orb corner"')) +
        line('Calmer motion', 'Turns off the depth effect, the text effect and the moving edges.', toggle('calm', 'Calmer motion')) +
        (bridge ? line('Sample data', 'Fills every panel with a made-up school day, so you can see the finished look.', toggle('sample', 'Sample data')) : ''), 'big'),
      plain('Connections', CONNECTIONS.map(([a, b, c]) => [a, b, c || (!bridge ? '' : a.startsWith('Messages') && off().some(p => p.id === 'files') ? 'Needs Full Disk Access' : a === 'Spotify' && !live.music ? 'macOS asks the first time' : a.startsWith('Gmail') && !live.claude?.on ? 'Needs Claude' : a === 'Qwen4' && !ready.brain ? 'Waking up' : '')]).map(([a, b, c]) => `<div class="row"><span>${a}<br><span class="soft">${b}</span></span><span class="${c ? 'soft' : ''}">${c || (a.startsWith('Vector’s own') && bridge ? '<button data-tell="show_browser">Open</button>' : a.startsWith('StudentVUE') && bridge && !live.school ? '<button data-go="school">Connect</button>' : a === 'Claude' && bridge && !live.claude?.on ? '<button data-tell="sign_in">Sign in</button>' : 'Working now')}</span></div>`).join(''), ''),
      plain('Texting', texting(), '').replace('<section', '<section id="texting"'),
      plain('Your phone', yourPhone(), '').replace('<section', '<section id="yourphone"'),
      plain('Google accounts', `<p class="soft">Add the ones Claude’s own connection can’t reach. You sign in yourself, in Vector’s own Chrome window, then close it. Vector only reads your files, mail and calendar there. It can’t change, send or delete them, and it never turns in work.</p>${(live.google?.accounts || (bridge ? [] : ['you@school.example', 'you@gmail.example'])).map(a => row(a, 'Connected')).join('') || '<p>None yet.</p>'}${live.google?.waiting ? '<p class="soft">Close Vector’s Chrome window when you’re done, and they’ll show up here.</p>' : ''}<div class="chips">${bridge ? '<button data-tell="google_add">Add an account</button>' : ''}</div>`, ''),
      plain('Second brain', line('Read my Mac while I’m away', 'Qwen4 reads your files, calendar and texts on this Mac after five quiet minutes, while it’s plugged in. It skips health, money and drama.', toggle('big_read', 'Read my Mac while I’m away')) + line('Claude can use notes from my texts', 'It never sees the texts, only what Qwen4 wrote down from them on this Mac.', toggle('brain_texts', 'Claude can use notes from my texts')) + `<p class="soft">${esc(live.mind_reading || 'To add a Google account, export it at takeout.google.com (Drive, Mail and Calendar), then drop the download on this window.')}</p><div class="chips"><button data-go="mind">See the map</button>${bridge ? '<button data-tell="open_brain">Open the folder</button>' : ''}</div>`, ''),
      plain('Plug-ins', (live.plugins || (bridge ? {list: [], problems: []} : SAMPLE.plugins)).list.map(p => `<div class="row"><span style="text-transform:capitalize">${esc(p.name)}<br><span class="soft" style="text-transform:none">${esc(p.about)}</span></span><span class="soft">${p.asks ? 'Asks first' : 'Only looks'}</span></div>`).join('') + (live.plugins?.problems || []).map(p => `<p class="warn">${esc(p)}</p>`).join('') + '<p class="soft">Drop a Python file into the folder and Vector can use what’s in it.</p><div class="chips"><button data-tell="open_plugins">Open the folder</button><button data-tell="load_plugins">Load again</button></div>', ''),
      bridge ? plain('Check everything', `${live.checks ? live.checks.list.map(c => `<div class="row"><span><i class="dot${c.works ? '' : ' bad'}"></i>${esc(c.what)}</span><span class="${c.works ? 'soft' : 'warn'}" style="white-space:normal;max-width:62%">${esc(c.words)}</span></div>`).join('') : '<p class="soft">Tries every part for real. Calculator and TextEdit open behind your windows for a moment, then close.</p>'}<button data-tell="check"${live.checks && !live.checks.done ? ' disabled' : ''}>${live.checks ? live.checks.done ? 'Check again' : 'Checking…' : 'Check everything'}</button>`, '') : '',
      bridge ? plain('Permissions', (live.permissions || []).map(p => line(esc(p.title), esc(p.why), p.on ? '<span class="soft">On</span>' : `<button data-tell="permit" data-value="${esc(p.id)}">Turn on</button>`)).join(''), '') : '')}
      ${column('c5',
      plain('Which brain', line('Who answers', 'A free model for really easy things, Claude for the rest.', pickOne('brain', {auto: 'Pick for me', local: 'Only Qwen4', claude: 'Only Claude'}, choices.brain, 'data-choice="brain" aria-label="Who answers"')) + freeOnes(line) + line('When Qwen4 works', 'All day too takes several gigabytes.', pickOne('qwen', {away: 'Only while I’m away', always: 'All day too'}, choices.qwen, 'data-choice="qwen" aria-label="When Qwen4 works"')) + limit, 'big'),
      plain('How it talks', line('Call you by name', 'Used now and then, not in every sentence.', toggle('use_name', 'Call you by name')) + line('Your name', 'Try Sir or Boss if you like.', `<input id="name" data-choice="name" value="${esc(choices.name)}" placeholder="Type a name" style="width:140px" aria-label="Your name">`) + line('Voice', bridge ? 'You’ll hear a sample when you pick one.' : 'All of them are British.', pickOne('voice', {bm_george: 'George', bm_daniel: 'Daniel', bm_fable: 'Fable', bm_lewis: 'Lewis', bf_emma: 'Emma', bf_isabella: 'Isabella', bf_alice: 'Alice', bf_lily: 'Lily'}, choices.voice, 'data-choice="voice" aria-label="Voice"') + (bridge ? '<button data-tell="try_voice">Try it</button>' : '')) + line('Speakers', 'Where its voice comes from.', pickOne('speaker', {mac: 'My MacBook’s own', follow: 'Whatever my Mac is using'}, choices.speaker, 'data-choice="speaker" aria-label="Speakers"')) + line('Pace', 'How fast it talks.', pickOne('pace', {slower: 'Slower', normal: 'Normal', faster: 'Faster'}, choices.pace, 'data-choice="pace" aria-label="Pace"')) + line('Talk key', 'Hold it in any app, talk, then let go.', pickOne('talk', {right_option: 'Right Option', right_command: 'Right Command', right_control: 'Right Control'}, choices.talk, 'data-choice="talk" aria-label="Talk key"')) + line('“Hey Vector”', 'Listens for its name all the time, on this Mac only. macOS shows an orange dot while the mic is on.', toggle('wake', 'Listen for Hey Vector')) + line('Gmail alerts', 'Looks for new mail every ten minutes while you’re using the Mac, with Claude’s smallest model.', toggle('mail', 'Gmail alerts')) + line('Sounds', 'Soft chimes when it starts listening, hears you or has an alert.', toggle('sounds', 'Sounds')) + line('Open when my Mac starts', 'Just the orb, ready to talk to.', toggle('at_login', 'Open when my Mac starts')), ''),
      plain('Hidden from Claude', `<p class="soft">Claude never sees these apps, or tabs with these names. Texts and passwords are always on the list. Notes your second brain made from texts have their own switch, under Second brain.</p><div class="people">${['Messages', 'WhatsApp', 'Password apps', 'Banking'].map(b => `<span class="fixed">${b}</span>`).join('')}${choices.blocked.map(b => `<button data-unblock="${esc(b)}" aria-label="Remove ${esc(b)}">${esc(b)} ×</button>`).join('')}<form data-form="block"><input id="block" placeholder="Add an app" aria-label="Add an app to hide"></form></div>`, ''),
      plain('Safety', SAFETY.map(([a, b]) => `<div><span class="soft">${a}</span><br>${b}</div>`).join(''), ''))}</div></div>`; },
};
// ---- texting Vector, here or from your phone. It's the same chat
const chatData = () => live.chat || (sample() ? (SAMPLE.chatNow ??= {chat: SAMPLE.chat.map(x => [...x]), saying: '', state: 'idle', asking: null}) : {chat: [], saying: '', state: 'idle'});
const linked = t => esc(t.replace(/\*\*([^*]+)\*\*/g, '$1').replace(/^#{1,6}\s+/gm, '').replace(/^\s*[-*]\s+/gm, '• ').replace(/`([^`\n]+)`/g, '$1')).replace(/https?:\/\/[^\s<>"&]+[^\s<>"&.,;:!?)\]]/g, m => `<button class="link" data-tell="pop_open" data-value="${m}">${m.replace(/^https?:\/\/(www\.)?/, '').slice(0, 60)}</button>`);
const bubble = (who, text) => `<div class="${who === 'you' ? 'mine' : 'theirs'}">${linked(text)}</div>`;
function chatting() {
  const d = chatData(), box = $('#talkbox'); if (!box) return;
  box.innerHTML = d.chat.filter(x => x[0] !== 'card').map(([who, text]) => bubble(who, text)).join('') + (d.saying ? bubble('vector', d.saying) : '') + (d.step || d.state === 'thinking' && !d.saying ? `<div class="soft">${esc(d.step || 'Thinking')}</div>` : '') || '<p class="soft">Text Vector anything. It answers here in writing, without a sound, and the same chat is on your phone.</p>';
  box.scrollTop = box.scrollHeight;
}
SCREENS.chat = () => { const p = live.phone || (bridge ? {} : SAMPLE.phone), on = live.call; return aside('Chat', 'Text or call. Your phone shows the same conversation.') + `<div class="main fill"><section class="panel big chatting"><div class="bg"></div>${FRAME}<header><h2>You and Vector</h2><span class="meta">${p.call ? 'On a call with your phone' : p.here ? 'Your phone is connected' : ''}</span></header><div id="talkbox" aria-live="polite"></div>
  <form data-form="chat" class="ask"><label for="chatbox" class="hush">Text Vector</label><input id="chatbox" autocomplete="off" placeholder="Text Vector"><button>Send</button></form></section>
  <div class="column">${plain('Call Vector', `<p>${on ? 'You’re on a call. Just talk, and say goodbye when you’re done.' : 'Talk back and forth, without saying its name each time.'}</p><p class="soft">Only “stop” or its name cuts it off. It hangs up after two quiet minutes.</p><button data-call>${on ? 'End the call' : 'Call'}</button>`, '')}
  ${plain('From your phone', (live.texts?.mine?.length ? '<p>Text Vector in Messages, like anyone else.</p>' : `<p class="soft">Give Vector its own contact in Messages, and text it like anyone else.</p><button data-go="controls" data-tofind="texting">Set up texting</button>`) + (p.phones?.length ? `<p>${p.phones.map(x => esc(x.name)).join(', ')} ${p.phones.length > 1 ? 'are' : 'is'} paired.</p><p class="soft">Open Vector on it to text or call from anywhere, as long as this Mac is awake.</p>` : '<p class="soft">For calls, put Vector’s page on your home screen.</p><button data-go="controls" data-tofind="yourphone">Set up calls</button>'), '')}</div></div>`; };
const awake = () => `<div class="line"><div>Stay awake while it’s plugged in<p>So your phone can always reach it. The screen still turns off, and closing the lid still puts it to sleep.</p></div><div class="do">${toggle('phone_awake', 'Stay awake while it is plugged in')}</div></div>`;
const STEPS = ['install', 'sign_in', 'connect', 'ready'];
function yourPhone() {
  const p = live.phone || (bridge ? {} : SAMPLE.phone), at = STEPS.indexOf(p.step), button = (what, text, main) => `<button data-tell="phone" data-value="${what}"${main ? ' class="hot"' : ''}>${text}</button>`;
  if (!p.on) return `<p class="soft">Text and call Vector from your iPhone. It’s private: only your own devices can reach it, and nothing goes on the open internet. Your Mac has to be on, with Vector open.</p><div class="chips">${button('set_up', 'Set it up')}</div>`;
  const one = (n, text, extra) => `<li class="${at > n ? 'did' : at === n ? 'doing' : ''}">${text}${at === n && extra ? `<div class="chips">${extra}</div>` : ''}</li>`;
  if (p.step !== 'ready') return `<ol class="steps setup">${one(0, 'Get Tailscale, a free app that links your devices, on this Mac and from the App Store on your iPhone.', button('get', 'Get it for this Mac'))}${one(1, 'Open it on both, and sign in with the same account.', button('open', 'Open Tailscale'))}${one(2, p.help ? 'Tailscale needs you to switch on HTTPS first. Open its page, turn it on, and Vector carries on by itself.' : 'Connect them. Vector names this Mac “vector” in Tailscale first, because that name goes on a public list of web addresses.', p.help ? button('help', 'Open Tailscale’s page') : p.busy ? '<span class="soft">Connecting…</span>' : button('connect', 'Connect'))}</ol><p class="soft">This moves on by itself as you finish each step.</p><div class="chips">${button('off', 'Never mind')}</div>`;
  return (p.phones.length ? p.phones.map(x => row(x.name, `Paired ${new Date(`${x.since}T12:00`).toLocaleDateString([], {month: 'long', day: 'numeric'})}${x.buzz ? ', notifications on' : ''}`)).join('') + (p.here ? `<p class="soft">${p.call ? 'You’re on a call with it right now.' : 'It’s connected right now.'}</p>` : '') : '')
    + (p.code ? `<div class="pairing"><img src="${esc(p.qr)}" alt="A code for your phone’s camera, which opens ${esc(p.url)}"><div><p>Point your phone’s camera at this, and put Vector on your home screen.</p><p class="soft">Then type</p><b class="big1">${esc(p.code)}</b><p class="soft">It works once, for ten minutes. No camera? Go to ${esc(p.url.replace(/^https:\/\/|\/$/g, ''))}</p></div></div>` : `<div class="chips">${button('code', p.phones.length ? 'Pair another' : 'Show the code')}${p.phones.length ? button('forget', 'Remove all phones') : ''}${button('off', 'Turn off')}</div>`)
    + awake();
}
// The free models online, with your own key
function freeOnes(line) {
  const f = live.free || (bridge ? {} : SAMPLE.free), button = (what, text) => `<button data-tell="free" data-value="${what}">${text}</button>`;
  if (!f.on) return line('Free models', 'For easy questions, and when Claude runs out. They need your own OpenRouter key, and they’re never told anything about you.', `${button('site', 'Get a key')} ${button('add', 'Add it')}`);
  return line('Free models', f.says ? `<span class="warn">${esc(f.says)}</span>` : `${esc(f.quick)} for easy ones, ${esc(f.strong)} when Claude runs out.${f.left == null ? '' : ` ${f.left}${f.limit ? ` of ${f.limit}` : ''} left today.`}`, button('add', 'New key') + button('remove', 'Remove'));
}
// Vector's own contact in Messages
function texting() {
  const t = live.texts || (bridge ? {} : SAMPLE.texts), button = (what, text) => `<button data-tell="texts" data-value="${what}">${text}</button>`, code = c => c ? `<b class="digits">${esc(c.slice(0, 3))} ${esc(c.slice(3))}</b>` : 'the code';
  if (!t.on) return `<p class="soft">Give Vector its own contact in Messages, and text it like anyone else, from anywhere. It’s free, but it needs its own Apple account and its own user on this Mac.</p><div class="chips">${button('set_up', 'Set it up')}</div>`;
  if (t.mine.length && !t.hello) return `<p>${!t.here ? 'Vector’s user isn’t signed in. Switch to it once after each restart, then switch back.' : t.ready ? 'Working. Text Vector any time.' : 'Vector’s user is signed in, but Vector Texts needs a look there.'}</p>${t.mine.map(m => row(m, 'You')).join('')}<p class="soft">Only texts from ${t.mine.length > 1 ? 'these count' : 'this one count'}. Everyone else is ignored.</p>${awake()}<div class="chips">${button('code', 'Link another')}${button('forget', t.mine.length > 1 ? 'Remove them' : 'Remove it')}${button('off', 'Turn off')}</div>`;
  const list = [[t.user, 'Add a user on this Mac. In Settings, press Add User, choose Standard, and name it Vector. Whoever set up this Mac has to type their password.', button('users', 'Open Settings')],
    [t.here && t.ready, 'While they’re there, drag Vector Texts into the Full Disk Access list. It’s the helper that passes your texts along.', button('access', 'Show me both')],
    [t.here && t.ready, 'Make Vector’s own Apple account. It’s free, and you can verify it with your own number.', button('apple', 'Open Apple’s page')],
    [t.here, `Switch to the Vector user. Sign in to Messages with that account, open Vector Texts from the Shared folder, and type ${code(t.code)}.`, ''], [t.mine.length && !t.hello, `Switch back. From your iPhone, text ${code(t.hello)} to Vector’s address, then save it as a contact.`, '']], now = list.findIndex(x => !x[0]);
  return `<ol class="steps setup">${list.map(([did, text, extra], n) => `<li class="${did ? 'did' : n === now ? 'doing' : ''}">${text}${extra && !did ? `<div class="chips">${extra}</div>` : ''}</li>`).join('')}</ol><p class="soft">The codes change every ten minutes.</p><div class="chips">${button('code', 'New codes')}${button('off', 'Never mind')}</div>`;
}
function draw(name) { const s = $(`[data-name=${name}]`); if (SCREENS[name]) { s.innerHTML = SCREENS[name](); all('.panel', s).forEach(p => sizes.observe(p)); if (name === 'school' && onTab.school === 'overview') grade(); if (onTab[name]) partReady(onTab[name]); if (name === 'chat') chatting(); if (name === 'alerts') all('input', s).forEach(i => i.classList.add('t')); } }
function redraw(name) { const at = $('.main', $(`[data-name=${name}]`))?.scrollTop, on = document.activeElement?.id; draw(name); all('.panel', $(`[data-name=${name}]`)).forEach(p => { frame(p); p.classList.add('on'); }); const m = $('.main', $(`[data-name=${name}]`)); if (m) m.scrollTop = at || 0; if (on) document.getElementById(on)?.focus(); place(); }
// ---- the second brain
let map, tree, mindSeen = null, playing = 0, mindMode = 'map'; const mindData = () => live.mind || (sample() ? (SAMPLE.mind ??= makeMind()) : null), dayName = d => new Date((d + .5) * 864e5).toLocaleDateString([], {month: 'long', day: 'numeric', year: 'numeric'});
const mindRoom = () => innerWidth > 980 ? {left: 296, right: $('.mindright').hidden ? 20 : 352, top: 66, bottom: 150} : {left: 0, right: 0, top: mindMode === 'tree' ? Math.min(innerHeight * .42, $('.mindleft').getBoundingClientRect().bottom - $('#mind').getBoundingClientRect().top + 8) : 120, bottom: mindMode === 'tree' ? ($('.mindright').hidden ? 60 : 300) : $('.mindright').hidden ? 170 : 340};
function openMind() {
  const d = mindData();
  map ??= MindMap($('#mind'), $('#mindtext'), {pick: showNote, open: n => tell('mind_open', n.id), view(x, y, s, born) { if (screen === 'mind') { const m = $('.mindleft').hidden; holo.at(x, y, m ? 0 : Math.max(15, Math.min(230, 50 * Math.pow(s, .8))) * born, true); } }});
  if (!map) { $('.mindleft').innerHTML = plain('Your second brain', '<p class="soft">This Mac can’t draw the map right now, but search and answers still work.</p>'); return; }
  if (d && d !== mindSeen) { mindSeen = d; map.room(mindRoom()); tree?.load(d); mindSides(); map.load(d); } else if (!d) mindSides(); mindSwitch(mindMode);
}
// Two ways to look at the same notes: the map, and the timelines
function mindSwitch(mode) {
  mindMode = mode; const d = mindData(), timelines = mode === 'tree' && !!d; if (screen !== 'mind') return;
  if (timelines && !tree) { tree = MindTree($('#mind'), $('#mindtext'), {view(x, y, k) { if (screen === 'mind' && mindMode === 'tree') holo.at(x, y, 30 * k, true); }, note(n) { const x = map.nodes.find(m => m.id === n.id); if (x) showNote(x); }, branch(b) { showBranch(b?.name); }, cut(names) { showBranch(names[0], true); }}); tree.load(d); }
  holo.plain = !timelines; if (timelines) { map.stop(); tree.room(mindRoom()); tree.flag(mindPile().suggest.map(x => x.name)); if (!tree.running) tree.start(); } else { tree?.stop(); map.start(); } mindSides(); if (timelines) tree.room(mindRoom());
}
const mindPile = () => live.mind_pile || (sample() ? (SAMPLE.pile ??= {pile: [['Old locker combo ideas', 'Ideas', 13], ['Fall schedule', 'Plans', 7]].map(([name, branch, ago]) => ({name, notes: 1, when: new Date(Date.now() - ago * 864e5).toISOString().slice(0, 10), files: [name], was: {nodes: [{id: name, name, kind: 'note', branch, day: Math.floor(Date.now() / 864e5) - 120, facts: 1}], links: [[branch, name]]}})), suggest: [{name: 'Recipe scaler', branch: 'Ideas', why: 'Hasn’t come up in 14 months.'}, {name: mindData().nodes.find(n => n.name.startsWith('Saved,'))?.name || 'Ocean robots', branch: 'Watched and read', why: 'Says the same as Learning to learn.'}, {name: mindData().nodes.find(n => n.name.startsWith('Photo,'))?.name || 'Dune', branch: 'Robotics', why: 'Its file is gone.'}]}) : {pile: [], suggest: []});
const daysLeft = when => Math.max(0, 30 - Math.floor((Date.now() - new Date(when)) / 864e5));
const mindPairs = d => d.links.map(([a, b]) => [d.nodes[a].id, d.nodes[b].id]);
function mindSet(nodes, pairs) { const at = new Map(nodes.map((n, i) => [n.id, i])); SAMPLE.mind = {nodes, links: pairs.map(([a, b]) => [at.get(a), at.get(b)]).filter(([a, b]) => a !== undefined && b !== undefined)}; openMind(); }
function mindRestore(i) {
  const p = mindPile(), g = p.pile[i]; if (!g) return; if (bridge && !choices.sample) return tell('mind_restore', g.files);
  const m = mindData(), have = new Set(m.nodes.map(n => n.id)); p.pile.splice(i, 1); mindSet([...m.nodes, ...g.was.nodes.filter(n => !have.has(n.id))], [...mindPairs(m), ...g.was.links]);
}
function mindPrune(ids, branch) {
  const done = () => {
    if (bridge && !choices.sample) return tell('mind_prune', ids);
    const d = mindData(), gone = new Set(branch ? d.nodes.filter(n => n.branch === branch).map(n => n.id) : ids), pairs = mindPairs(d), p = mindPile();
    p.pile.unshift({name: branch || ids[0], notes: gone.size - (branch ? 1 : 0), when: new Date().toISOString().slice(0, 10), files: [...gone], was: {nodes: d.nodes.filter(n => gone.has(n.id)), links: pairs.filter(([a, b]) => gone.has(a) || gone.has(b))}});
    p.suggest = p.suggest.filter(x => !gone.has(x.name)); mindSet(d.nodes.filter(n => !gone.has(n.id)), pairs);
  };
  $('.mindright').hidden = true; if (mindMode === 'tree' && branch) tree.burn(branch, done); else { map?.pick(-1); done(); }
}
function showBranch(name, cut) {
  const right = $('.mindright'), s = tree?.strands.find(x => x.name === name); right.hidden = !s; tree?.room(mindRoom()); if (!s) return; tree.choose(name); const first = s.notes[0], last = s.notes.at(-1);
  right.innerHTML = plain(cut ? `Cut ${esc(name)}?` : esc(name), `<p>${s.count} note${s.count === 1 ? '' : 's'}, from ${esc(dayName(first.day))} to ${esc(dayName(last.day))}.</p>${cut ? '<p class="soft">Vector stops using them right away. They wait in the pruned pile for 30 days, so you can bring them back.</p>' : `<div class="chips links">${s.notes.slice(-10).reverse().map(n => `<button data-id="${esc(n.id)}">${esc(n.name)}</button>`).join('')}</div>`}<div class="chips"><button class="cut" data-cutbranch="${esc(name)}">Prune this branch</button><button data-onmap="${esc(name)}">See it on the map</button>${cut ? '<button data-keep>Keep it</button>' : ''}</div>`, 'big', cut ? '' : 'Timeline');
  all('.panel', right).forEach(p => { sizes.observe(p); frame(p); p.classList.add('on'); });
}
function mindSides() {
  const d = mindData(), left = $('.mindleft'); if (!d) { left.innerHTML = plain('Your second brain', '<div class="none"><p>It’s empty for now. Your files, people and calendar show up here about a minute after Vector opens, and it reads what they say while you’re away.</p><button data-toggle="sample">See it full, with made-up notes</button></div>', 'big'); all('.panel', left).forEach(p => { frame(p); p.classList.add('on'); }); $('.mindbar').innerHTML = ''; return; }
  const modes = `<div class="modes" role="group" aria-label="View"><button data-mode="map" aria-pressed="${mindMode === 'map'}">Map</button><button data-mode="tree" aria-pressed="${mindMode === 'tree'}">Timelines</button></div>`;
  if (mindMode === 'tree') {
    const p = mindPile(), lists = `${p.suggest.length ? `<h3>Worth pruning</h3>${p.suggest.slice(0, 4).map(x => `<div class="row" style="align-items:center"><span>${esc(x.name)}<br><span class="soft" style="font-size:14px">${esc(x.why)}</span></span><button class="slight" style="margin:0" data-pruneone="${esc(x.name)}">Prune</button></div>`).join('')}` : ''}${p.pile.length ? `<h3>Pruned pile</h3><div class="pile">${p.pile.map((x, i) => `<div class="row" style="align-items:center"><span>${esc(x.name)}<br><span class="soft" style="font-size:14px">${x.files.length > 1 ? `${x.notes} note${x.notes === 1 ? '' : 's'}, ` : ''}${daysLeft(x.when)} days left</span></span><button class="slight back" style="margin:0" data-restore="${i}">Bring back</button></div>`).join('')}</div>` : ''}`; left.innerHTML = plain('Timelines', `${modes}<p class="soft">Old at the trunk, new at the tips. Click a branch to look closer, or drag across one to cut it.</p>${innerWidth > 980 ? lists : (p.suggest.length + p.pile.length) ? `<details class="fold"><summary>${[p.suggest.length && `${p.suggest.length} worth pruning`, p.pile.length && `${p.pile.length} in the pile`].filter(Boolean).join(', ')}</summary>${lists}</details>` : ''}`, 'big');
    $('.mindbar').innerHTML = ''; all('.panel', left).forEach(p => { sizes.observe(p); frame(p); p.classList.add('on'); }); return;
  }
  const count = {}; d.nodes.forEach(n => { if (n.branch && n.kind !== 'branch') count[n.branch] = (count[n.branch] || 0) + 1; }); const list = Object.entries(count).sort((a, b) => b[1] - a[1]), most = list[0]?.[1] || 1;
  left.innerHTML = plain('Second brain', `${modes}<label class="hush" for="mindfind">Find a note</label><input id="mindfind" placeholder="Find anything" autocomplete="off" spellcheck="false" style="width:100%"><div id="mindfound" hidden></div><div id="mindlist">${list.map(([n, c]) => `<div class="twig"><button class="eye" data-branch="${esc(n)}" role="switch" aria-checked="true" aria-label="Show ${esc(n)}"></button><button class="name" data-hub="${esc(n)}">${esc(n)}</button><i style="width:${(8 + 34 * c / most).toFixed(0)}px"></i><span class="soft">${c}</span></div>`).join('')}</div>${live.mind_reading ? `<p class="soft" style="font-size:14px">${esc(live.mind_reading)}</p>` : ''}`, 'big', `${d.nodes.filter(n => n.kind !== 'me' && n.kind !== 'branch').length.toLocaleString()} notes`);
  const days = d.nodes.map(n => n.day).filter(Boolean), lo = Math.min(...days), hi = Math.max(...days), bins = Array(72).fill(0); days.forEach(x => bins[Math.min(71, (x - lo) / (hi - lo + 1) * 72 | 0)]++); const top = Math.max(...bins);
  $('.mindbar').innerHTML = `<button id="mindplay" aria-label="Watch it grow">Watch it grow</button><div class="when2"><svg viewBox="0 0 720 34" preserveAspectRatio="none" aria-hidden="true">${bins.map((b, i) => `<rect x="${i * 10 + 1}" y="${(34 - 32 * Math.sqrt(b / top)).toFixed(1)}" width="7" height="${(32 * Math.sqrt(b / top)).toFixed(1)}"/>`).join('')}</svg><input type="range" id="mindwhen" min="${lo}" max="${hi}" value="${hi}" aria-label="Go back in time"></div><span id="mindday" class="soft">All of it</span><div class="zooms"><button data-zoom=".67" aria-label="Zoom out">−</button><button data-zoom="1.5" aria-label="Zoom in">+</button><button data-zoom="0">Fit</button></div>`;
  all('.panel', left).forEach(p => { sizes.observe(p); frame(p); p.classList.add('on'); });
}
function mindTime(day) { const r = $('#mindwhen'); if (!r || !map) return; r.value = day; const end = +day >= +r.max; map.until(end ? Infinity : +day); $('#mindday').textContent = end ? 'All of it' : dayName(+day); }
function mindGrow() { const r = $('#mindwhen'), lo = +r.min, hi = +r.max, t0 = performance.now(), id = ++playing; map.pick(-1); map.fit(); (function tick() { if (id !== playing || screen !== 'mind') return; const k = Math.min(1, (performance.now() - t0) / 9000); mindTime(k === 1 ? hi : Math.floor(lo + (hi - lo) * k * k * (3 - 2 * k))); if (k < 1) requestAnimationFrame(tick); })(); }
function mindFind(q) {
  const box = $('#mindfound'), list = map?.find(q) || []; box.hidden = !q.trim(); $('#mindlist').hidden = !!q.trim(); map?.mark(q.trim() ? list.map(n => n.i) : null); if (!q.trim()) return;
  box.innerHTML = list.length ? list.slice(0, 9).map(n => `<button class="hit" data-note="${n.i}">${esc(n.name)}<span class="soft">${esc(n.branch)}</span></button>`).join('') : '<p class="soft">Nothing by that name yet.</p>'; if (bridge && q.trim().length > 2) tell('mind_search', q.trim());
}
// The note you picked: what Vector knows, where it came from, and what it's linked to
let noteOpen = -1;  // the note whose card is showing, whether it was clicked on the map or in the timelines
function showNote(n) {
  const right = $('.mindright'); right.hidden = !n; noteOpen = n ? n.i : -1; map?.room(mindRoom()); if (mindMode === 'tree') tree?.room(mindRoom()); if (!n) { right.innerHTML = ''; return; } if (bridge && !choices.sample) tell('mind_note', n.id); else fillNote(n, pretendNote(n));
}
const pretendNote = n => ({about: n.kind === 'branch' ? `Everything about ${n.name.toLowerCase()}, in one place.` : n.kind === 'person' ? `${n.name.split(',')[0]} comes up most with ${map.near(n.i).map(j => map.nodes[j].name).filter(x => x !== n.name).slice(0, 2).join(' and ')}.` : `A made-up note about ${n.name.toLowerCase()}, so you can see how one looks.`, facts: ['You talked about this last week.', 'It came up in a file in Documents.', 'There’s something due about it soon.', 'You said you want to come back to it.'].slice(0, 1 + n.facts % 4).map((text, i) => ({text, when: dayName(n.day - i * 9), from: ['said', 'mac', 'school', 'said'][i]}))});
const FROM = {said: 'You told Vector', mac: 'A file on this Mac', texts: 'Texts', mail: 'Email', calendar: 'Calendar', school: 'School', web: 'The web', drive: 'Google Drive'};
function fillNote(n, d) {
  const right = $('.mindright'); if (!d || noteOpen !== n.i) return; const near = map.near(n.i).map(j => map.nodes[j]).filter(x => x.i).sort((a, b) => a.level - b.level || b.deg - a.deg);
  right.innerHTML = plain(esc(n.name), `<p>${esc(d.about || (n.kind === 'file' ? 'Vector knows this is here, and reads it while you’re away.' : 'Nothing written down yet.'))}</p>${(d.facts || []).slice(0, 12).map(f => `<div class="fact">${esc(f.text)}<span class="soft">${esc(FROM[f.from] || f.from || '')}${f.when ? `, ${esc(f.when)}` : ''}</span></div>`).join('')}${near.length ? `<div><span class="soft" style="font-size:14px">Linked to</span><div class="chips links">${near.slice(0, 14).map(x => `<button data-note="${x.i}">${esc(x.name)}</button>`).join('')}${near.length > 14 ? `<span class="soft">and ${near.length - 14} more</span>` : ''}</div></div>` : ''}<div class="chips"><button data-mindask="${esc(n.name)}">Ask about it</button><button data-tell="mind_open" data-value="${esc(n.id)}">Open</button>${n.kind === 'me' ? '' : `<button class="cut" data-prune="${esc(n.id)}">Prune</button>`}</div>`, 'big', esc(n.branch === n.name ? 'Branch' : n.branch));
  all('.panel', right).forEach(p => { sizes.observe(p); frame(p); p.classList.add('on'); });
}

function go(name) {
  if (!nav[name]) return; screen = name; if (bridge) tell('showing', name); clearTimeout(run.timer); run.id = (run.id | 0) + 1; draw(name);
  all('.screen').forEach(s => s.hidden = s.dataset.name !== name); all('#nav [data-go]').forEach(b => b.setAttribute('aria-current', b.dataset.go === name)); scrollTo(0, 0);
  body.classList.toggle('inmind', name === 'mind'); holo.plain = name === 'mind'; if (name === 'mind') openMind(); else { map?.stop(); tree?.stop(); }
  place(); if (name !== 'mind') reveal($(`[data-name=${name}]`), 90); if (name === 'home') { speak(live.note || '', live.note && live.talks.at(-1)?.you || ''); rest(); } else speak('', ''); if (name === 'workflow') setTimeout(() => screen === 'workflow' && run(2), still ? 0 : 900);
}
function grade() {
  const input = $('#score'), p = picked(); if (!input || !p) return; const v = guess.score = +input.value, l = gradeLine(p.c, p.k, guess.worth), r = l.start + l.each * 100 * v / guess.worth, above = [...LETTERS].reverse().find(([n]) => r < n - 1e-9), was = letter(p.c.now), is = letter(r);
  $('#scoreword').textContent = v; $('#result').textContent = `${r.toFixed(1)}%`; const drop = LETTERS.findIndex(([, n]) => n === is), from = LETTERS.findIndex(([, n]) => n === was), lower = (drop < 0 ? 9 : drop) > (from < 0 ? 9 : from);
  $('#verdict').textContent = lower ? `That drops you to ${is}.` : is === was ? above ? `Still ${is}, ${(above[0] - r).toFixed(1)} points from ${above[1]}.` : 'Still an A.' : `That gets you ${is}.`; $('#verdict').className = lower ? 'warn' : '';
}
function run(i) {
  const t = TRIES[i], path = t.path.split(' '), dot = $('#flow .p'); if (!dot) return; clearTimeout(run.timer); const id = run.id = (run.id | 0) + 1;
  all('[data-try]').forEach((b, k) => b.setAttribute('aria-pressed', k === i)); all('#flow .lit,#flow .halt').forEach(e => e.classList.remove('lit', 'halt')); $('#log').innerHTML = ''; dot.setAttribute('opacity', 0);
  all('.rungs div').forEach((r, k) => { r.className = k === t.pick ? 'pick' : k === t.need ? 'need' : ''; });
  $('#why').textContent = t.pick === undefined ? 'No brain needed. Your list decides.' : t.need > t.pick ? 'Claude is nearly used up, so a free model fills in.' : t.need === t.pick ? 'Really easy, so a free model takes it.' : `${RUNGS[t.need]} would do, so it picks ${RUNGS[t.pick]}.`;
  const say = (k, doing) => { speak(t.log[k]); all('#log li').forEach(l => l.className = 'did'); $('#log').insertAdjacentHTML('beforeend', `<li class="${doing ? 'doing' : 'did'}">${esc(t.log[k])}</li>`); };
  (function next(k) {
    if (id !== run.id || !dot.isConnected) return; const last = k === path.length - 1, n = $(`#n-${path[k]}`); n.classList.add('lit'); if (last && t.halt) n.classList.add('halt'); say(k, !last); if (last) return dot.setAttribute('opacity', 0);
    run.timer = setTimeout(() => {
      const e = $(`#e-${path[k]}-${path[k + 1]}`), long = e.getTotalLength(), t0 = performance.now(), dur = still ? 1 : 380 + long * .9; e.classList.add('lit'); dot.setAttribute('opacity', 1);
      (function move() { if (id !== run.id) return; const q = Math.min(1, (performance.now() - t0) / dur), p = e.getPointAtLength(long * q * q * (3 - 2 * q)); dot.setAttribute('cx', p.x); dot.setAttribute('cy', p.y); q < 1 ? requestAnimationFrame(move) : next(k + 1); })();
    }, still ? 0 : 520);
  })(0);
}

// ---- your alert list
const save = () => { tell('alerts', alerts); redraw('alerts'); };
const inside = s => { const t = minute(), d = clock().getDay(), a = mins(s.from), b = mins(s.to); return a < b ? s.days.includes(d) && t >= a && t < b : s.days.includes(d) && t >= a || s.days.includes((d + 6) % 7) && t < b; };
function decide(who, app) {
  const fits = g => who === 'Reminder' ? g.id === 'reminders' : (g.people || []).some(p => p.toLowerCase() === who.toLowerCase()) && (g.apps === 'any' || (g.apps === 'gmail') === (app === 'Gmail'));
  const g = alerts.groups.find(fits) || alerts.groups.find(x => x.id === 'others'), s = alerts.situations.find(x => x.from && inside(x)); return {group: who === 'Reminder' ? {name: 'Reminders'} : g, how: s && g.do[s.id] || g.do.any};
}
function act(el, value) {
  const {act: a, i, k, s} = el.dataset, g = alerts.groups[i];
  if (a === 'drop-group') alerts.groups.splice(i, 1); else if (a === 'drop-person') g.people.splice(k, 1); else if (a === 'person') { const v = value.trim(); if (!v || g.people.includes(v)) return; g.people.push(v); }
  else if (a === 'apps') g.apps = value; else if (a === 'do') g.do[s] = value; else if (a === 'drop-situation') { alerts.situations = alerts.situations.filter(x => x.id !== s); alerts.groups.forEach(x => delete x.do[s]); } else return;
  save();
}
const FORMS = {
  group(f) { const v = $('#newgroup').value.trim(); if (!v) return; alerts.groups.splice(-2, 0, {id: `g${Date.now()}`, name: v, people: [], apps: 'any', do: {any: 'name'}}); $('#newgroup').value = ''; save(); },
  situation() { const v = $('#sitname').value.trim(), from = $('#sitfrom').value, to = $('#sitto').value, days = all('[data-day][aria-pressed=true]').map(b => +b.dataset.day); if (!v) return $('#sitname').focus(); if (!from || !to || !days.length) return; alerts.situations.push({id: `s${Date.now()}`, name: v, from, to, days}); save(); },
  block() { const v = $('#block').value.trim(); if (v && !choices.blocked.some(b => b.toLowerCase() === v.toLowerCase())) choose('blocked', [...choices.blocked, v.slice(0, 60)]); },
  chat() { const i = $('#chatbox'), v = i.value.trim(); if (v) { i.value = ''; tell('chat', v); } },
  routine() { const i = $('#newroutine'), v = i.value.trim() || i.placeholder; i.value = ''; tell('routine', v); },
  try() { const who = $('#trywho').value, app = who === 'Reminder' ? 'Reminders' : $('#tryapp').value, text = $('#trytext').value.trim(), {group, how} = decide(who, app); $('#tried').textContent = `${who === 'Someone else' ? 'They aren’t on your list' : `${who === 'Reminder' ? 'It' : who} is in ${group.name}`}, so Vector ${{read: 'reads it out loud', name: 'says who it’s from', card: 'shows a silent card', ignore: 'ignores it'}[how]}.`; tell('try', {who, app, text, how, say: how === 'read' ? who === 'Reminder' ? `Reminder. ${text}` : `${who} says, ${text}` : how === 'name' ? who === 'Reminder' ? 'You have a reminder.' : `${app === 'Gmail' ? 'Email' : 'Message'} from ${who}.` : ''}); },
};

// ---- what you press
function choose(key, value) { choices = {...choices, [key]: value}; body.classList.toggle('calm', !!choices.calm); tell('choice', {key, value}); if (key === 'sample') { layout.key = ''; top(); layout(); if (screen !== 'home' && screen !== 'controls') go(screen); } if (screen === 'controls') redraw('controls'); if (choices.calm) { tx = ty = 0; holo.mouse = {x: 0, y: 0}; } }
document.addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return; const d = b.dataset;
  if ('call' in d) tell('call', !live.call); else if (d.go) { go(d.go); if (d.tofind) setTimeout(() => $(`#${d.tofind}`)?.scrollIntoView({block: 'center', behavior: still ? 'auto' : 'smooth'}), 350); } else if (d.ask) tell('ask', d.ask); else if (d.unblock) choose('blocked', choices.blocked.filter(b => b !== d.unblock)); else if ('later' in d) { live.later = true; layout(); } else if (d.tell) tell(d.tell, d.tell === 'answer' ? 'yes' in d : d.value); else if (d.toggle) choose(d.toggle, !choices[d.toggle]); else if (d.try) run(+d.try); else if (d.day) b.setAttribute('aria-pressed', b.getAttribute('aria-pressed') !== 'true'); else if (d.act) act(b);
});
// Panels lead to their own page, and typing anywhere starts a question
const LEADS = {school: 'school', job: 'activity', talks: 'activity', messages: 'alerts', today: 'alerts'}; let asked = '';
document.addEventListener('click', e => { const r = e.target.closest('tr[data-class]'); if (r) { guess.at = data('school').tests.findIndex(x => x.name === r.dataset.class); guess.kind = null; redraw('school'); grade(); } const p = e.target.closest('.side .panel'); if (p && !e.target.closest('button,input,a') && LEADS[p.id.slice(2)] && !getSelection().toString()) go(LEADS[p.id.slice(2)]); });
document.addEventListener('keydown', e => {
  const box = $('#ask'), typing = e.target.closest?.('input,select,textarea'); if (screen !== 'home') return;
  if (!typing && e.key.length === 1 && e.key !== ' ' && !e.metaKey && !e.ctrlKey && !e.altKey) box.focus(); else if (e.target === box && e.key === 'ArrowUp' && asked && !box.value) { e.preventDefault(); box.value = asked; box.setSelectionRange(asked.length, asked.length); }
});
document.addEventListener('change', e => { const d = e.target.dataset; if (d.if) { const n = Math.round(+e.target.value); if (d.if === 'worth') { const to = n >= 1 && n <= 1000 ? n : 100; guess.score = Math.round(guess.score * to / guess.worth); guess.worth = to; } else { guess[d.if] = n; if (d.if === 'at') guess.kind = null; } redraw('school'); grade(); return; } if (d.choice) choose(d.choice, e.target.value.trim()); else if (d.act && d.act !== 'person') act(e.target, e.target.value); });
document.addEventListener('input', e => { if (e.target.id === 'score') grade(); if (e.target.id === 'mindfind') mindFind(e.target.value); if (e.target.id === 'mindwhen') { playing++; mindTime(e.target.value); } });
document.addEventListener('click', e => { const b = e.target.closest('button'); if (!b || screen !== 'mind') return; const d = b.dataset; if (d.note) map.pick(+d.note); if (d.hub) map.pick(map.nodes.findIndex(n => n.kind === 'branch' && n.name === d.hub)); if (d.branch) { const on = b.getAttribute('aria-checked') !== 'true'; b.setAttribute('aria-checked', on); map.hide(new Set(all('.eye', $('.mindleft')).filter(x => x.getAttribute('aria-checked') !== 'true').map(x => x.dataset.branch))); } if (d.mode) { $('.mindright').hidden = true; map.pick(-1); mindSwitch(d.mode); } if (d.prune) mindPrune([d.prune], map.nodes.find(n => n.id === d.prune)?.kind === 'branch' ? d.prune : ''); if (d.pruneone) mindPrune([d.pruneone]); if (d.cutbranch) mindPrune([d.cutbranch], d.cutbranch); if (d.onmap) { mindSwitch('map'); map.pick(map.nodes.findIndex(n => n.kind === 'branch' && n.name === d.onmap)); } if ('keep' in d) showBranch(); if (d.id) { const n = map.nodes.find(x => x.id === d.id); if (n) showNote(n); } if (d.restore) mindRestore(+d.restore); if (d.zoom) +d.zoom ? map.zoom(+d.zoom) : (map.pick(-1), map.fit()); if (b.id === 'mindplay') mindGrow(); if (d.mindask) { go('home'); const box = $('#ask'); box.value = `What do you know about ${d.mindask}?`; box.focus(); } });
document.addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.dataset.act === 'person') { e.preventDefault(); act(e.target, e.target.value); } });
document.addEventListener('submit', e => { e.preventDefault(); const kind = e.target.dataset.form; if (kind) return FORMS[kind](e.target); const i = $('input', e.target), v = i.value.trim(); if (v) { asked = v; i.value = ''; tell('ask', v); } });
let holding = false; const hold = on => { if (on !== holding) { holding = on; tell('talk', on); } }, core = $('#core');
core.addEventListener('pointerdown', e => { e.preventDefault(); core.setPointerCapture(e.pointerId); hold(true); }); for (const n of ['pointerup', 'pointercancel']) core.addEventListener(n, () => hold(false));
const typing = e => e.target.closest?.('input,select,textarea,[role=switch],nav button,.main button,form button');
addEventListener('keydown', e => { if (e.code === 'Space' && !typing(e)) { e.preventDefault(); if (!e.repeat) hold(true); } if (e.key === 'Escape') { tell('stop'); } }); addEventListener('keyup', e => { if (e.code === 'Space' && holding) { e.preventDefault(); hold(false); } }); addEventListener('blur', () => { hold(false); holo.fps = 30; }); addEventListener('focus', () => holo.fps = 60);

// ---- things to try, what's ready while it wakes up, and the bottom bar's curve
const READY = {ears: 'Hearing', voice: 'Voice', brain: 'Brain'}, ready = {};
function hints() {
  const h = clock().getHours(), box = $('.hints'); if (!box) return;
  if (!booted) { box.className = 'hints boot'; box.innerHTML = Object.entries(READY).map(([k, v]) => `<span class="${ready[k] || !bridge ? 'up' : ''}">${v}</span>`).join(''); return; }
  const day = clock().getDate(), pool = h < 11 ? ['Brief me', 'What’s next today?', 'Any new emails?', 'What’s the weather like today?'] : h < 17 ? ['What’s next?', 'Tidy my Downloads folder', 'Set a timer for 25 minutes', 'Explain what I selected', 'What’s on my screen?'] : h < 21 ? ['What’s due tomorrow?', 'Quiz me on something from class', 'Make a study guide from my notes', 'Help me plan my homework'] : ['What’s first tomorrow?', 'Remind me tomorrow at 7 to pack my bag', 'Tell me something calming'];
  const list = !bridge ? pretend.asks.slice(0, 2) : [0, 1, 2].map(i => pool[(day + i) % pool.length]);
  box.className = 'hints'; box.innerHTML = list.map(q => `<button data-ask="${esc(q)}">${esc(q)}</button>`).join('');
}
function bend() {
  const nav = $('#nav'), R = 2100, half = innerWidth / 2, rise = dx => R - Math.sqrt(R * R - dx * dx), at = (dx, y) => `${(half + dx).toFixed(1)} ${(y - rise(dx)).toFixed(1)}`; if (innerWidth <= 980) return;
  let ticks = '', wide = Math.min(430, half - 30); for (let dx = -wide; dx <= wide; dx += 12) ticks += `M${at(dx, 24)}l0 ${Math.abs(dx % 60) < 1 ? 7 : 3}`;
  $('svg', nav).innerHTML = `<path d="M${at(-wide, 24)}A${R} ${R} 0 0 0 ${at(wide, 24)}" stroke-opacity=".45"/><path d="${ticks}" stroke-opacity=".5"/>`;
  all('button', nav).forEach(b => { const dx = b.offsetLeft + b.offsetWidth / 2 - half; b.style.setProperty('--up', `${(8 - rise(dx)).toFixed(1)}px`); b.style.setProperty('--lean', `${(-dx / R * 57.3).toFixed(2)}deg`); });
}

// ---- what Vector says is happening
function step(what) { const t = live.turn; if (!t) return; const now = performance.now(), s = t.steps.at(-1); if (s?.what === what) return; if (s) { s.did = true; s.doing = false; s.took = `${((now - t.at) / 1000).toFixed(1)}s`; } if (what) t.steps.push({what, doing: true}); t.at = now; live.job = t; fill('job'); }
const HEAR = {
  state(name) {
    const was = live.state; live.state = holo.state = name; if (!/listening|speaking/.test(name)) holo.voice = 0;
    body.classList.toggle('listening', name === 'listening'); if (name !== was && /listening|speaking/.test(name)) holo.pulse?.(); if (name === 'idle' && bridge) focus(null);
    if (bridge) { if (name === 'listening') { live.turn = {title: 'Listening', brain: '', steps: [], at: performance.now()}; step('Listening to you'); } if (name === 'thinking') { if (was !== 'listening') live.turn = {title: 'Thinking', brain: live.brain, steps: [], at: performance.now()}; if (was === 'listening') step('Turning your voice into text'); } if (/idle|stopped/.test(name)) step(null); }
    $('#wires').classList.toggle('busy', /thinking|speaking|working/.test(name)); if (name === 'stopped') setTimeout(() => { if (live.state === 'stopped') { live.state = holo.state = 'idle'; live.note = ''; rest(); } }, 1700);
    top(); if (name === 'idle' && was === 'loading') begin();
  },
  level(v) { holo.voice = v; },
  heard(text) { if (live.turn) { live.turn.title = text; } live.talks = [...live.talks, {you: text, say: '', at: pretty(minute())}].slice(-60); speak('', text); if (bridge) { layout(); focus(about(text)); } },
  pick(p) { if (!live.turn) return; live.turn.brain = p.label + (p.here ? ', on this Mac' : ''); if (live.talks.length) live.talks.at(-1).brain = live.turn.brain; live.turn.why = p.why; step(`${p.label.split(',')[0]} is answering`); },
  step,
  google(d) { live.google = d; if (screen === 'controls') redraw('controls'); },
  chat([what, v]) {
    const d = live.chat ??= chatData(); if (what !== 'step') d.step = '';
    if (what === 'before') live.chat = v; else if (what === 'you' || what === 'vector') d.chat.push([what, v]); else if (what === 'you_again') { const x = d.chat.findLast(c => c[0] === 'you'); if (x) x[1] = v; }
    else if (what === 'piece') d.saying += v; else if (what === 'done') { if (d.saying.trim()) d.chat.push(['vector', d.saying.trim()]); d.saying = ''; } else if (what === 'state') d.state = v; else if (what === 'step') d.step = v; if (screen === 'chat') chatting();
  },
  free(d) { live.free = d; top(); if (screen === 'controls') redraw('controls'); },
  phone(d) { live.phone = d; if (screen === 'chat' || screen === 'controls') redraw(screen); top(); },
  texts(d) { live.texts = d; if (screen === 'chat' || screen === 'controls') redraw(screen); },
  call(on) { live.call = on; body.classList.toggle('oncall', on); const b = $('[data-name=home] [data-call]'); if (b) b.textContent = on ? 'End call' : 'Call'; if (screen === 'chat') redraw('chat'); top(); },
  jobs(d) { live.jobs = d; layout(); if (screen === 'activity') redraw('activity'); },
  did(d) { live.did = [...live.did, d].slice(-60); if (screen === 'activity') redraw('activity'); },
  part(d) { (live.parts ??= {})[d.name] = d.data; const p = PARTS[d.name]; if (p && onTab[p.place] === d.name && screen === p.place) redrawPart(d.name); },
  tab(name) { if (onTab[screen] !== undefined) { onTab[screen] = name; redraw(screen); } },
  mind(d) { live.mind = d; if (screen === 'mind') openMind(); },
  mind_pile(d) { live.mind_pile = d; if (screen === 'mind' && mindMode === 'tree') { tree?.flag(d.suggest.map(x => x.name)); mindSides(); } },
  mind_reading(text) { live.mind_reading = text; if (screen === 'mind' && mindMode === 'map' && !$('#mindfind')?.value) mindSides(); },
  mind_new(n) { const d = live.mind; if (screen !== 'mind' || choices.sample) return; if (!d) { if (n > 0) tell('showing', 'mind'); return; } const more = n - (d.nodes.length - 1); if (more > 0 && $('#mindday') && !$('#mindfresh')) { const b = document.createElement('button'); b.id = 'mindfresh'; b.textContent = `Show ${more} new`; b.title = 'Vector learned these since you opened the map'; b.onclick = () => tell('showing', 'mind'); $('.mindbar').append(b); } },
  mind_hits(d) { if ($('#mindfind')?.value.trim() !== d.q || !map) return; const ids = new Set(d.ids), list = [...map.find(d.q), ...map.nodes.filter(n => ids.has(n.id))].filter((n, i, a) => a.indexOf(n) === i); map.mark(list.map(n => n.i)); $('#mindfound').innerHTML = list.length ? list.slice(0, 9).map(n => `<button class="hit" data-note="${n.i}">${esc(n.name)}<span class="soft">${esc(n.branch)}</span></button>`).join('') : '<p class="soft">Nothing about that yet.</p>'; },
  mind_note(d) { const n = map?.nodes.find(x => x.id === d.id); if (n) fillNote(n, d); },
  school(d) { live.school = d; layout(); fill('school'); if (screen === 'school') redraw('school'); },
  school_says(d) { live.school_says = d; layout(); fill('setup'); if (screen === 'school') redraw('school'); },
  messages(list) { live.messages = list; layout(); fill('messages'); },
  // Drop a file anywhere on the window
  drag(on) { body.classList.toggle('dragging', on); holo.state = on ? 'listening' : live.state; if (on) speak('Drop it here', ''); else if (live.state === 'idle') { live.note = ''; rest(); } },
  dropped(d) { if (screen !== 'home') go('home'); holo.pulse?.(); live.note = `What should I do with ${d.name}?`; speak(live.note, ''); const box = $('.hints'); box.className = 'hints'; box.innerHTML = ['Check it for mistakes', 'Explain it simply', 'Quiz me on it', 'Summarize it'].map(q => `<button data-ask="${q}">${q}</button>`).join(''); },
  plugins(d) { live.plugins = d; if (screen === 'controls') redraw('controls'); },
  checks(d) { live.checks = d; if (screen === 'controls') redraw('controls'); },
  routines(list) { live.routines = list; if (screen === 'alerts') redraw('alerts'); },
  music(d) { live.music = d; layout(); fill('music'); },
  memory(list) { live.memory = list; if (screen === 'activity') redraw('activity'); },
  // Something risky needs your yes. It stays up until you answer, by voice or by pressing a button.
  ask(q) {
    $('#cards .question')?.remove(); if (!q) return; const c = document.createElement('div'); c.className = 'card question';
    c.innerHTML = `<section class="panel on"><div class="bg"></div>${FRAME}<div style="padding:15px 18px 17px"><div style="font-size:18px;line-height:1.3">${esc(q.text)}</div><div class="soft" style="margin:4px 0 13px">${esc(q.detail)}</div><div class="chips"><button data-tell="answer" data-yes>Yes</button><button data-tell="answer">No</button><span class="soft" style="align-self:center;font-size:14px">or just say it</span></div></div></section>`;
    $('#cards').append(c); frame($('.panel', c)); holo.pulse?.();
  },
  claude(c) { live.claude = c; top(); fill('job'); if (screen === 'controls') redraw('controls'); },
  voice(secs) { live.secs = secs; },
  progress(part) { ready[part] = true; hints(); top(); if (!booted) holo.form = Math.min(.9, holo.form + .13); },
  caption(text) { if (bridge && text === 'Working it out') step('Working it out'); live.note = text; text === 'Ready' ? rest() : speak(text, undefined, live.secs); live.secs = 0; },
  said(text) { step('Answering out loud'); const t = live.talks.at(-1); if (t) t.say += (t.say ? ' ' : '') + text; fill('talks'); },
  permissions(list) { live.permissions = list; layout(); fill('setup'); if (screen === 'controls') redraw('controls'); },
  today(d) { live.today = d; const had = layout.key; layout(); if (had === layout.key) fill('today'); clockface(); hints(); },
  mac(d) { live.mac = d; fill('mac'); if (!$('#p-mac')) layout(); }, mode(m) { live.mode = m; }, brain(b) { live.brain = b; top(); }, keys(ok) { live.keys = ok; layout(); if (screen === 'controls') redraw('controls'); },
  choices(c) { const was = choices.sample; choices = {...choices, ...c}; body.classList.toggle('calm', !!choices.calm); top(); if (was !== choices.sample) layout.key = ''; layout(); fill('setup'); if (screen === 'controls') redraw('controls'); },
  alerts(a) { alerts = a; if (screen === 'alerts') redraw('alerts'); }, screen: go,
  alert(a) { if (a.how === 'ignore') return; const c = document.createElement('div'); c.className = 'card'; c.innerHTML = `<section class="panel on"><div class="bg"></div><svg class="fr" aria-hidden="true"><path class="a" pathLength="100"/><path class="b"/><path class="c"/><path class="d"/></svg><div style="padding:13px 16px"><div class="row"><b>${esc(a.who)}</b><span class="soft">${esc(a.app)}</span></div><div>${esc(a.text)}</div></div></section>`; $('#cards').append(c); frame($('.panel', c)); if (live.state === 'idle') { holo.state = 'alert'; setTimeout(() => { if (holo.state === 'alert') holo.state = live.state; }, 1600); } setTimeout(() => c.remove(), 8000); },
  setup(all_) { for (const [k, v] of Object.entries(all_)) k in HEAR ? HEAR[k](v) : live[k] = v; },
};
function hear(topic, value) { HEAR[topic]?.(value); } window.hear = hear;

// ---- start
// If this page is republished while you have it open, it comes back the way you left it.
const hot = window.claude?.hot;
hot?.snapshot(() => ({choices, alerts, screen, typed: $('#ask').value}));
function begin() { if (booted) return; booted = true; holo.form = 1; holo.pulse?.(); hints(); clockface(); layout(); reveal($(`[data-name=${screen}]`), 170); setTimeout(rest, still ? 0 : 900); }
$('#nav').innerHTML = Object.entries(nav).map(([k, v]) => `<button data-go="${k}" aria-current="${k === 'home'}">${v}</button>`).join('') + '<button class="stop" data-tell="stop">Stop</button><svg aria-hidden="true"></svg>';
function boot(left) {
if (left?.choices) { choices = {...choices, ...left.choices}; alerts = left.alerts; $('#ask').value = left.typed || ''; }
if (window.VECTOR?.mac) body.classList.add('mac');
layout(false); top(); hints(); bend(); setInterval(() => { top(); for (const k of ['today']) fill(k); }, 5000);
const moved = () => { place(true); fit(); all('.panel').forEach(frame); top(); bend(); }; new ResizeObserver(moved).observe(body); addEventListener('scroll', () => place(true), {passive: true}); addEventListener('resize', moved);
place(true); holo.formed = 0; holo.form = bridge ? .55 : 1; holo.start();
if (!bridge) { live.state = holo.state = 'working'; setTimeout(() => { holo.state = 'idle'; HEAR.state('idle'); begin(); }, still ? 0 : 1300); $('.mid').insertAdjacentHTML('beforeend', '<p class="soft" style="font-size:14px">A preview that acts out a few questions. The real one is on your Mac. <a href="popups-demo.html">See the pop-ups over a desktop</a></p>'); const h = left?.screen || location.hash.slice(1); if (nav[h] && h !== 'home') setTimeout(() => go(h), still ? 0 : 1500); }
window.addEventListener('hashchange', () => go(location.hash.slice(1) || 'home'));
if (bridge) tell('ready');
}
hot?.ready ? hot.ready(boot) : boot(hot?.data);
}
