'use strict';
{
// Vector's screens. The same page is the app window, the panels over the desktop, and the web preview.
// The Mac app calls hear(topic, value). This page answers with tell(what, value).
const $ = (q, el = document) => el.querySelector(q), all = (q, el = document) => [...el.querySelectorAll(q)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const bridge = window.webkit?.messageHandlers?.vector, body = document.body;
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;

let choices = {panels: true, name: '', use_name: true, sounds: true, calm: false, corner: 'bottom_right', sample: false};
let alerts = {groups: [
    {id: 'family', name: 'Family', people: [], apps: 'any', do: {any: 'read'}},
    {id: 'friends', name: 'Close friends', people: [], apps: 'any', do: {any: 'name'}},
    {id: 'teachers', name: 'Teachers', people: [], apps: 'gmail', do: {any: 'read'}},
    {id: 'reminders', name: 'Reminders', fixed: true, do: {any: 'read'}},
    {id: 'others', name: 'Everyone else', fixed: true, do: {any: 'card'}}],
  situations: [{id: 'any', name: 'Any time'}]};
const live = {state: 'loading', brain: 'Qwen4', mode: null, keys: true, mic: true, claude_on: false, mac: null, turn: null, talks: []};
const sample = () => !bridge || choices.sample;
const data = k => live[k] ?? (sample() ? SAMPLE[k] : null);
if (!bridge) for (const g of alerts.groups) if (g.people) g.people = [...SAMPLE.people[g.id]];

const phone = Math.min(innerWidth, innerHeight) < 600, over = window.VECTOR?.mode === 'overlay';
const holo = Hologram($('#holo'), {points: phone ? 6000 : 12000, floor: !over, dust: over ? 0 : phone ? 160 : 420, dpr: over ? 1.5 : 2, solid: over ? 1 : .55})
  || {at() {}, start() {}, stop() {}, once() {}, mouse: {}, beams: [], goal: {}};  // no WebGL: everything else still works
const pretend = bridge ? null : Pretend((t, v) => hear(t, v), () => choices, id => focus(id));
const tell = (what, value) => bridge ? bridge.postMessage(JSON.stringify({what, value})) : pretend.tell(what, value);
const nav = {home: 'Home', school: 'School', workflow: 'Workflow', alerts: 'Alerts', controls: 'Controls'};
let screen = 'home', focused = null, booted = false;

// ---- time
const opened = Date.now(), clock = () => sample() ? new Date(SAMPLE.start.getTime() + Date.now() - opened) : new Date();
const mins = t => { const [h, m] = t.split(':'); return h * 60 + +m; }, minute = () => clock().getHours() * 60 + clock().getMinutes();
const pretty = m => `${(m / 60 | 0) % 12 || 12}:${String(m % 60).padStart(2, '0')} ${m % 1440 >= 720 ? 'PM' : 'AM'}`;
const greeting = () => { const h = clock().getHours(); return (h < 5 ? 'Still up' : h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening') + (choices.use_name && choices.name ? `, ${choices.name}` : '') + (h < 5 ? '?' : '.'); };

// ---- small drawings
const row = (a, b, cls = 'soft') => `<div class="row"><span>${esc(a)}</span><span class="${cls}">${esc(b)}</span></div>`;
const bar = (v, mark) => `<div class="bar"><i style="width:${+v}%"></i>${mark ? `<u style="left:${+mark}%"></u>` : ''}</div>`;
const dial = (v, label, warn) => `<div><svg viewBox="0 0 64 64" role="img" aria-label="${label} ${v} percent"><circle class="k" cx="32" cy="32" r="29.5" pathLength="60"/><circle class="t" cx="32" cy="32" r="23"/><circle class="g${warn ? ' w' : ''}" cx="32" cy="32" r="23" pathLength="100" stroke-dasharray="${v} 100" transform="rotate(-90 32 32)"/><text x="32" y="38">${v}</text></svg>${label}</div>`;
const countdown = left => `<svg viewBox="0 0 118 118" role="img" aria-label="${left} minutes to go">${Array.from({length: 60}, (_, i) => `<line x1="59" y1="${i % 5 ? 6 : 3}" x2="59" y2="13" transform="rotate(${i * 6} 59 59)" stroke="var(--ice)" stroke-width="1.6" opacity="${i < Math.min(60, left) ? 1 : .2}"/>`).join('')}<text x="59" y="66" text-anchor="middle" font-size="${left < 60 ? 38 : 26}" font-weight="200">${left < 60 ? left : `${left / 60 | 0}h ${left % 60}`}</text><text x="59" y="84" text-anchor="middle" font-size="13" style="fill:var(--soft)">min</text></svg>`;
const spark = (v, warn) => { const lo = Math.min(...v), hi = Math.max(...v), at = v.map((y, i) => `${i / (v.length - 1) * 88 + 1},${20 - (y - lo) / (hi - lo || 1) * 17}`); return `<svg viewBox="0 0 92 23" width="92" height="23" role="img" aria-label="${warn ? 'Going down' : 'Going up'}"><polyline points="${at.join(' ')}" fill="none" stroke="var(--${warn ? 'warn' : 'ice'})" stroke-width="1.8"/><circle cx="${at.at(-1).split(',')[0]}" cy="${at.at(-1).split(',')[1]}" r="2.6" fill="var(--${warn ? 'warn' : 'ice'})"/></svg>`; };
const arcs = s => `<svg class="arcs" viewBox="0 0 262 196" role="img" aria-label="${esc(s.classes.map(c => `${c.name} ${c.grade}`).join(', '))}">${s.classes.slice(0, 5).map((c, i) => { const r = 92 - i * 16, ring = `cx="160" cy="98" r="${r}" pathLength="100" stroke-width="7" transform="rotate(-90 160 98)"`; return `<circle class="t" ${ring} stroke-dasharray="75 100"/><circle class="g${c.slipping ? ' w' : ''}" ${ring} stroke-dasharray="${c.grade * .75} 100"/><text class="lb" x="152" y="${98 - r + 5}">${esc(c.name)} <tspan font-weight="600">${c.grade.toFixed(1)}</tspan></text>`; }).join('')}<text x="160" y="103" text-anchor="middle" font-size="24" font-weight="200">${esc(s.gpa)}</text><text x="160" y="119" text-anchor="middle" font-size="13" style="fill:var(--soft)">GPA</text></svg>`;
const steps = list => `<ol class="steps">${list.map(s => `<li class="${s.did ? 'did' : s.doing ? 'doing' : ''}">${esc(s.what)}<span>${esc(s.took || '')}</span></li>`).join('')}</ol>`;

// ---- panels
const PANELS = {
  setup: {title: 'Finish setting up', body: () => `<p>Vector can’t hear your talk key yet. Turn on <b>Vector</b> under Input Monitoring.</p><button data-tell="open_keys">Open that setting</button><p class="soft">Until then, hold the sphere or the space bar to talk.</p>`},
  today: {title: 'Today', big: true, empty: 'Your calendar, reminders and timers show up here once they’re connected.', body(d) {
    const t = minute(), next = d.find(e => mins(e.at) > t); if (!next) return '<p class="soft">Nothing left today.</p>';
    return `<div class="next">${countdown(mins(next.at) - t)}<div><strong>${esc(next.what)}</strong><span class="soft">${pretty(mins(next.at))}</span></div></div>` + d.filter(e => e !== next && mins(e.at) > t).map(e => row(e.what, pretty(mins(e.at)))).join(''); }},
  school: {title: 'School', big: true, empty: 'Grades, due dates and what-if grades show up here once StudentVUE and Schoology are connected.', body: d => arcs(d) + `<div class="few">${d.classes.slice(0, 4).map(c => `<span>${esc(c.name)}</span><span class="${c.slipping ? 'warn' : ''}">${c.grade.toFixed(1)}</span>`).join('')}</div>` + d.due.map(e => `<div>${row(e.what, e.when, e.soon ? 'warn' : 'soft')}${bar(e.done).replace('"bar"', '"bar due"')}</div>`).join('')},
  job: {title: 'What Vector’s doing', big: true, empty: 'Ask something and each step shows up here as it happens.', body: d => `<div><div style="font-size:19px;line-height:1.25">${esc(d.title)}</div><div class="soft">${esc(d.brain)}</div></div>${steps(d.steps)}` + (data('claude') == null ? '' : `<div>${row('Claude limit', `${data('claude')}% left`, '')}${bar(data('claude'), 10)}</div><span class="soft note" style="font-size:14px">At 10%, Qwen4 takes over and Vector tells you.</span>`)},
  talks: {title: 'Conversation', empty: 'What you say, and what Vector says back, shows up here.', body: d => d.slice(-3).map(t => `<div><div class="soft">${esc(t.you)}</div><div>${esc(t.say)}</div></div>`).join('')},
  messages: {title: 'Messages', empty: 'Texts and Gmail show up here once they’re connected.', body: d => d.map(m => `<div class="row"><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap"><b>${esc(m.who)}</b> ${esc(m.text)}</span><span class="soft">${esc(m.at)}</span></div>`).join('')},
  mac: {title: 'This Mac', empty: 'Checking…', body: d => `<div class="dials">${dial(d.memory, 'Memory', d.memory > 90)}${dial(d.cpu, 'CPU')}${dial(d.gpu, 'GPU')}${d.battery == null ? '' : dial(d.battery, 'Battery', d.battery < 15)}</div>`},
  music: {title: 'Music', body: d => `<div class="row"><span>${esc(d.title)}<br><span class="soft">${esc(d.by)}</span></span><span class="eq" style="width:58px">${Array.from({length: 9}, (_, i) => `<i style="animation-duration:${.5 + (i * 37 % 50) / 70}s"></i>`).join('')}</span></div>${bar(d.done)}`},
};
const shell = id => `<section class="panel${PANELS[id].big ? ' big' : ''}" id="p-${id}" aria-labelledby="h-${id}"><div class="bg"></div><svg class="fr" aria-hidden="true"><path class="a" pathLength="100"/><path class="b" pathLength="100"/></svg><i class="pin"></i><header><h2 id="h-${id}">${PANELS[id].title}</h2><span class="meta"></span></header><div class="body"></div></section>`;
const plain = (title, html, cls = 'c12', meta = '') => `<section class="panel ${cls}"><div class="bg"></div><svg class="fr" aria-hidden="true"><path class="a" pathLength="100"/><path class="b" pathLength="100"/></svg><header><h2>${title}</h2><span class="meta">${meta}</span></header><div class="body">${html}</div></section>`;
const overlay = () => body.classList.contains('overlay');
function fit() {  // in a short window panels get tighter, then the least important ones step aside
  for (const side of all('.side')) {
    const list = all('.panel', side); list.forEach(p => p.hidden = false); side.classList.remove('tight', 'tighter'); if (innerWidth <= 980) continue;
    const room = side.clientHeight, over = () => { const on = list.filter(p => !p.hidden); return on.reduce((n, p) => n + p.offsetHeight + 14, -14) > room; };
    for (const c of ['tight', 'tighter']) if (over()) side.classList.add(c); for (const id of ['music', 'messages', 'talks', 'mac', 'school']) { if (!over()) break; const p = list.find(p => p.id === `p-${id}`); if (p && list.filter(p => !p.hidden).length > 1) p.hidden = true; }
  }
}
function wanted() {
  const has = k => data(k) && (!Array.isArray(data(k)) || data(k).length);
  if (overlay()) return [['today', 'school', 'talks'].filter(k => has(k) && (k !== 'talks' || !has('school'))), ['job', 'messages', 'mac'].filter(has)];
  return [[...(bridge && !live.keys ? ['setup'] : []), 'today', 'school'], ['job', has('messages') || !has('talks') ? 'messages' : 'talks', 'mac', ...(has('music') ? ['music'] : [])]];
}
function fill(id) {
  const p = $(`#p-${id}`); if (!p) return; const d = PANELS[id].empty || data(id) != null ? data(id) : {}, empty = d == null || Array.isArray(d) && !d.length;
  const html = empty ? `<div class="none"><p>${PANELS[id].empty}</p></div>` : PANELS[id].body(d); if (p.html !== html) $('.body', p).innerHTML = p.html = html;
  $('.meta', p).textContent = !empty && sample() && live[id] == null && ['today', 'school', 'job', 'messages'].includes(id) ? 'Sample' : '';
}
function layout(show = true) {
  const [l, r] = wanted(), key = [l, r].join(); if (layout.key !== key) { layout.key = key; $('#left').innerHTML = l.map(shell).join(''); $('#right').innerHTML = r.map(shell).join(''); [...l, ...r].forEach(fill); all('#stage [data-name=home] .panel').forEach(p => sizes.observe(p)); if (show && booted) reveal($('[data-name=home]')); }
  else [...l, ...r].forEach(fill);
  fit();
}
function frame(p) {
  const w = p.offsetWidth, h = p.offsetHeight, c = 16; if (!w) return;
  all('.fr path', p).forEach(x => x.setAttribute('d', `M${c} .5H${w - .5}V${h - c}L${w - c} ${h - .5}H.5V${c}Z`));
}
const sizes = new ResizeObserver(list => { list.forEach(e => frame(e.target)); wires(); });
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
function wires() {
  const {x, y, r} = holo.goal, far = r * 2.16, count = {}; let html = '';
  const draw = (d, ex, ey) => { html += `<path pathLength="1" d="${d}"/><path class="go" pathLength="1" d="${d}"/><circle cx="${ex.toFixed(1)}" cy="${ey.toFixed(1)}" r="2.4"/>`; };
  if (overlay()) for (const p of pins()) { if (!p.x) continue; const side = p.x < x ? -1 : 1, i = count[side] = (count[side] ?? -1) + 1, ey = y - 26 + i * 22, ex = x + side * Math.sqrt(far * far - (ey - y) ** 2), bend = p.x - side * (44 - i * 13); draw(`M${p.x.toFixed(1)} ${p.y.toFixed(1)}H${bend.toFixed(1)}V${(ey - 12).toFixed(1)}l${-side * 12} 12H${ex.toFixed(1)}`, ex, ey); }
  else if (innerWidth > 980) for (const p of pins()) { if (!p.x) continue; const side = p.x < x ? -1 : 1, a = Math.atan2(p.y - y, p.x - x), ex = x + Math.cos(a) * far, ey = y + Math.sin(a) * far, bend = p.x - side * Math.max(14, Math.abs(p.x - ex) * .35); if ((ex - p.x) * side > -12) continue; draw(`M${p.x.toFixed(1)} ${p.y.toFixed(1)}H${bend.toFixed(1)}L${ex.toFixed(1)} ${ey.toFixed(1)}`, ex, ey); }
  $('#wires').innerHTML = html;
}
function focus(id) { focused = id; all('.panel').forEach(p => p.classList.toggle('busy', p.id === `p-${id}`)); }

// ---- the sphere
function place(jump) {
  const box = $('.screen:not([hidden]) .corebox')?.getBoundingClientRect(); if (!box || !box.width) return;
  const r = overlay() ? 92 : Math.min(box.width / 3.5, box.height / 2.9), x = box.x + box.width / 2, y = box.y + box.height / 2;
  holo.at(x, y, r, jump); Object.assign($('#core').style, {left: `${x - r * 1.15}px`, top: `${y - r * 1.15}px`, width: `${r * 2.3}px`, height: `${r * 2.3}px`}); wires();
}
let mx = 0, my = 0, tx = 0, ty = 0;
addEventListener('pointermove', e => { if (still || choices.calm || e.pointerType === 'touch') return; tx = e.clientX / innerWidth * 2 - 1; ty = e.clientY / innerHeight * 2 - 1; holo.mouse = {x: tx, y: ty}; });
(function loop() {
  requestAnimationFrame(loop);
  if (Math.abs(tx - mx) + Math.abs(ty - my) > .004) { mx += (tx - mx) * .07; my += (ty - my) * .07; body.style.setProperty('--mx', mx.toFixed(3)); body.style.setProperty('--my', my.toFixed(3)); if (screen === 'home') wires(); }
  if (loop.n = (loop.n | 0) + 1, loop.n % 3) return;
  const talking = /thinking|speaking|working/.test(live.state), old = new Map(holo.beams.map(b => [b.id, b.on]));
  holo.beams = innerWidth > 980 && !overlay() ? pins().map(p => { const goal = p.id === focused ? 1 : p.id === 'job' && (talking || sample()) ? .5 : talking ? .22 : 0, on = old.get(p.id) || 0; return {...p, on: on + (goal - on) * .14}; }) : [];
})();

// ---- words
function speak(text, you) { all('.words').forEach(w => { if (you !== undefined) $('.you', w).textContent = you; const s = $('.say', w); if (still || !text) s.textContent = text || ''; else s.innerHTML = text.split(' ').map((x, i) => `<i style="animation-delay:${Math.min(i * 45, 900)}ms">${esc(x)} </i>`).join(''); }); }
function rest() { if (live.state === 'idle' && !overlay() && (!live.note || /^(Ready|Waking up)$/.test(live.note))) speak(greeting(), ''); }

// ---- the top of the screen
function top() {
  const t = clock(); $('#clock').textContent = t.toLocaleTimeString('en-US', {hour: 'numeric', minute: '2-digit'}); $('#date').textContent = t.toLocaleDateString('en-US', {weekday: 'long', month: 'long', day: 'numeric'});
  const dot = (label, cls = '') => `<span class="${cls}">${label}</span>`;
  $('#status').innerHTML = (sample() ? dot('Sample day', 'warn') : '') + dot(live.state === 'loading' && bridge ? `Waking up ${esc(live.brain)}` : `${esc(live.brain)} ready`, live.state === 'loading' && bridge ? 'off' : '') + dot(!bridge || live.claude_on ? 'Claude ready' : 'Claude not connected', !bridge || live.claude_on ? '' : 'off');
  const s = $('#scale'), w = s.clientWidth, h = 58, now = minute(), per = w / 480, x = m => (m - now) * per + w * .32; if (!w) return; let out = '';
  for (let m = Math.ceil((now - 170) / 10) * 10; m < now + 340; m += 10) { const hour = m % 60 === 0; out += `<line x1="${x(m).toFixed(1)}" x2="${x(m).toFixed(1)}" y1="${hour ? 20 : 25}" y2="32" stroke-opacity="${hour ? .9 : .35}"/>`; const gap = x(m) - x(now); if (hour && (gap < -62 || gap > 28)) out += `<text x="${x(m).toFixed(1)}" y="13" text-anchor="middle">${pretty((m + 1440) % 1440).replace(':00', '')}</text>`; }
  const events = (data('today') || []).map(e => ({...e, x: x(mins(e.at))})).filter(e => e.x > 0 && e.x < w);
  events.forEach((e, i) => { const fits = ((events[i + 1]?.x ?? w) - e.x - 22) / 7.2 | 0; out += `<path d="M${e.x} 34l5 8h-10z" fill="var(--ice)"/>`; if (fits > 5) out += `<text class="ev" x="${e.x + 10}" y="50">${esc(e.what.length > fits ? `${e.what.slice(0, fits - 1).trim()}…` : e.what)}</text>`; });
  s.innerHTML = out + `<line x1="${x(now)}" x2="${x(now)}" y1="4" y2="54" stroke-width="2"/><text class="ev" x="${x(now)}" y="0" dy="13" dx="-8" text-anchor="end">Now</text>`;
}

// ---- the other screens
const aside = (title, text, extra = '') => `<div class="aside"><div class="corebox"></div><h1>${title}</h1><p class="soft">${text}</p>${extra}<div class="words" aria-live="polite"><p class="you"></p><p class="say"></p></div></div>`;
const RUNGS = ['Qwen4', 'Opus 5.6, medium', 'Opus 5.6, high', 'Opus 5.6, max'];
const NODES = {you: [80, 200, 'You ask', 'Talk key or sphere'], ears: [235, 200, 'It hears you', 'On this Mac'], pick: [400, 200, 'Picks a brain', 'A step up, always'], qwen: [600, 74, 'Qwen4', 'Really easy things'], claude: [600, 318, 'Claude', 'Everything else'], safe: [785, 200, 'Safety check', 'Risky? Asks you'], hands: [940, 200, 'Does it', 'Apps, web, plug-ins'], out: [1100, 200, 'Tells you', 'Voice and panels'], inbox: [80, 430, 'A text comes in', 'Or Gmail, a reminder'], list: [400, 430, 'Your alert list', 'Who matters']};
const EDGES = {'you-ears': 'M108 200H207', 'ears-pick': 'M263 200H372', 'pick-qwen': 'M428 200C505 200 495 74 572 74', 'pick-claude': 'M428 200C505 200 495 318 572 318', 'qwen-safe': 'M628 74C705 74 690 200 757 200', 'claude-safe': 'M628 318C705 318 690 200 757 200', 'safe-hands': 'M813 200H912', 'hands-out': 'M968 200H1072', 'qwen-out': 'M628 74H1060Q1100 74 1100 114V172', 'claude-out': 'M628 318H1130Q1172 318 1172 276V242Q1172 200 1128 200', 'inbox-list': 'M108 430H372', 'list-out': 'M428 430H1150Q1192 430 1192 388V242Q1192 200 1128 200'};
const WORKS = ['you', 'ears', 'qwen', 'out'];
const TRIES = [
  {ask: 'What’s 15% of 80?', path: 'you ears pick qwen out', need: 0, pick: 0, log: ['You hold the talk key and ask.', 'Your voice becomes text on this Mac.', 'That’s really easy, so it stays here.', 'Qwen4 works it out.', '“Twelve.”']},
  {ask: 'Explain this chem problem', path: 'you ears pick claude out', need: 0, pick: 1, log: ['You hold the talk key and ask.', 'Your voice becomes text on this Mac.', 'It’s a bit harder, so it goes to Claude.', 'Opus 5.6 on medium works through it.', 'Vector explains it out loud and shows the steps.']},
  {ask: 'Make a chapter 9 study guide', path: 'you ears pick claude safe hands out', need: 1, pick: 2, log: ['You hold the talk key and ask.', 'Your voice becomes text on this Mac.', 'Medium would do, so Vector picks high.', 'Claude reads your notes and writes the guide. Vector talks you through it.', 'Making a new doc is safe, so there’s no need to ask.', 'It saves the guide to your Google Docs.', '“Your study guide is ready.”']},
  {ask: 'Email my teacher about the lab', path: 'you ears pick claude safe hands out', need: 0, pick: 1, log: ['You hold the talk key and ask.', 'Your voice becomes text on this Mac.', 'Writing to a teacher matters, so it goes to Claude.', 'Claude drafts the email.', 'Sending is risky, so Vector reads it to you and waits for a yes.', 'You say yes, and it sends from your Gmail.', '“Sent to Ms. Rivera.”']},
  {ask: 'Submit my essay', path: 'you ears pick qwen safe', need: 0, pick: 0, halt: true, log: ['You hold the talk key and ask.', 'Your voice becomes text on this Mac.', 'Opening a page is really easy.', 'Qwen4 finds the assignment page.', 'It stops here. You always press Submit yourself.']},
  {ask: 'Mom texts you', path: 'inbox list out', log: ['A text arrives. It’s read on this Mac and never sent to Claude.', 'Mom is in Family, so your list says to read it out loud.', '“Mom says, dinner at seven?”']},
  {ask: 'Claude drops under 10%', path: 'you ears pick qwen out', need: 1, pick: 0, log: ['You ask for something hard.', 'Your voice becomes text on this Mac.', 'Less than 10% of your Claude limit is left.', 'Qwen4 takes over until the limit resets.', '“Claude is nearly used up, so I’m on Qwen4 for now.”']}];
const DO = {read: 'Read it out loud', name: 'Say who it’s from', card: 'Show a silent card', ignore: 'Ignore it'}, APPS = {any: 'Any app', texts: 'Texts only', gmail: 'Gmail only'}, DAYS = ['S', 'M', 'T', 'W', 'T', 'F', 'S'], DAYNAMES = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const pickOne = (id, options, now, extra = '') => `<select id="${id}" ${extra}>${Object.entries(options).map(([k, v]) => `<option value="${esc(k)}"${k === now ? ' selected' : ''}>${esc(v)}</option>`).join('')}</select>`;
const toggle = (key, label) => `<button class="switch" role="switch" data-toggle="${key}" aria-checked="${!!choices[key]}" aria-label="${label}"></button>`;

const CONNECTIONS = [['Qwen4', 'Easy questions, on this Mac', ''], ['Claude', 'Everything else', 'Next'], ['Mac control', 'Apps, Finder, screenshots', 'Phase 2'], ['StudentVUE and Schoology', 'Grades and assignments', 'Phase 3'], ['Google Docs, Drive and Gmail', 'Finished work and email', 'Phase 4'], ['Messages, WhatsApp and Instagram', 'Read on this Mac only', 'Phase 4'], ['Spotify, YouTube and GitHub', 'Music, videos and code', 'Phase 4']];
const SAFETY = [['Never, even if you ask', 'Passwords and banking. Deleting for good. Submitting schoolwork.'], ['Asks you first', 'Sending, deleting, buying and changing accounts.'], ['Claude never sees', 'Your texts, passwords, or any app you block.'], ['Stops everything', bridge ? 'Control Escape, the Stop button, or saying “stop”.' : 'The Stop button, or saying “stop”.']];

const SCREENS = {
  school() {
    const s = data('school'); if (!s) return aside('School', 'Grades, due dates and what-if grades.') + `<div class="main"><div class="cols">${plain('Not connected yet', '<div class="none"><p>This fills in once StudentVUE and Schoology are connected. You’ll type each login once, into Vector on this Mac, and no AI ever sees it.</p><button data-toggle="sample">See it with sample data</button></div>')}</div></div>`;
    const t = s.test, need = goal => Math.ceil((goal - t.now * (1 - t.weight)) / t.weight);
    return aside('School', `${s.due.filter(d => d.soon).length} things due tomorrow. GPA ${esc(s.gpa)}, unweighted.`) + `<div class="main"><div class="cols">
      ${plain('Grades', `<div class="scroll"><table style="min-width:440px"><thead><tr><th>Class</th><th>Grade</th><th>Lately</th><th>Last score</th></tr></thead><tbody>${s.classes.map(c => `<tr><th scope="row">${esc(c.name)}</th><td class="${c.slipping ? 'warn' : ''}" style="font-size:21px;font-weight:300">${c.grade.toFixed(1)}</td><td>${spark(c.trend, c.slipping)}</td><td class="soft">${esc(c.last)}</td></tr>`).join('')}</tbody></table></div>`, 'big c7', live.school ? '' : 'Sample')}
      ${plain(`What if, in ${esc(t.name)}`, `<label for="score">Your next test: <b id="scoreword">92</b> out of 100</label><input type="range" id="score" min="0" max="100" value="92"><div class="row"><span class="big1" id="result"></span><span class="soft">Now ${t.now}%</span></div><p id="verdict"></p>${row('To get an A', `${need(90)} or better`, '')}${row('To keep a B', `${need(80)} or better`, '')}`, 'big c5')}
      ${plain('This week', `<div class="scroll"><div style="display:grid;grid-template-columns:repeat(5,minmax(92px,1fr));gap:12px;min-width:510px;font-size:14px">${s.week.map(([day, ...list], i) => `<div style="border-top:2px solid ${i ? 'var(--line)' : 'var(--ice)'};padding-top:8px;display:flex;flex-direction:column;gap:7px"><b>${esc(day)}</b>${list.map(x => `<div class="${x[0] === '!' ? 'warn' : ''}">${esc(x.replace('!', ''))}</div>`).join('')}</div>`).join('')}</div></div>`, 'c7')}
      ${plain('What Vector noticed', s.noticed.map(n => `<div>${esc(n[0])}<br><span class="soft">${esc(n[1])}</span></div>`).join(''), 'c5')}</div></div>`; },
  workflow: () => aside('How it works', 'Pick something, and watch where it goes.') + `<div class="main"><div class="cols">
      ${plain('One request, start to finish', `<div class="chips">${TRIES.map((t, i) => `<button data-try="${i}" aria-pressed="false">${t.ask}</button>`).join('')}</div>
        <div class="scroll"><svg id="flow" viewBox="0 0 1210 520" role="img" aria-label="You ask, Vector hears you and picks Qwen4 or Claude, checks that it is safe, does it, then tells you. Texts go through your alert list instead.">${Object.entries(EDGES).map(([k, d]) => `<path class="e" id="e-${k}" d="${d}"/>`).join('')}${Object.entries(NODES).map(([k, [x, y, a, b]]) => `<g class="n${WORKS.includes(k) ? '' : ' later'}" id="n-${k}"><circle class="o" cx="${x}" cy="${y}" r="36"/><circle cx="${x}" cy="${y}" r="27"/><circle class="d" cx="${x}" cy="${y}" r="7"/><text x="${x}" y="${y + 58}">${a}</text><text class="s" x="${x}" y="${y + 77}">${b}</text></g>`).join('')}<circle class="p" r="6" opacity="0"/></svg></div>
        <p class="soft">Solid rings work today. Dashed rings are still to build.</p>`, 'big c12')}
      ${plain('Step by step', '<ol class="steps" id="log"><li>Pick something above.</li></ol>', 'c7')}
      ${plain('Which brain it picks', `<div class="rungs">${RUNGS.map((r, i) => `<div data-rung="${i}">${r}</div>`).join('')}</div><p id="why" class="soft">Vector works out what a job needs, then goes one step higher.</p>`, 'c5')}
      ${plain('Your rules', [['Really easy things', 'Qwen4, on this Mac'], ['Everything else', 'Claude, from Opus 5.6 medium up'], ['Under 10% of your Claude limit', 'Qwen4 takes over and tells you'], ['Long jobs', 'Vector talks you through them'], ['Finished work', 'Saved to Google Docs'], ['Passwords, banking, permanent deletes, submitting schoolwork', 'Never']].map(r => row(...r)).join(''), 'c12')}</div></div>`,
  alerts: () => aside('Alerts', 'Who can interrupt you, and what Vector does about it. Names stay on this Mac.', bridge ? '<p class="soft">Texts, Gmail and reminders aren’t connected yet. Your list is saved and ready for them.</p>' : '<p class="soft">These names are samples.</p>') + `<div class="main"><div class="cols">
      ${plain('Who matters, and what to do', `<div class="scroll"><table class="rules" style="min-width:${520 + alerts.situations.length * 150}px"><thead><tr><th>Group</th><th>People</th>${alerts.situations.map(s => `<th>${esc(s.name)}${s.from ? `<br><span class="soft">${pretty(mins(s.from))} to ${pretty(mins(s.to))}</span>` : ''}</th>`).join('')}</tr></thead><tbody>${alerts.groups.map((g, i) => `<tr><th scope="row">${esc(g.name)}${g.fixed ? '' : `<br><button data-act="drop-group" data-i="${i}" class="slight" aria-label="Remove ${esc(g.name)}">Remove</button>`}</th><td>${g.fixed ? `<span class="soft" style="display:block;padding-top:12px">${g.id === 'reminders' ? 'From your reminders and timers' : 'Anyone not listed above'}</span>` : `<div class="people">${g.people.map((p, k) => `<button data-act="drop-person" data-i="${i}" data-k="${k}" aria-label="Remove ${esc(p)}">${esc(p)} ×</button>`).join('')}<input id="add-${esc(g.id)}" data-act="person" data-i="${i}" placeholder="Add a name" aria-label="Add a name to ${esc(g.name)}"></div><div style="margin-top:8px;max-width:170px">${pickOne(`apps-${esc(g.id)}`, APPS, g.apps, `data-act="apps" data-i="${i}" aria-label="Which apps for ${esc(g.name)}"`)}</div>`}</td>${alerts.situations.map(s => `<td>${pickOne(`do-${esc(g.id)}-${esc(s.id)}`, DO, g.do[s.id] || g.do.any, `data-act="do" data-i="${i}" data-s="${esc(s.id)}" aria-label="${esc(g.name)}, ${esc(s.name)}"`)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
        <form data-form="group" class="chips"><input id="newgroup" placeholder="New group, like Cousins" aria-label="New group"><button>Add group</button></form>`, 'big c12')}
      ${plain('Situations', `<p class="soft">Give your list different rules at certain times, like during class or late at night.</p>${alerts.situations.filter(s => s.id !== 'any').map(s => `<div class="row" style="align-items:center"><span>${esc(s.name)}<br><span class="soft">${s.days.map(d => DAYNAMES[d].slice(0, 3)).join(', ')}, ${pretty(mins(s.from))} to ${pretty(mins(s.to))}</span></span><button data-act="drop-situation" data-s="${esc(s.id)}">Remove</button></div>`).join('')}
        <form data-form="situation" class="when"><label>Name<input id="sitname" placeholder="In class" style="width:150px"></label><label>From<input type="time" id="sitfrom" value="08:00"></label><label>To<input type="time" id="sitto" value="15:00"></label><div class="days" role="group" aria-label="Days">${DAYS.map((d, i) => `<button type="button" data-day="${i}" aria-pressed="${i > 0 && i < 6}" aria-label="${DAYNAMES[i]}">${d}</button>`).join('')}</div><button>Add situation</button></form>`, 'c7')}
      ${plain('Try it', `<form data-form="try" class="when"><label>From${pickOne('trywho', Object.fromEntries([...alerts.groups.flatMap(g => (g.people || []).map(p => [p, p])), ['Reminder', 'A reminder'], ['Someone else', 'Someone else']]), null)}</label><label>In${pickOne('tryapp', {Messages: 'Messages', WhatsApp: 'WhatsApp', Instagram: 'Instagram', Gmail: 'Gmail'}, 'Messages')}</label><label style="flex:1 1 100%">Message<input id="trytext" value="Dinner at 7?"></label><button>Send a test</button></form><p id="tried" class="soft" aria-live="polite"></p>`, 'c5')}</div></div>`,
  controls: () => { const line = (a, b, c) => `<div class="line"><div>${a}<p>${b}</p></div><div class="do">${c}</div></div>`;
    return aside('Controls', 'Changes are saved right away.') + `<div class="main"><div class="cols">${plain('On your screen',
      line('Panels over your desktop', 'They fade in when you talk and fade out when Vector’s done. You can also say “panels off” or “panels on”.', toggle('panels', 'Panels over your desktop')) +
      line('Orb', 'It’s always there. Choose its corner.', pickOne('corner', {bottom_right: 'Bottom right', bottom_left: 'Bottom left', top_right: 'Top right', top_left: 'Top left'}, choices.corner, 'data-choice="corner" aria-label="Orb corner"')) +
      line('Calmer motion', 'Turns off the depth effect, the text effect and the moving edges.', toggle('calm', 'Calmer motion')) +
      (bridge ? line('Sample data', 'Fills every panel with a made-up school day, so you can see the finished look.', toggle('sample', 'Sample data')) : ''), 'big c7')}
      ${plain('How it talks', line('Call you by name', 'Used now and then, not in every sentence.', toggle('use_name', 'Call you by name')) + line('Your name', 'Try Sir or Boss if you like.', `<input id="name" data-choice="name" value="${esc(choices.name)}" placeholder="Type a name" style="width:140px" aria-label="Your name">`) + line('Sounds', 'Soft chimes when it starts listening, hears you or has an alert.', toggle('sounds', 'Sounds')), 'big c5')}
      ${plain('Connections', CONNECTIONS.map(([a, b, c]) => `<div class="row"><span>${a}<br><span class="soft">${b}</span></span><span class="${c ? 'soft' : ''}">${c || (a === 'Claude' && live.claude_on ? 'Ready' : 'Working now')}</span></div>`).join(''), 'c7')}
      ${plain('Safety', SAFETY.map(([a, b]) => `<div><span class="soft">${a}</span><br>${b}</div>`).join(''), 'c5')}
      ${bridge ? plain('Keys', line('Talk key', live.keys ? 'Hold Right Option anywhere on your Mac.' : 'macOS hasn’t allowed it yet. Turn on Vector under Input Monitoring.', live.keys ? '<span class="soft">On</span>' : '<button data-tell="open_keys">Open that setting</button>') + line('Stop everything', 'Press Control Escape at any time.', '<span class="soft">Control Escape</span>'), 'c12') : ''}</div></div>`; },
};
function draw(name) { const s = $(`[data-name=${name}]`); if (SCREENS[name]) { s.innerHTML = SCREENS[name](); all('.panel', s).forEach(p => sizes.observe(p)); if (name === 'school') grade(); if (name === 'alerts') all('input', s).forEach(i => i.classList.add('t')); } }
function redraw(name) { const at = $('.main', $(`[data-name=${name}]`))?.scrollTop, on = document.activeElement?.id; draw(name); all('.panel', $(`[data-name=${name}]`)).forEach(p => { frame(p); p.classList.add('on'); }); const m = $('.main', $(`[data-name=${name}]`)); if (m) m.scrollTop = at || 0; if (on) document.getElementById(on)?.focus(); place(); }
function go(name) {
  if (!nav[name]) return; screen = name; clearTimeout(run.timer); run.id = (run.id | 0) + 1; draw(name);
  all('.screen').forEach(s => s.hidden = s.dataset.name !== name); all('#nav [data-go]').forEach(b => b.setAttribute('aria-current', b.dataset.go === name)); scrollTo(0, 0);
  place(); reveal($(`[data-name=${name}]`), 90); if (name === 'home') { speak(live.note || '', live.note && live.talks.at(-1)?.you || ''); rest(); } else speak('', ''); if (name === 'workflow') setTimeout(() => screen === 'workflow' && run(2), still ? 0 : 900);
}
function grade() {
  const input = $('#score'); if (!input) return; const t = data('school').test, v = +input.value, r = t.now * (1 - t.weight) + v * t.weight;
  $('#scoreword').textContent = v; $('#result').textContent = `${r.toFixed(1)}%`; $('#verdict').textContent = r >= 90 ? 'That’s an A.' : r >= 80 ? `Still a B, ${(90 - r).toFixed(1)} points from an A.` : `That drops you to a ${r >= 70 ? 'C' : r >= 60 ? 'D' : 'F'}.`; $('#verdict').className = r < 80 ? 'warn' : '';
}
function run(i) {
  const t = TRIES[i], path = t.path.split(' '), dot = $('#flow .p'); if (!dot) return; clearTimeout(run.timer); const id = run.id = (run.id | 0) + 1;
  all('[data-try]').forEach((b, k) => b.setAttribute('aria-pressed', k === i)); all('#flow .lit,#flow .halt').forEach(e => e.classList.remove('lit', 'halt')); $('#log').innerHTML = ''; dot.setAttribute('opacity', 0);
  all('.rungs div').forEach((r, k) => { r.className = k === t.pick ? 'pick' : k === t.need ? 'need' : ''; });
  $('#why').textContent = t.pick === undefined ? 'No brain needed. Your list decides.' : t.need > t.pick ? 'Claude is nearly used up, so Qwen4 fills in.' : t.need === t.pick ? 'Really easy, so it stays on Qwen4.' : `${RUNGS[t.need]} would do, so it picks ${RUNGS[t.pick]}.`;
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
  try() { const who = $('#trywho').value, app = who === 'Reminder' ? 'Reminders' : $('#tryapp').value, text = $('#trytext').value.trim(), {group, how} = decide(who, app); $('#tried').textContent = `${who === 'Someone else' ? 'They aren’t on your list' : `${who === 'Reminder' ? 'It' : who} is in ${group.name}`}, so Vector ${{read: 'reads it out loud', name: 'says who it’s from', card: 'shows a silent card', ignore: 'ignores it'}[how]}.`; tell('try', {who, app, text, how, say: how === 'read' ? who === 'Reminder' ? `Reminder. ${text}` : `${who} says, ${text}` : how === 'name' ? who === 'Reminder' ? 'You have a reminder.' : `${app === 'Gmail' ? 'Email' : 'Message'} from ${who}.` : ''}); },
};

// ---- what you press
function choose(key, value) { choices = {...choices, [key]: value}; body.classList.toggle('calm', !!choices.calm); tell('choice', {key, value}); if (key === 'sample') { layout.key = ''; top(); layout(); if (screen !== 'home' && screen !== 'controls') go(screen); } if (screen === 'controls') redraw('controls'); if (choices.calm) { tx = ty = 0; holo.mouse = {x: 0, y: 0}; } }
document.addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return; const d = b.dataset;
  if (d.go) go(d.go); else if (d.tell) tell(d.tell); else if (d.toggle) choose(d.toggle, !choices[d.toggle]); else if (d.try) run(+d.try); else if (d.day) b.setAttribute('aria-pressed', b.getAttribute('aria-pressed') !== 'true'); else if (d.act) act(b);
});
document.addEventListener('change', e => { const d = e.target.dataset; if (d.choice) choose(d.choice, e.target.value.trim()); else if (d.act && d.act !== 'person') act(e.target, e.target.value); });
document.addEventListener('input', e => { if (e.target.id === 'score') grade(); });
document.addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.dataset.act === 'person') { e.preventDefault(); act(e.target, e.target.value); } });
document.addEventListener('submit', e => { e.preventDefault(); const kind = e.target.dataset.form; if (kind) return FORMS[kind](e.target); const i = $('input', e.target), v = i.value.trim(); if (v) { i.value = ''; tell('ask', v); } });
let holding = false; const hold = on => { if (on !== holding) { holding = on; tell('talk', on); } }, core = $('#core');
core.addEventListener('pointerdown', e => { e.preventDefault(); core.setPointerCapture(e.pointerId); hold(true); }); for (const n of ['pointerup', 'pointercancel']) core.addEventListener(n, () => hold(false));
const typing = e => e.target.closest?.('input,select,textarea,[role=switch],nav button,.main button,form button');
addEventListener('keydown', e => { if (e.code === 'Space' && !typing(e)) { e.preventDefault(); if (!e.repeat) hold(true); } if (e.key === 'Escape') { tell('stop'); } }); addEventListener('keyup', e => { if (e.code === 'Space' && holding) { e.preventDefault(); hold(false); } }); addEventListener('blur', () => { hold(false); if (!over) holo.fps = 30; }); addEventListener('focus', () => holo.fps = 60);

// ---- what Vector says is happening
function step(what) { const t = live.turn; if (!t) return; const now = performance.now(), s = t.steps.at(-1); if (s?.what === what) return; if (s) { s.did = true; s.doing = false; s.took = `${((now - t.at) / 1000).toFixed(1)}s`; } if (what) t.steps.push({what, doing: true}); t.at = now; live.job = t; fill('job'); }
const HEAR = {
  state(name) {
    const was = live.state; live.state = holo.state = name; if (!/listening|speaking/.test(name)) holo.voice = 0;
    if (bridge) { if (name === 'listening') { live.turn = {title: 'Listening', brain: '', steps: [], at: performance.now()}; step('Listening to you'); } if (name === 'thinking') { if (was !== 'listening') live.turn = {title: 'Thinking', brain: live.brain, steps: [], at: performance.now()}; step('Turning your voice into text'); } if (/idle|stopped/.test(name)) step(null); }
    $('#wires').classList.toggle('busy', /thinking|speaking|working/.test(name)); if (name === 'stopped') setTimeout(() => { if (live.state === 'stopped') { live.state = holo.state = 'idle'; live.note = ''; rest(); } }, 1700);
    top(); if (name === 'idle' && was === 'loading') begin();
  },
  level(v) { holo.voice = v; },
  heard(text) { if (live.turn) { live.turn.title = text; live.turn.brain = `${live.brain}, on this Mac`; step(`${live.brain} is answering`); } live.talks = [...live.talks, {you: text, say: ''}].slice(-12); speak('', text); if (bridge) layout(); },
  caption(text) { if (bridge && text === 'Working it out') step('Working it out'); live.note = text; text === 'Ready' ? rest() : speak(text); },
  said(text) { step('Answering out loud'); const t = live.talks.at(-1); if (t) t.say += (t.say ? ' ' : '') + text; fill('talks'); },
  mac(d) { live.mac = d; fill('mac'); if (!$('#p-mac')) layout(); }, mode(m) { live.mode = m; }, brain(b) { live.brain = b; top(); }, keys(ok) { live.keys = ok; layout(); if (screen === 'controls') redraw('controls'); },
  choices(c) { const was = choices.sample; choices = {...choices, ...c}; body.classList.toggle('calm', !!choices.calm); top(); if (was !== choices.sample) layout.key = ''; layout(); if (screen === 'controls') redraw('controls'); },
  alerts(a) { alerts = a; if (screen === 'alerts') redraw('alerts'); }, screen: go,
  alert(a) { if (a.how === 'ignore') return; const c = document.createElement('div'); c.className = 'card'; c.innerHTML = `<section class="panel on"><div class="bg"></div><svg class="fr" aria-hidden="true"><path class="a" pathLength="100"/></svg><div style="padding:13px 16px"><div class="row"><b>${esc(a.who)}</b><span class="soft">${esc(a.app)}</span></div><div>${esc(a.text)}</div></div></section>`; $('#cards').append(c); frame($('.panel', c)); if (live.state === 'idle') { holo.state = 'alert'; setTimeout(() => { if (holo.state === 'alert') holo.state = live.state; }, 1600); } setTimeout(() => c.remove(), 8000); },
  // The panels over your desktop grow out of the orb, and shrink back into it.
  open(from) { body.classList.add('open'); layout.key = ''; layout(false); holo.start(); if (from) { holo.at(from.x, from.y, from.r, true); holo.formed = 1; } holo.glide = 7; place(); reveal($('[data-name=home]'), 70); },
  close(to) { body.classList.remove('open'); all('.panel').forEach(p => p.classList.remove('on')); $('#wires').classList.remove('on'); if (to) { holo.glide = 9; holo.at(to.x, to.y, to.r); } speak('', ''); },
  rest() { holo.stop(); }, setup(all_) { for (const [k, v] of Object.entries(all_)) k in HEAR ? HEAR[k](v) : live[k] = v; },
};
function hear(topic, value) { HEAR[topic]?.(value); } window.hear = hear;

// ---- start
// If this page is republished while you have it open, it comes back the way you left it.
const hot = window.claude?.hot;
hot?.snapshot(() => ({choices, alerts, screen, typed: $('#ask').value}));
function begin() { if (booted) return; booted = true; holo.form = 1; layout(); reveal($(`[data-name=${screen}]`), 170); setTimeout(rest, still ? 0 : 900); }
$('#nav').innerHTML = Object.entries(nav).map(([k, v]) => `<button data-go="${k}" aria-current="${k === 'home'}">${v}</button>`).join('') + '<button class="stop" data-tell="stop">Stop</button>';
function boot(left) {
if (left?.choices) { choices = {...choices, ...left.choices}; alerts = left.alerts; $('#ask').value = left.typed || ''; }
if (over) body.className = 'overlay'; if (window.VECTOR?.mac) body.classList.add('mac');
layout(false); top(); setInterval(() => { top(); for (const k of ['today']) fill(k); }, 5000);
const moved = () => { top(); fit(); place(!over); }; new ResizeObserver(moved).observe(body); addEventListener('scroll', () => place(true), {passive: true}); addEventListener('resize', moved);
place(true); holo.formed = 0; holo.form = bridge && !over ? .55 : 1; if (!over) holo.start();
if (!bridge) { live.state = holo.state = 'working'; setTimeout(() => { holo.state = 'idle'; HEAR.state('idle'); begin(); }, still ? 0 : 1300); $('.mid').insertAdjacentHTML('beforeend', '<p class="soft" style="font-size:14px">A preview that acts out a few questions. The real one is on your Mac.</p>'); const h = left?.screen || location.hash.slice(1); if (nav[h] && h !== 'home') setTimeout(() => go(h), still ? 0 : 1500); }
window.addEventListener('hashchange', () => go(location.hash.slice(1) || 'home'));
if (bridge) tell('ready');
}
hot?.ready ? hot.ready(boot) : boot(hot?.data);
}
