'use strict';
// Your second brain, drawn. Every note is a star, every link a thread of light, and you fly deeper as you zoom.
//
//   const map = MindMap(canvas, textCanvas, {pick(node) {}, open(node) {}, view(x, y, scale) {}});
//   map.load({nodes: [{id, name, kind, branch, day, facts}], links: [[from, to], …]});  // node 0 is you
//   map.pick(id); map.find('chem'); map.until(day); map.hide(new Set(['Music'])); map.fit(); map.start(); map.stop();

const FAR = 900;  // how strong the depth is: smaller is deeper

const MIND_PUT = `precision highp float;
uniform vec2 cam, view, tilt; uniform float zoom, T, born, ratio;
float come(float seed, float level) { float e = clamp(born*2. - level*.24 - seed*.3, 0., 1.); return 1. - pow(1. - e, 3.); }
vec4 put(vec3 p, float seed, float level) {
  float e = come(seed, level), k = max(1. - p.z*zoom/${FAR}., .04), s = zoom/k;
  vec2 q = (p.xy*e - cam)*s + tilt*p.z*zoom*.4;
  return vec4(q*2./view*vec2(1., -1.), s, smoothstep(.10, .34, k)*e);
}`;
const MIND_SHADERS = {
  stars: [`attribute vec4 a; attribute vec4 b; attribute float g; varying float v; varying vec3 c; varying float hot;
void main() { vec4 q = put(a.xyz, b.y, b.x); gl_Position = vec4(q.xy, 0., 1.); float beat = 1. + .10*sin(T*(1. + b.y) + b.y*50.);
  gl_PointSize = clamp(a.w*pow(q.z, .62)*beat*(.72 + .34*min(g, 2.2)), 3., 190.)*ratio; v = g*q.w*b.w; hot = b.z;
  c = mix(vec3(.30, .74, 1.), mix(vec3(.42, .90, 1.), vec3(.60, .66, 1.), step(.72, b.y)), .75); }`,
  `precision highp float; varying float v; varying vec3 c; varying float hot;
void main() { vec2 p = gl_PointCoord*2. - 1.; float d = dot(p, p), core = exp(-d*(30. - hot*14.)), halo = exp(-d*4.2)*(.22 + .20*hot)*(1. - smoothstep(.55, 1., d));
  float a = (core*1.5 + halo*1.35)*min(v, 1.8); gl_FragColor = vec4(mix(c, vec3(1.), min(1., core*(.55 + .5*hot)))*a, a*.85); }`],
  threads: [`attribute vec3 a; attribute vec4 b; attribute float g; varying float v, t, s;
void main() { vec4 q = put(a, b.x, b.y); gl_Position = vec4(q.xy, 0., 1.); t = b.z; s = b.w; v = g*q.w*b.w; }`,
  `precision highp float; uniform float T; varying float v, t, s;
void main() { float run = exp(-pow((fract(t - T*.11 + s*37.) - .5)*16., 2.)); float a = v*(1. + run*1.6); gl_FragColor = vec4(mix(vec3(.22, .68, .92), vec3(.75, .95, 1.), run*.6)*a, a*.55); }`],
  clouds: [`attribute vec4 a; attribute vec4 b; attribute float g; varying float v; varying vec3 c;
void main() { vec4 q = put(a.xyz, b.y, b.x); gl_Position = vec4(q.xy, 0., 1.); gl_PointSize = min(a.w*q.z, 900.)*ratio; v = min(g, 1.4)*q.w*b.w*(.85 + .15*sin(T*.5 + b.y*30.));
  c = mix(vec3(.08, .46, .78), mix(vec3(.10, .62, .80), vec3(.30, .34, .92), step(.66, b.y)), step(.33, b.y)); }`,
  `precision highp float; varying float v; varying vec3 c; void main() { vec2 p = gl_PointCoord*2. - 1.; float d = length(p), a = pow(max(0., 1. - d), 2.3)*v; gl_FragColor = vec4(c*a, a*.25); }`],
  beams: [`attribute vec3 a; attribute vec3 b; attribute vec4 e; varying vec2 u; varying float v; uniform float wide;
void main() { vec4 p = put(a, e.z, 0.), q = put(b, e.w, 0.); vec2 A = p.xy*view, B = q.xy*view, n = normalize(B - A + vec2(.0001, 0.)); n = vec2(-n.y, n.x);
  vec2 P = mix(A, B, e.x) + n*e.y*wide; gl_Position = vec4(P/view, 0., 1.); u = vec2(e.x, e.y); v = min(p.w, q.w); }`,
  `precision highp float; uniform float T; varying vec2 u; varying float v;
void main() { float run = exp(-pow((fract(u.x - T*.55) - .5)*7., 2.)), a = v*exp(-u.y*u.y*9.)*(.42 + run*.9); gl_FragColor = vec4(mix(vec3(.36, .84, 1.), vec3(1.), run*.75)*a, a*.8); }`],
};

function MindMap(canvas, text, on = {}) {
  const gl = canvas.getContext('webgl', {alpha: true, premultipliedAlpha: true, antialias: true}), pen = text.getContext('2d'); if (!gl) return null;
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches, programs = {};
  for (const [name, [vert, frag]] of Object.entries(MIND_SHADERS)) {
    const p = gl.createProgram();
    for (const [type, code] of [[gl.VERTEX_SHADER, MIND_PUT + vert], [gl.FRAGMENT_SHADER, frag]]) { const s = gl.createShader(type); gl.shaderSource(s, code); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(`${name}: ${gl.getShaderInfoLog(s)}`); gl.attachShader(p, s); }
    ['a', 'b', name === 'beams' ? 'e' : 'g'].forEach((n, i) => gl.bindAttribLocation(p, i, n)); gl.linkProgram(p); const at = {};
    for (let i = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i--;) { const u = gl.getActiveUniform(p, i).name; at[u] = gl.getUniformLocation(p, u); } programs[name] = {p, at};
  }
  const buffers = Object.fromEntries(['stars', 'glow', 'threads', 'lit', 'beams', 'clouds', 'haze'].map(n => [n, gl.createBuffer()]));
  let nodes = [], links = [], near = [], order = [], now = new Float32Array(0), want = now, lit = now, W = 0, H = 0, ratio = 1, running = false, frame = 0, last = 0, T = 0, born = 0, beamCount = 0, rays = [], clouds = [], haze = new Float32Array(0);
  let picked = -1, hovered = -1, matches = null, limit = Infinity, away = new Set(), glide = 9, moved = true, lively = 0;
  const cam = {x: 0, y: 0, zoom: .4}, goal = {x: 0, y: 0, zoom: .4}, tilt = {x: 0, y: 0}, lean = {x: 0, y: 0}, room = {left: 0, right: 0, top: 0, bottom: 0};

  // ---- where everything goes. Big things push each other apart, and small things gather around what they belong to like dandelion seeds.
  function arrange() {
    const rand = (seed => () => (seed = Math.imul(seed ^ seed >>> 15, seed | 1), seed ^= seed + Math.imul(seed ^ seed >>> 7, seed | 61), ((seed ^ seed >>> 14) >>> 0) / 4294967296))(7);
    near = nodes.map(() => []); links.forEach(([a, b]) => { near[a].push(b); near[b].push(a); });
    nodes.forEach((n, i) => { n.i = i; n.deg = near[i].length; n.seed = rand(); n.kids = []; n.level = i === 0 ? 0 : n.kind === 'branch' ? 1 : n.deg > 4 ? 2 : 3; });
    for (const n of nodes) if (n.i) n.up = near[n.i].filter(j => nodes[j].level < n.level).sort((a, b) => nodes[b].level - nodes[a].level || nodes[b].deg - nodes[a].deg)[0];
    for (let left = nodes.filter(n => n.i && n.up === undefined), was = -1; left.length && left.length !== was;) { was = left.length; left = left.filter(n => { const j = near[n.i].find(j => j && nodes[j].up !== undefined); if (j !== undefined) n.up = nodes[j].level < 3 ? j : nodes[j].up; return j === undefined; }); }
    for (const n of nodes) if (n.i) nodes[n.up ??= 0].kids.push(n.i);  // a note with no bigger neighbour sits with whatever it's linked to
    const big = nodes.filter(n => n.level < 3), hubs = big.filter(n => n.level === 1);
    big.forEach(n => { const seeds = n.kids.filter(k => nodes[k].level === 3).length; n.r = 12 + 8.4 * Math.sqrt(seeds); });
    hubs.sort((a, b) => b.kids.length - a.kids.length).forEach((n, i) => { const a = i * 2.399963 + .5, r = 250 + 62 * Math.sqrt(i * 3); n.x = Math.cos(a) * r * 1.25; n.y = Math.sin(a) * r * .86; });
    nodes[0].x = nodes[0].y = 0;
    big.filter(n => n.level === 2).forEach((n, i) => { const u = nodes[n.up], a = i * 2.399963, r = 70 + 26 * Math.sqrt(i % 23); n.x = (u.x || 0) * 1.12 + Math.cos(a) * r; n.y = (u.y || 0) * 1.12 + Math.sin(a) * r; });
    const ties = []; links.forEach(([a, b]) => { if (nodes[a].level < 3 && nodes[b].level < 3) ties.push([nodes[a], nodes[b]]); });
    for (let step = 0; step < 220; step++) {
      const cool = 1 - step / 220;
      for (let i = 0; i < big.length; i++) for (let j = i + 1; j < big.length; j++) {
        const a = big[i], b = big[j], dx = b.x - a.x || .01, dy = b.y - a.y || .01, d = Math.hypot(dx, dy), gap = a.r + b.r + (a.level + b.level < 3 ? 95 : 26); if (d > gap * 1.9) continue;
        const push = d < gap ? (gap - d) * .5 : (gap * 1.9 - d) * .02 * cool, x = dx / d * push, y = dy / d * push; if (a.i) { a.x -= x; a.y -= y; } if (b.i) { b.x += x; b.y += y; }
      }
      for (const [a, b] of ties) { const own = b.up === a.i || a.up === b.i, dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1, rest = a.r + b.r + (own ? (a.i && b.i ? 46 : 190) : 260), pull = (d - rest) * (own ? .06 : .004) * cool, x = dx / d * pull, y = dy / d * pull; if (a.i) { a.x += x; a.y += y; } if (b.i) { b.x -= x; b.y -= y; } }
    }
    const wide = Math.max(1, Math.min(1.75, (canvas.clientWidth - room.left - room.right) / Math.max(200, canvas.clientHeight - room.top - room.bottom))); for (const n of big) n.x *= Math.pow(wide, .92);
    for (const n of big) { n.z = n.level === 0 ? 0 : n.level === 1 ? 14 : -10 + 46 * (n.seed - .5); let k = 0; for (const c of n.kids) { const m = nodes[c]; if (m.level < 3) continue; const a = k * 2.399963 + n.seed * 6, r = (n.level < 2 ? 34 : 17) + 8.4 * Math.sqrt(k + .6) + m.seed * 5; m.x = n.x + Math.cos(a) * r; m.y = n.y + Math.sin(a) * r; m.z = n.z - 26 + 92 * (m.seed - .35); k++; } }
    nodes.forEach(n => { n.size = n.level === 0 ? 0 : n.level === 1 ? 62 + Math.min(30, n.kids.length) : n.level === 2 ? 31 + Math.min(20, n.deg * .8) : 13 + Math.min(6, (n.facts || 1) * .9); });
    order = nodes.filter(n => n.i).sort((a, b) => a.level - b.level || b.deg - a.deg || b.size - a.size).map(n => n.i);
  }

  function load(d) {
    nodes = d.nodes.map(n => ({...n})); links = d.links.filter(([a, b]) => a !== b && nodes[a] && nodes[b]); arrange(); picked = hovered = -1; matches = null; born = still ? 1 : 0; beamCount = 0;
    const s = [], t = []; nodes.forEach(n => s.push(n.x, n.y, n.z, n.size, n.level, n.seed, n.level < 2 ? 1 : n.level === 2 ? .55 : .1, n.level === 3 ? .62 : .95));
    links.forEach(([a, b]) => { const A = nodes[a], B = nodes[b], low = Math.max(A.level, B.level), own = A.up === b || B.up === a, w = !own ? .085 : low === 1 ? .62 : low === 2 ? .42 : .27; t.push(A.x, A.y, A.z, A.seed, A.level, 0, w, B.x, B.y, B.z, B.seed, B.level, 1, w); });
    rays = []; nodes.forEach((n, i) => { if (n.level < 2) return; const hub = nodes.findIndex(x => x.level === 1 && x.name === n.branch); if (n.level === 2) { rays.push([0, i, .13]); if (hub > 0 && n.up !== hub) rays.push([hub, i, .12]); } else { if (hub > 0) rays.push([hub, i, .042]); if (n.seed > .55) rays.push([0, i, .022]); } });
    nodes.filter(n => n.level === 1).forEach((n, i, hubs) => hubs.slice(i + 1).forEach(m => { if ((n.i * 7 + m.i) % 3) rays.push([n.i, m.i, .07]); }));
    for (const [a, b, w] of rays) { const A = nodes[a], B = nodes[b]; t.push(A.x, A.y, A.z, A.seed, A.level, 0, w, B.x, B.y, B.z, B.seed, B.level, 1, w); }
    clouds = nodes.filter(n => n.level < 3).map(n => n.i); const c = []; clouds.forEach(i => { const n = nodes[i]; c.push(n.x, n.y, n.z - 30, n.level === 0 ? 620 : n.level === 1 ? 330 : n.r * 5.2 + 60, n.level, n.seed, 0, n.level === 0 ? .42 : n.level === 1 ? .30 : .26); }); haze = new Float32Array(clouds.length);
    for (const [name, data] of [['stars', s], ['threads', t], ['clouds', c]]) { gl.bindBuffer(gl.ARRAY_BUFFER, buffers[name]); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.STATIC_DRAW); }
    now = new Float32Array(nodes.length).fill(1); want = new Float32Array(nodes.length); lit = new Float32Array((links.length + rays.length) * 2); restate(); fit(true);
  }

  // ---- what's bright and what's dim
  function restate() {
    const top = picked >= 0 ? picked : hovered, around = top >= 0 ? new Set(near[top]) : null, own = nodes[picked]?.level === 1 ? nodes[picked].branch : null, next = picked >= 0 && !own ? new Set(near[picked].flatMap(j => nodes[j].level === 1 ? [] : near[j])) : null;
    nodes.forEach((n, i) => { const gone = away.has(n.branch) || (n.day ?? 0) > limit && i; want[i] = gone ? 0 : picked >= 0 ? i === picked ? 2.4 : around.has(i) ? 1.6 : own && n.branch === own ? .95 : next?.has(i) ? .5 : .16 : matches ? matches.has(i) ? 2 : .13 : around ? i === top ? 2.1 : around.has(i) ? 1.45 : .62 : 1; });
    const list = []; if (top >= 0) for (const j of near[top]) { if (!want[j]) continue; const A = nodes[top], B = nodes[j]; for (const [x, y] of [[0, -1], [0, 1], [1, -1], [0, 1], [1, 1], [1, -1]]) list.push(A.x, A.y, A.z, B.x, B.y, B.z, x, y, A.seed, B.seed); }
    beamCount = list.length / 10; gl.bindBuffer(gl.ARRAY_BUFFER, buffers.beams); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(list), gl.DYNAMIC_DRAW); moved = true; lively = performance.now();
  }
  const spot = n => { const k = Math.max(1 - n.z * cam.zoom / FAR, .04), s = cam.zoom / k; return [(n.x - cam.x) * s + lean.x * n.z * cam.zoom * .4 + W / 2, (n.y - cam.y) * s + lean.y * n.z * cam.zoom * .4 + H / 2, s, k]; };
  function under(x, y) { let best = -1, close = 26 ** 2; nodes.forEach((n, i) => { if (!i || want[i] < .1) return; const [sx, sy, , k] = spot(n); if (k < .2) return; const d = (sx - x) ** 2 + (sy - y) ** 2, reach = d - (n.level < 3 ? 160 : 0); if (reach < close) { close = reach; best = i; } }); return best; }

  // ---- moving around
  function aim(x, y, zoom, speed = 4.6) { goal.zoom = Math.max(.12, Math.min(14, zoom)); goal.x = x - (room.left - room.right) / 2 / goal.zoom; goal.y = y - (room.top - room.bottom) / 2 / goal.zoom; glide = speed; lively = performance.now(); }
  function fit(jump, only) {
    const seen = nodes.filter((n, i) => only ? only.has(i) : want[i] > .1 && n.x !== undefined); if (!seen.length || !canvas.clientWidth) return; const xs = seen.map(n => n.x), ys = seen.map(n => n.y), x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys), w = canvas.clientWidth - room.left - room.right - 60, h = canvas.clientHeight - room.top - room.bottom - 50;
    aim((x0 + x1) / 2, (y0 + y1) / 2, Math.min(w / (x1 - x0 + 90), h / (y1 - y0 + 90), 2.4)); if (jump) Object.assign(cam, {x: goal.x, y: goal.y, zoom: goal.zoom * (still ? 1 : .72)});
  }
  function pick(i, travel = true) {
    picked = i ?? -1; hovered = -1; restate(); const n = nodes[picked]; if (n && travel) { const span = Math.max(40, ...near[picked].map(j => Math.hypot(nodes[j].x - n.x, nodes[j].y - n.y))), w = Math.min(canvas.clientWidth - room.left - room.right, canvas.clientHeight - room.top - room.bottom); aim(n.x, n.y, Math.min(n.level === 1 ? 2 : 3.4, Math.max(.55, w / 2.5 / Math.min(span, 420)))); }
    on.pick?.(n || null);
  }
  let hold = null;
  canvas.addEventListener('pointerdown', e => { if (!running) return; canvas.setPointerCapture(e.pointerId); hold = {x: e.clientX, y: e.clientY, at: {...goal}, far: 0, vx: 0, vy: 0, t: e.timeStamp}; });
  canvas.addEventListener('pointermove', e => { if (!running) return;
    const b = canvas.getBoundingClientRect(); tilt.x = still ? 0 : e.clientX / innerWidth * 2 - 1; tilt.y = still ? 0 : e.clientY / innerHeight * 2 - 1; lively = performance.now();
    if (hold) { const dx = e.clientX - hold.x, dy = e.clientY - hold.y, t = Math.max(1, e.timeStamp - hold.t); hold.far = Math.max(hold.far, Math.hypot(dx, dy)); hold.vx = e.movementX / t; hold.vy = e.movementY / t; hold.t = e.timeStamp; if (hold.far > 4) { goal.x = hold.at.x - dx / cam.zoom; goal.y = hold.at.y - dy / cam.zoom; glide = 22; canvas.style.cursor = 'grabbing'; } return; }
    const i = under(e.clientX - b.left, e.clientY - b.top); canvas.style.cursor = i >= 0 ? 'pointer' : 'grab'; if (i !== hovered && picked < 0) { hovered = i; restate(); }
  });
  canvas.addEventListener('pointerup', e => { const h = hold; hold = null; if (!h) return; if (h.far > 4) { goal.x -= h.vx * 170 / cam.zoom; goal.y -= h.vy * 170 / cam.zoom; glide = 5; canvas.style.cursor = 'grab'; return; } const b = canvas.getBoundingClientRect(), i = under(e.clientX - b.left, e.clientY - b.top); if (i >= 0 && i === picked) on.open?.(nodes[i]); else pick(i >= 0 ? i : -1, i >= 0); });
  canvas.addEventListener('pointerleave', () => { if (hovered >= 0 && picked < 0) { hovered = -1; restate(); } });
  canvas.addEventListener('wheel', e => { e.preventDefault(); if (!running) return; const b = canvas.getBoundingClientRect(), z = Math.max(.12, Math.min(14, goal.zoom * Math.exp(-e.deltaY * (e.ctrlKey ? .011 : e.deltaMode ? .05 : .0022)))), px = e.clientX - b.left - W / 2, py = e.clientY - b.top - H / 2; goal.x += px / goal.zoom - px / z; goal.y += py / goal.zoom - py / z; goal.zoom = z; glide = 12; lively = performance.now(); }, {passive: false});

  // ---- names, as many as fit without touching
  function names() {
    const d = ratio; pen.setTransform(d, 0, 0, d, 0, 0); pen.clearRect(0, 0, W, H); if (born < .7) return; const taken = [], ready = Math.min(1, (born - .7) / .3); let count = 0;
    const clash = (x, y, w, h) => { for (const [a, b, c, e] of taken) if (x < a + c && a < x + w && y < b + e && b < y + h) return true; return false; };
    pen.textAlign = 'center'; pen.textBaseline = 'top'; pen.lineJoin = 'round';
    const first = picked >= 0 ? [picked, ...near[picked]] : matches ? [...matches] : hovered >= 0 ? [hovered, ...near[hovered]] : [], seen = new Set();
    for (const i of [...first, ...order]) {
      if (seen.has(i) || !i || count > 260) continue; seen.add(i); const n = nodes[i], g = now[i]; if (g < .3 || want[i] < .1) continue; const [x, y, s, k] = spot(n); if (k < .22 || x < room.left - 30 || x > W - room.right + 30 || y < room.top - 10 || y > H - room.bottom + 10) continue;
      const px = n.size * Math.pow(s, .62), strong = g > 1.3; if (n.level === 3 && !strong && px < 9.6) continue; if (n.level === 2 && !strong && px < 13) continue;
      const font = n.level === 1 ? Math.min(23, 15 + s * 2.2) : n.level === 2 ? Math.min(18, 11.5 + s * 1.5) : strong ? 12.5 : 11, limit_ = n.level === 3 && !strong ? 24 : 40, name = n.name.length > limit_ ? n.name.slice(0, limit_ - 1) + '…' : n.name;
      pen.font = `${n.level === 1 ? 500 : 400} ${font}px -apple-system, system-ui, "Segoe UI", Roboto, sans-serif`; const w = pen.measureText(name).width + 8, top = y + Math.min(34, px * .26) + 3; if (clash(x - w / 2, top - 1, w, font + 3)) continue; taken.push([x - w / 2, top - 1, w, font + 3]); count++;
      const a = ready * Math.min(1, n.level === 1 ? 1 : strong ? 1 : n.level === 2 ? .92 * Math.min(1, g) : .66 * Math.min(1, g)); pen.globalAlpha = a; pen.strokeStyle = 'rgba(1,8,13,.86)'; pen.lineWidth = 3.4; pen.strokeText(name, x, top); pen.fillStyle = strong || n.level === 1 ? '#f0fbff' : n.level === 2 ? '#d3eefa' : '#a5cfe0'; pen.fillText(name, x, top);
    }
    pen.globalAlpha = 1;
  }

  function attribute(slot, buffer, n, stride, offset) { gl.bindBuffer(gl.ARRAY_BUFFER, buffer); gl.enableVertexAttribArray(slot); gl.vertexAttribPointer(slot, n, gl.FLOAT, false, stride * 4, offset * 4); }
  function use(name) { const {p, at} = programs[name]; gl.useProgram(p); gl.uniform2f(at.cam, cam.x, cam.y); gl.uniform2f(at.view, W, H); gl.uniform2f(at.tilt, lean.x, lean.y); gl.uniform1f(at.zoom, cam.zoom); gl.uniform1f(at.T, T); gl.uniform1f(at.born, born); gl.uniform1f(at.ratio, ratio); return at; }
  function step(t) {
    if (!running) return; frame = requestAnimationFrame(step); const busy = born < 1 || hold || t - lively < 1400; if (!busy && t - last < 30) return; const dt = Math.min(.05, (t - last) / 1000 || .016); last = t; T += still ? 0 : dt;
    const r = Math.min(devicePixelRatio || 1, 2), w = canvas.clientWidth, h = canvas.clientHeight; if (!w || !h) return; if (w !== W || h !== H || r !== ratio) { W = w; H = h; ratio = r; for (const c of [canvas, text]) { c.width = w * r; c.height = h * r; } moved = true; }
    if (born < 1) { born = Math.min(1, born + dt / 1.9); moved = true; }
    const e = 1 - Math.exp(-dt * glide), before = cam.x + cam.y * 3 + cam.zoom * 7 + lean.x + lean.y; for (const k of ['x', 'y']) cam[k] += (goal[k] - cam[k]) * e; cam.zoom *= Math.pow(goal.zoom / cam.zoom, e); for (const k of ['x', 'y']) lean[k] += (tilt[k] - lean[k]) * (1 - Math.exp(-dt * 3)); if (Math.abs(cam.x + cam.y * 3 + cam.zoom * 7 + lean.x + lean.y - before) > .0004) moved = true;
    const f = 1 - Math.exp(-dt * 8); let shift = false; for (let i = 0; i < now.length; i++) { const gap = want[i] - now[i]; if (Math.abs(gap) > .004) { now[i] += gap * f; shift = true; } else now[i] = want[i]; } if (shift) moved = true;
    const quiet = picked >= 0 || matches ? .3 : hovered >= 0 ? .7 : 1, far = Math.min(1, 1.35 / Math.max(.6, cam.zoom)); links.forEach(([a, b], i) => { lit[i * 2] = lit[i * 2 + 1] = Math.min(now[a], now[b], 1.2) * (quiet + (now[a] > .4 && now[b] > .4 ? 1 - quiet : 0) * .8); }); rays.forEach(([a, b], k) => { const i = links.length + k; lit[i * 2] = lit[i * 2 + 1] = Math.min(now[a], now[b], 1) * quiet * far; }); clouds.forEach((i, k) => { haze[k] = now[i] * (picked >= 0 && i !== picked ? .7 : 1); });
    gl.viewport(0, 0, canvas.width, canvas.height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE);
    if (clouds.length) { use('clouds'); attribute(0, buffers.clouds, 4, 8, 0); attribute(1, buffers.clouds, 4, 8, 4); gl.bindBuffer(gl.ARRAY_BUFFER, buffers.haze); gl.bufferData(gl.ARRAY_BUFFER, haze, gl.DYNAMIC_DRAW); attribute(2, buffers.haze, 1, 1, 0); gl.drawArrays(gl.POINTS, 0, clouds.length); }
    if (links.length) { use('threads'); attribute(0, buffers.threads, 3, 7, 0); attribute(1, buffers.threads, 4, 7, 3); gl.bindBuffer(gl.ARRAY_BUFFER, buffers.lit); gl.bufferData(gl.ARRAY_BUFFER, lit, gl.DYNAMIC_DRAW); attribute(2, buffers.lit, 1, 1, 0); gl.drawArrays(gl.LINES, 0, lit.length); }
    if (beamCount) { const at = use('beams'); gl.uniform1f(at.wide, 5.5); attribute(0, buffers.beams, 3, 10, 0); attribute(1, buffers.beams, 3, 10, 3); attribute(2, buffers.beams, 4, 10, 6); gl.drawArrays(gl.TRIANGLES, 0, beamCount); }
    use('stars'); attribute(0, buffers.stars, 4, 8, 0); attribute(1, buffers.stars, 4, 8, 4); gl.bindBuffer(gl.ARRAY_BUFFER, buffers.glow); gl.bufferData(gl.ARRAY_BUFFER, now, gl.DYNAMIC_DRAW); attribute(2, buffers.glow, 1, 1, 0); gl.drawArrays(gl.POINTS, 0, nodes.length);
    if (moved) { names(); moved = false; } if (nodes[0]) { const [x, y, s] = spot(nodes[0]); on.view?.(x, y, s, born); }
  }
  const plain = s => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  return {
    load, pick, fit, spot: i => spot(nodes[i]), get nodes() { return nodes; }, get links() { return links; }, near: i => near[i], get picked() { return picked; }, cam, goal,
    room(r) { Object.assign(room, r); moved = true; }, until(day) { limit = day; restate(); }, hide(set) { away = set; if (picked >= 0 && set.has(nodes[picked].branch)) pick(-1); restate(); }, zoom(by) { aim(goal.x + (room.left - room.right) / 2 / goal.zoom, goal.y + (room.top - room.bottom) / 2 / goal.zoom, goal.zoom * by, 7); },
    mark(ids) { const had = !!matches; matches = ids && ids.length ? new Set(ids) : null; if (matches && picked >= 0) { picked = -1; on.pick?.(null); } restate(); if (matches) fit(false, matches); else if (had) fit(); },
    find(q) { const words = plain(q).split(/\s+/).filter(Boolean); if (!words.length) return []; return nodes.filter(n => n.i && !away.has(n.branch) && words.every(w => plain(n.name).includes(w))).sort((a, b) => plain(a.name).indexOf(words[0]) - plain(b.name).indexOf(words[0]) || a.level - b.level || b.deg - a.deg).slice(0, 40); },
    start() { if (!running) { running = true; last = performance.now(); lively = last; frame = requestAnimationFrame(step); } }, stop() { running = false; cancelAnimationFrame(frame); pen.clearRect(0, 0, W, H); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); W = 0; }, get running() { return running; }, again() { born = still ? 1 : 0; lively = performance.now(); },
  };
}

// The same notes as timelines: one glowing tree, a branch for each part of your life, old at the trunk and new at the tips.
// Drag across a branch to cut it. A cut branch burns away to embers and waits in the pruned pile.
function MindTree(stage, canvas, on = {}) {
  const pen = canvas.getContext('2d'), still = matchMedia('(prefers-reduced-motion: reduce)').matches, room = {left: 0, right: 0, top: 70, bottom: 150};
  let W = 0, H = 0, ratio = 1, strands = [], running = false, frame = 0, last = 0, T = 0, grown = 0, hover = null, chosen = null, slash = null, embers = [], burning = null, base = [0, 0], flagged = new Set();
  const mix = (a, b, t) => a + (b - a) * t, ease = t => 1 - Math.pow(1 - Math.max(0, Math.min(1, t)), 3), hash = s => { let h = 7; for (const c of s) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return ((h >>> 0) % 1000) / 1000; };
  const spread = (list, most = 280) => list.length <= most ? list : list.filter((_, i) => !i || Math.floor(i * most / list.length) !== Math.floor((i - 1) * most / list.length));  // some from every part of a very full branch
  function load(d) {
    const by = {}; d.nodes.forEach((n, i) => { if (n.branch && n.kind !== 'branch') (by[n.branch] ??= []).push({...n, i}); }); const days = d.nodes.map(n => n.day).filter(Boolean), lo = Math.min(...days), hi = Math.max(...days), kept = chosen?.name;
    strands = Object.entries(by).sort((a, b) => b[1].length - a[1].length).map(([name, notes], k) => ({name, k, seed: hash(name), notes: spread(notes.sort((a, b) => a.day - b.day)).map(n => ({...n, t: .36 + .61 * (n.day - lo) / Math.max(1, hi - lo), off: (hash(n.name) - .5) * 2})), count: notes.length, fibers: Math.min(8, 2 + Math.round(Math.sqrt(notes.length) * .55)), big: notes.filter(n => ['topic', 'class', 'project'].includes(n.kind)).slice(-4).map(n => n.name)}));
    chosen = strands.find(s => s.name === kept) || null; place();
  }
  function place() {
    if (!W) return; const x0 = room.left, x1 = W - room.right, cx = (x0 + x1) / 2, top = room.top + 26, foot = H - room.bottom - 8, wide = (x1 - x0) / 2 - 86; base = [cx, foot]; const rows = Math.ceil((strands.length - 1) / 2) || 1;
    strands.forEach((s, i) => { if (!i) { s.tip = [cx, top]; s.side = 0; } else { const side = i % 2 ? 1 : -1, r = Math.floor((i - 1) / 2), v = (r + .7) / (rows + .35); s.side = side; s.tip = [cx + side * wide * (.40 + .60 * Math.sin(Math.min(1, v * 1.05) * Math.PI * .78 + .25)), top + 10 + v * (foot - top) * .80 + (side < 0 ? 14 : 0)]; }
      const [x, y] = s.tip, lift = foot - y, gather = (i - strands.length / 2) * 1.7; s.way = [[cx + gather, foot], [cx + gather * .5, foot - lift * .62 - 30], [mix(cx, x, .30), y + lift * .02 - 8], [x, y]]; });
  }
  function along(s, t, f = 0) {
    const [a, b, c, d] = s.way, u = 1 - t, sway = still ? 0 : Math.sin(T * .55 + s.seed * 9 + t * 3.4) * t * t * 7, x = u * u * u * a[0] + 3 * u * u * t * b[0] + 3 * u * t * t * c[0] + t * t * t * d[0], y = u * u * u * a[1] + 3 * u * u * t * b[1] + 3 * u * t * t * c[1] + t * t * t * d[1];
    const dx = 3 * u * u * (b[0] - a[0]) + 6 * u * t * (c[0] - b[0]) + 3 * t * t * (d[0] - c[0]), dy = 3 * u * u * (b[1] - a[1]) + 6 * u * t * (c[1] - b[1]) + 3 * t * t * (d[1] - c[1]), n = Math.hypot(dx, dy) || 1, out = f * (1.2 + 9 * Math.sin(Math.min(1, t * 1.05) * Math.PI) * (.5 + .5 * Math.sin(f * 2.1 + s.seed * 7 + t * 5 + T * .25))) + sway; return [x - dy / n * out, y + dx / n * out];
  }
  const blend = (a, warm) => warm ? `rgba(255,${150 + 40 * warm | 0},${60 + 40 * (1 - warm) | 0},${a})` : `rgba(120,218,255,${a})`;
  function draw() {
    pen.setTransform(ratio, 0, 0, ratio, 0, 0); pen.clearRect(0, 0, W, H); pen.globalCompositeOperation = 'lighter'; const g = ease(grown), glow = pen.createRadialGradient(base[0], base[1], 0, base[0], base[1], 230); glow.addColorStop(0, 'rgba(90,205,255,.34)'); glow.addColorStop(1, 'rgba(20,90,140,0)'); pen.fillStyle = glow; pen.fillRect(base[0] - 230, base[1] - 230, 460, 460); pen.lineCap = 'round';
    for (const s of strands) {
      const fire = burning?.name === s.name ? burning.k : 0, end = Math.min(1, g * 1.25 - s.k * .012) * (1 - fire * .72), lit = chosen ? chosen === s ? 1.25 : .30 : hover?.s === s ? 1.2 : .82; if (end <= .02) continue;
      pen.beginPath(); for (let j = 0; j <= 30; j++) { const [x, y] = along(s, j / 30 * end); j ? pen.lineTo(x, y) : pen.moveTo(x, y); } for (const [w, a] of [[26, .035], [11, .07]]) { pen.lineWidth = w + s.fibers * 1.6; pen.strokeStyle = blend(a * lit, fire ? .5 : 0); pen.stroke(); }
      for (let f = 0; f < s.fibers; f++) { const o = f - (s.fibers - 1) / 2; pen.beginPath(); for (let j = 0; j <= 38; j++) { const [x, y] = along(s, j / 38 * end, o); j ? pen.lineTo(x, y) : pen.moveTo(x, y); } pen.lineWidth = f % 3 ? 1 : 1.9; pen.strokeStyle = blend((f % 3 ? .36 : .62) * lit, fire ? .7 : 0); pen.stroke(); }
      if (!still && !fire) for (let p = 0; p < 2; p++) { const q = (T * .13 + s.seed + p * .5) % 1; if (q < end) { const [x, y] = along(s, q, (p - .5) * 1.5), r = 9; const a = pen.createRadialGradient(x, y, 0, x, y, r); a.addColorStop(0, `rgba(230,250,255,${.75 * lit})`); a.addColorStop(1, 'rgba(120,218,255,0)'); pen.fillStyle = a; pen.fillRect(x - r, y - r, 2 * r, 2 * r); } }
      for (const n of s.notes) { if (n.t > end) continue; const [x, y] = along(s, n.t, n.off * s.fibers * .62); n.x = x; n.y = y; const on_ = hover?.n === n, warn = flagged.has(n.name), r = on_ ? 5 : n.kind === 'note' || n.kind === 'file' ? 1.5 : 2.7; pen.fillStyle = warn ? `rgba(255,177,77,${.95 * lit})` : `rgba(214,246,255,${(on_ ? 1 : .72) * lit})`; pen.beginPath(); pen.arc(x, y, r, 0, 7); pen.fill(); }
      if (fire) for (let e = 0; e < 5; e++) { const [x, y] = along(s, Math.max(.05, end - Math.random() * .03), (Math.random() - .5) * s.fibers); embers.push({x, y, vx: (Math.random() - .5) * 46, vy: -18 - Math.random() * 62, a: 1, r: .8 + Math.random() * 2.2}); }
    }
    for (const e of embers) { pen.fillStyle = `rgba(255,${120 + 90 * e.a | 0},${40 + 60 * e.a | 0},${e.a * .9})`; pen.beginPath(); pen.arc(e.x, e.y, e.r, 0, 7); pen.fill(); }
    if (slash) { pen.strokeStyle = 'rgba(255,177,77,.95)'; pen.lineWidth = 2.5; pen.beginPath(); pen.moveTo(slash.x, slash.y); pen.lineTo(slash.x2, slash.y2); pen.stroke(); }
    pen.globalCompositeOperation = 'source-over'; pen.textBaseline = 'middle'; pen.textAlign = 'center';
    const tag = (text, x, y, size, strong, warm) => { pen.font = `${strong ? 500 : 400} ${size}px -apple-system, system-ui, "Segoe UI", Roboto, sans-serif`; const w = pen.measureText(text).width + 26, h = size + 17; x = Math.max(room.left + w / 2 + 4, Math.min(W - room.right - w / 2 - 4, x)); pen.beginPath(); pen.roundRect(x - w / 2, y - h / 2, w, h, 9); pen.fillStyle = warm ? 'rgba(70,40,10,.94)' : strong ? 'rgba(20,84,118,.94)' : 'rgba(7,38,56,.92)'; pen.fill(); pen.fillStyle = warm ? '#ffcf94' : '#f0fbff'; pen.fillText(text, x, y + .5); const edge = pen.createLinearGradient(x - w / 2, 0, x + w / 2, 0), c = warm ? '255,177,77' : '170,232,255'; edge.addColorStop(0, `rgba(${c},0)`); edge.addColorStop(.5, `rgba(${c},.95)`); edge.addColorStop(1, `rgba(${c},0)`); pen.fillStyle = edge; pen.fillRect(x - w / 2, y - h / 2 - .5, w, 1.6); return [x - w / 2, y - h / 2, w, h]; };
    for (const s of strands) { const fire = burning?.name === s.name ? burning.k : 0; if (g < .75 || fire > .3) { s.box = null; continue; } const [x, y] = along(s, 1); pen.globalAlpha = Math.min(1, (g - .75) * 4) * (chosen && chosen !== s ? .5 : 1) * (1 - fire * 3); s.box = tag(`${s.name}  ${s.count.toLocaleString()}`, x, y - 6, 14, chosen === s || hover?.s === s && !hover.n, fire > 0); }
    pen.globalAlpha = 1; if (hover?.n && hover.n.x) { const box = hover.s.box, over = hover.n.y - 24; tag(hover.n.name, hover.n.x, box && over < box[1] + box[3] + 16 && over > box[1] - 16 ? Math.max(hover.n.y + 26, box[1] + box[3] + 18) : over, 13, true, flagged.has(hover.n.name)); }
  }
  function step(t) {
    if (!running) return; frame = requestAnimationFrame(step); if (t - last < 29) return; const dt = Math.min(.06, (t - last) / 1000 || .03); last = t; T += dt; const w = stage.clientWidth, h = stage.clientHeight, r = Math.min(devicePixelRatio || 1, 2); if (!w) return; if (w !== W || h !== H || r !== ratio || canvas.width !== Math.round(w * r)) { W = w; H = h; ratio = r; canvas.width = Math.round(w * r); canvas.height = Math.round(h * r); place(); }
    grown = still ? 1 : Math.min(1, grown + dt / 2.1); embers = embers.filter(e => { e.x += e.vx * dt; e.y += e.vy * dt; e.vy -= 9 * dt; e.a -= dt * .85; return e.a > 0; }); if (burning) { burning.k = Math.min(1, burning.k + dt / (still ? .1 : 1.7)); if (burning.k >= 1) { const b = burning; burning = null; b.then?.(); } }
    draw(); on.view?.(base[0], base[1], ease(grown));
  }
  const spot = e => { const b = stage.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
  function under(x, y) { for (const s of strands) if (s.box && x > s.box[0] && x < s.box[0] + s.box[2] && y > s.box[1] - 4 && y < s.box[1] + s.box[3] + 4) return {s}; let best = null, close = 13 ** 2; for (const s of strands) for (const n of s.notes) if (n.x) { const d = (n.x - x) ** 2 + (n.y - y) ** 2; if (d < close) { close = d; best = {s, n}; } } if (best) return best; for (const s of strands) for (let j = 10; j <= 38; j++) { const [a, b] = along(s, j / 38); if ((a - x) ** 2 + (b - y) ** 2 < 150) return {s}; } return null; }
  const crossed = () => { const cut = []; for (const s of strands) for (let j = 11; j < 38; j++) { const [ax, ay] = along(s, j / 38), [bx, by] = along(s, (j + 1) / 38), {x, y, x2, y2} = slash, side = (px, py, qx, qy, rx, ry) => (qx - px) * (ry - py) - (qy - py) * (rx - px); if (side(ax, ay, bx, by, x, y) * side(ax, ay, bx, by, x2, y2) < 0 && side(x, y, x2, y2, ax, ay) * side(x, y, x2, y2, bx, by) < 0) { cut.push(s.name); break; } } return cut; };
  const down = e => { if (!running) return; const [x, y] = spot(e); slash = {x, y, x2: x, y2: y, far: 0}; }, move = e => { if (!running) return; const [x, y] = spot(e); if (slash) { slash.x2 = x; slash.y2 = y; slash.far = Math.hypot(x - slash.x, y - slash.y); return; } hover = under(x, y); stage.style.cursor = hover ? 'pointer' : 'crosshair'; };
  const up = e => { if (!running || !slash) return; const [x, y] = spot(e), far = slash.far, cut = far > 24 ? crossed() : []; slash = null; if (cut.length) { chosen = strands.find(s => s.name === cut[0]); on.cut?.(cut); return; } if (far > 24) return; const at = under(x, y); chosen = at?.s || null; at?.n ? on.note?.(at.n) : on.branch?.(at?.s || null); };
  stage.addEventListener('pointerdown', down); stage.addEventListener('pointermove', move); stage.addEventListener('pointerup', up);
  return {load, room(r) { Object.assign(room, r); place(); }, flag(names) { flagged = new Set(names); }, burn(name, then) { if (strands.some(s => s.name === name)) burning = {name, k: 0, then}; else then?.(); }, choose(name) { chosen = strands.find(s => s.name === name) || null; }, start() { if (!running) { running = true; last = performance.now(); grown = still ? 1 : 0; frame = requestAnimationFrame(step); } }, stop() { running = false; cancelAnimationFrame(frame); pen.setTransform(1, 0, 0, 1, 0, 0); pen.clearRect(0, 0, canvas.width, canvas.height); }, get strands() { return strands; }, get running() { return running; }};
}
