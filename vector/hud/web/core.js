'use strict';
// Vector's hologram: a particle sphere with gauge rings, beams, dust and a floor. Plain WebGL, no libraries.
//
//   const holo = Hologram(canvas, {points: 12000, rings: 'full', floor: true, dust: true});
//   holo.state = 'listening'; holo.voice = 0.6; holo.at(x, y, radius); holo.beams = [{x, y, on: 1}]; holo.pulse();
//
// Everything eases towards the values you set, so you can change them at any moment.

const LOOKS = {
  //           spin  rough swirl bright wave  size  warn
  idle:      [ .16,  .045, 0,    .82,   0,    1,    0],
  loading:   [ .50,  .20,  .50,  .60,   0,    .95,  0],
  listening: [ .20,  .05,  0,    1.12,  1,    1.07, 0],
  thinking:  [ .85,  .08,  1,    1.05,  .12,  1,    0],
  speaking:  [ .28,  .06,  0,    1.08,  .8,   1.02, 0],
  working:   [ .45,  .06,  .45,  .95,   .05,  1,    0],
  alert:     [ .30,  .06,  0,    1.2,   .35,  1.05, 0],
  stopped:   [ .02,  .02,  0,    .34,   0,    .88,  1],
};

const CALM = new Set(['idle', 'stopped']);  // states where nothing needs to move fast

const SHARED = `precision highp float;
uniform vec2 C, S, X; uniform mat3 R; uniform float T, L, F, Q, W, N, P, B;
// X is the shockwave: how far out it has got, and how strong it still is.
float wave(float r, float thin) { float d = (r - X.x)*thin; return X.y*exp(-d*d); }
float wob(vec3 p) { p += .6*sin(p.yzx*2.1 + T*.7); return .5*(sin(p.x*2.7 + T*.6)*sin(p.y*3.1 - T*.5) + sin(p.z*2.9 + T*.4)*sin(p.x*3.7 + p.y)); }
vec3 turn(vec3 p, float a) { float c = cos(a), s = sin(a); return vec3(c*p.x + s*p.z, p.y, c*p.z - s*p.x); }
vec3 place(vec3 d, float r, float s, float disk) {
  d = turn(d, Q*(.25 + s));
  vec3 p = d*r*(1. + N*wob(d*1.5));
  vec3 ring = normalize(vec3(d.x, .001, d.z))*(.92 + .78*s); ring.y = d.y*.05;
  p = R*mix(p, ring, W*disk);
  float a = acos(clamp(p.z/max(length(p), .001), -1., 1.));
  p *= 1. + L*.17*sin(a*8. - T*12.)*smoothstep(.1, .9, a);
  float f = smoothstep(s*.5, s*.5 + .5, F);
  return mix(turn(p*(2. + 2.4*s), 2.2), p, f*f*(3. - 2.*f));
}
float born(float s) { return smoothstep(s*.5, s*.5 + .35, F); }
vec4 project(vec3 p) { return vec4(C + p.xy*S/(1. - p.z*.3), 0., 1.); }
`;
const DOTS = `precision highp float; varying float v; uniform vec3 K; uniform float A;
void main() { vec2 q = gl_PointCoord*2. - 1.; float d = dot(q, q); float a = exp(-d*3.2)*v*step(d, 1.);
  gl_FragColor = vec4(mix(K, vec3(1.), clamp(v*.6 - .15, 0., .85)*exp(-d*4.))*a, a*A); }`;
const LINES = `precision highp float; varying float v; uniform vec3 K; uniform float A;
void main() { gl_FragColor = vec4(mix(K, vec3(1.), clamp(v - .5, 0., .7))*v, v*A); }`;

const SHADERS = {
  dots: [`attribute vec4 a; attribute vec2 b; varying float v;
void main() { vec3 p = place(a.xyz, b.x, a.w, step(.5, b.y)); gl_Position = project(p);
  float spark = step(.965, a.w), z = smoothstep(-1.1, 1., p.z), hit = wave(length(p), 6.);
  gl_Position = project(p*(1. + hit*.09)); gl_PointSize = max(P*(1.2 + a.w*.8 + spark*1.9)/(1. - p.z*.3), 1.);
  v = B*(.14 + .86*z*z)*(.6 + .4*sin(a.w*90. + T*(1. + a.w*3.)))*(1. + spark*1.4 + hit*1.6)*born(a.w); }`, DOTS],
  traces: [`attribute vec4 a; attribute vec2 b; varying float v;
void main() { vec3 p = place(a.xyz, b.x, a.w, 0.); gl_Position = project(p);
  float x = fract(b.y*.8 + a.w*7. - T*(.10 + .20*a.w)*(1. + W)), z = smoothstep(-1.1, 1., p.z);
  v = B*(.17 + 1.3*pow(x, 10.))*(.12 + .88*z)*born(a.w); }`, LINES],
  rings: [`attribute vec4 a; uniform mat3 M; uniform float G; varying vec2 v;
void main() { vec3 p = M*vec3(a.xy*G, 0.); gl_Position = project(p); v = vec2(a.z, a.w*B*(.3 + .7*smoothstep(-1.4, 1.2, p.z))); }`,
  `precision highp float; varying vec2 v; uniform vec3 K; uniform float A;
void main() { float a = v.y*smoothstep(1., .3, abs(v.x)); gl_FragColor = vec4(mix(K, vec3(1.), clamp(a*.7 - .2, 0., .6))*a, a*A); }`],
  bars: [`attribute vec4 a; uniform float V; varying float v;
void main() { float w = abs(sin(a.x*6. + T*5.)*sin(a.x*11. - T*7.3 + 1.) + .5*sin(a.x*23. + T*11.));
  float r = 1.30 + a.y*(.012 + V*(.03 + .34*L*w)), n = a.x + a.z*.0062;
  gl_Position = project(vec3(cos(n), sin(n), 0.)*r); v = B*F*(.12 + V*.75)*(1. - a.y*.55); }`, LINES],
  glow: [`attribute vec2 a; varying vec2 q; void main() { q = a; gl_Position = vec4(C + a*S*2.6, 0., 1.); }`,
  `precision highp float; varying vec2 q; uniform vec3 K; uniform float A, B, F, L;
void main() { float d = length(q)*2.6, core = exp(-d*d*130.)*1.1 + exp(-d*d*16.)*.30, halo = exp(-d*2.1)*.17;
  float streak = exp(-abs(q.y)*95.)*exp(-abs(q.x)*4.)*(.10 + .55*L), edge = smoothstep(1., .55, length(q));
  float a = (core*(.8 + .5*L) + halo + streak)*B*F*edge; gl_FragColor = vec4(mix(K, vec3(1.), clamp(core*1.1, 0., .92))*a, a*A); }`],
  beams: [`attribute vec3 a; uniform vec2 E0, E1, E2; uniform float H; varying float v;
void main() { float t = fract(a.x + T*(.07 + .13*a.y)); vec2 p = mix(mix(E0, E1, t), mix(E1, E2, t), t);
  p += (a.yz - .5)*vec2(.012, .022)*sin(t*3.1416); gl_Position = vec4(p, 0., 1.);
  gl_PointSize = max(P*(1.3 + 2.*a.z*a.z), 1.); v = H*F*sin(t*3.1416)*(.3 + .7*a.z); }`, DOTS],
  dust: [`attribute vec4 a; uniform vec2 O; varying float v;
void main() { vec3 p = a.xyz; p.y = fract(p.y*.5 + .5 + T*.005*(.4 + a.w))*2. - 1.; float z = .4 + p.z*.5 + .5;
  gl_Position = vec4(p.xy*1.1 - O*z*.05, 0., 1.); gl_PointSize = max(P*(.9 + 2.2*z*z*a.w), 1.);
  v = F*(.05 + .22*a.w*z*(.5 + .5*sin(T*.8 + a.w*40.))); }`, DOTS],
  // The web everything hangs on: rings and spokes around the sphere, out to the edges of the screen.
  web: [`attribute vec3 a; uniform vec2 O; varying float v;
void main() { float r = length(a.xy); gl_Position = vec4(C + a.xy*S - O*r*.006, 0., 1.);
  float run = fract(r*.16 - T*.07 + a.z*7.); v = F*(.055 + .05*step(.72, a.z) + .16*pow(run, 14.)*step(.5, a.z) + wave(r, 2.2)*.5)*smoothstep(2.05, 2.5, r)*exp(-(r - 2.)*.16); }`, LINES],
  floor: [`attribute vec2 a; uniform vec4 H; varying float v;
void main() { float z = a.y + 6., r = length(a); gl_Position = vec4(C.x*z + a.x*H.z, H.x*z - H.y, 0., z);
  float w = r - fract(T*.09)*13.; v = F*exp(-r*.20)*(.13 + (.24 + L)*exp(-w*w*3.) + wave(r*.55, 1.6)*.6)*smoothstep(.6, 2.4, z); }`, LINES],
  blur: [`attribute vec2 a; varying vec2 q; void main() { q = a*.5 + .5; gl_Position = vec4(a, 0., 1.); }`,
  `precision mediump float; varying vec2 q; uniform sampler2D X; uniform vec2 D; uniform float G;
void main() { vec4 c = texture2D(X, q)*.227; c += (texture2D(X, q + D*1.385) + texture2D(X, q - D*1.385))*.316;
  c += (texture2D(X, q + D*3.231) + texture2D(X, q - D*3.231))*.0703; gl_FragColor = c*G; }`],
};

function Hologram(canvas, opt = {}) {
  const o = Object.assign({points: 12000, traces: 340, rings: 'full', floor: false, dust: 0, dpr: 2, fps: 60, rest: 30, solid: .55, bloom: 1}, opt);
  const gl = canvas.getContext('webgl', {alpha: true, premultipliedAlpha: true, antialias: true});
  if (!gl) return null;
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const rand = (seed => () => (seed = Math.imul(seed ^ seed >>> 15, seed | 1), seed ^= seed + Math.imul(seed ^ seed >>> 7, seed | 61), ((seed ^ seed >>> 14) >>> 0) / 4294967296))(20261221);

  const programs = {};
  for (const [name, [vert, frag]] of Object.entries(SHADERS)) {
    const p = gl.createProgram();
    for (const [type, code] of [[gl.VERTEX_SHADER, name === 'blur' ? vert : SHARED + vert], [gl.FRAGMENT_SHADER, frag]]) {
      const s = gl.createShader(type); gl.shaderSource(s, code); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(name + ': ' + gl.getShaderInfoLog(s));
      gl.attachShader(p, s);
    }
    gl.bindAttribLocation(p, 0, 'a'); gl.bindAttribLocation(p, 1, 'b'); gl.linkProgram(p);
    const at = {};
    for (let i = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i--;) { const u = gl.getActiveUniform(p, i).name; at[u] = gl.getUniformLocation(p, u); }
    programs[name] = {p, at};
  }
  // A mesh is one buffer: `a` has n numbers per corner, and `b` (if any) has two more.
  function mesh(data, n, extra = 0) {
    const buffer = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, buffer); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.STATIC_DRAW);
    return {buffer, n, extra, count: data.length / (n + extra)};
  }
  function draw(m, kind) {
    const size = (m.n + m.extra) * 4;
    gl.bindBuffer(gl.ARRAY_BUFFER, m.buffer); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, m.n, gl.FLOAT, false, size, 0);
    if (m.extra) { gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, m.extra, gl.FLOAT, false, size, m.n * 4); } else gl.disableVertexAttribArray(1);
    gl.drawArrays(kind, 0, m.count);
  }

  // The shapes
  const dots = [];
  for (let i = 0; i < o.points; i++) {
    const y = 1 - 2 * (i + .5) / o.points, r = Math.sqrt(1 - y * y), a = i * 2.399963, s = rand(), inner = rand();
    dots.push(Math.cos(a) * r, y, Math.sin(a) * r, s, inner < .62 ? 1 - rand() * .035 : inner < .86 ? .80 + rand() * .05 : .25 + rand() * .45, rand() < .42 ? 1 : 0);
  }
  const traces = [];
  for (let i = 0; i < o.traces; i++) {
    let lat = Math.asin(2 * rand() - 1) * .95, lon = rand() * 6.283, along = rand(), up = rand() < .5; const s = rand(), r = [.66, .82, .93, 1.01][rand() * 4 | 0];
    const point = () => traces.push(Math.cos(lat) * Math.cos(lon), Math.sin(lat), Math.cos(lat) * Math.sin(lon), s, r, along);
    for (let leg = 2 + rand() * 3 | 0; leg--; up = !up) {
      const dir = rand() < .5 ? -1 : 1;
      for (let k = 3 + rand() * 7 | 0; k--;) { point(); up ? lat = Math.max(-1.45, Math.min(1.45, lat + dir * .05)) : lon += dir * .05 / Math.max(.25, Math.cos(lat)); along += .03; point(); }
    }
  }
  function arc(out, r, w, from, to, alpha) {
    const n = Math.max(2, Math.ceil((to - from) * r * 26)), at = (i, s) => { const a = from + (to - from) * i / n, q = r + s * w / 2; return [Math.cos(a) * q, Math.sin(a) * q, s, alpha]; };
    for (let i = 0; i < n; i++) out.push(...at(i, -1), ...at(i, 1), ...at(i + 1, -1), ...at(i, 1), ...at(i + 1, 1), ...at(i + 1, -1));
  }
  function tick(out, r, len, a, w, alpha) {
    const c = Math.cos(a), s = Math.sin(a), at = (q, k) => [c * q - s * k * w, s * q + c * k * w, k, alpha];
    out.push(...at(r, -1), ...at(r, 1), ...at(r + len, -1), ...at(r, 1), ...at(r + len, 1), ...at(r + len, -1));
  }
  const TAU = Math.PI * 2, rings = [];
  // Each ring: its shape, how fast it turns, how it's tilted, and how much it wanders
  function ring(speed, tiltX, tiltY, wander, build) { const g = []; build(g); rings.push({mesh: mesh(g, 4), speed, tiltX, tiltY, wander, angle: rand() * 6}); }
  if (o.rings === 'full') {
    ring(.05, 0, 0, .04, g => { for (let i = 0; i < 180; i++) tick(g, 1.20, i % 15 ? .022 : .05, i / 180 * TAU, i % 15 ? .0035 : .006, i % 15 ? .42 : .95); });
    ring(-.10, 0, 0, .04, g => { for (const [a, n, k] of [[.2, 22, .5], [2.5, 16, .3], [4.2, 20, .5]]) for (let i = 0; i < n; i++) arc(g, 1.43, i % 7 === 3 ? .10 : .055, a + i * .058, a + i * .058 + .042, i % 7 === 3 ? .95 : k); arc(g, 1.43, .012, 1.62, 2.4, .5); arc(g, 1.43, .012, 3.55, 4.1, .5); });
        ring(-.045, 0, 0, .05, g => { for (const a of [.3, 2.4, 4.5]) { arc(g, 1.97, .010, a, a + 1.25, .7); tick(g, 1.92, .10, a, .006, .9); tick(g, 1.92, .10, a + 1.25, .006, .9); arc(g, 1.97, .06, a + .5, a + .62, .85); } });
    ring(.07, 0, 0, .06, g => { for (let i = 0; i < 120; i++) i % 40 < 25 && tick(g, 2.10, i % 5 ? .02 : .06, i / 120 * TAU, .004, .38); arc(g, 2.24, .008, .4, 2.2, .42); arc(g, 2.24, .008, 3.4, 5.4, .42); });
    ring(.45, 1.25, .25, .16, g => { arc(g, 1.13, .013, 0, TAU, .65); arc(g, 1.13, .045, .2, .9, .9); arc(g, 1.13, .045, 3.3, 4.0, .9); });
    ring(-.34, 1.05, -.85, .2, g => { arc(g, 1.09, .010, 0, TAU, .55); for (let i = 0; i < 48; i++) tick(g, 1.09, .035, i / 48 * TAU, .004, .55); });
  } else if (o.rings === 'small') {
    ring(.5, 0, 0, .06, g => { arc(g, 1.36, .055, .2, 2.0, .85); arc(g, 1.36, .055, 2.4, 2.7, .95); arc(g, 1.36, .055, 3.3, 5.4, .85); });
    ring(-.3, 0, 0, .06, g => { for (let i = 0; i < 40; i++) tick(g, 1.56, .07, i / 40 * TAU, .016, i % 5 ? .3 : .85); });
    ring(.7, 1.2, .3, .2, g => { arc(g, 1.16, .035, 0, TAU, .55); });
  }
  const bars = []; for (let i = 0; i < 220; i++) { const a = i / 220 * TAU, at = (e, s) => [a, e, s, 0]; bars.push(...at(0, -1), ...at(0, 1), ...at(1, -1), ...at(0, 1), ...at(1, 1), ...at(1, -1)); }
  const stream = []; for (let i = 0; i < 90; i++) stream.push(rand(), rand(), rand());
  const motes = []; for (let i = 0; i < o.dust; i++) motes.push(rand() * 2 - 1, rand() * 2 - 1, rand() * 2 - 1, rand());
  const grid = [];
  if (o.floor) {
    for (let r = 1; r <= 13; r++) for (let i = 0; i < 96; i++) for (const k of [i, i + 1]) grid.push(Math.cos(k / 96 * TAU) * r, Math.sin(k / 96 * TAU) * r);
    for (let i = 0; i < 48; i++) for (let r = 1; r < 13; r++) for (const k of [r, r + 1]) grid.push(Math.cos(i / 48 * TAU) * k, Math.sin(i / 48 * TAU) * k);
  }
  const web = [];
  if (o.floor || o.web) {
    for (const r of [2.35, 2.9, 3.7, 4.8, 6.2]) for (let i = 0, z = rand() * .5; i < 180; i++) if (r !== 2.9 || i % 3) for (const k of [i, i + 1]) web.push(Math.cos(k / 180 * TAU) * r, Math.sin(k / 180 * TAU) * r, z);
    for (let i = 0; i < 48; i++) { const z = i % 4 ? .3 + rand() * .3 : .75 + rand() * .25; for (let r = i % 4 ? 2.9 : 2.2; r < 7; r += .3) for (const q of [r, r + .3]) web.push(Math.cos(i / 48 * TAU) * q, Math.sin(i / 48 * TAU) * q, z); }
  }
  const shapes = {web: web.length && mesh(web, 3), dots: mesh(dots, 4, 2), traces: mesh(traces, 4, 2), bars: mesh(bars, 4), quad: mesh([-1, -1, 1, -1, -1, 1, 1, 1], 2), stream: mesh(stream, 3), motes: mesh(motes, 4), grid: mesh(grid, 2)};

  // Glow: a small copy of the picture, blurred twice, laid back on top
  let small, wide;
  function target(w, h) {
    const t = gl.createTexture(), f = gl.createFramebuffer(); gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    gl.bindFramebuffer(gl.FRAMEBUFFER, f); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0);
    return {t, f, w, h};
  }
  const free = pair => pair && pair.forEach(x => { gl.deleteTexture(x.t); gl.deleteFramebuffer(x.f); });
  let W = 0, H = 0, ratio = 1;
  function fit() {
    ratio = Math.min(devicePixelRatio || 1, o.dpr);
    const w = Math.max(1, Math.round(canvas.clientWidth * ratio)), h = Math.max(1, Math.round(canvas.clientHeight * ratio));
    if (w === W && h === H) return;
    canvas.width = W = w; canvas.height = H = h; free(small); free(wide);
    const at = n => [0, 1].map(() => target(Math.max(1, W / n | 0), Math.max(1, H / n | 0))); small = at(4); wide = at(16);
  }

  const look = LOOKS.loading.slice(); let time = 0, turned = 0, swirled = 0, voice = 0, formed = still ? 1 : 0, shock = 9, lively = 0, last = 0, frame = 0, running = false;
  const here = {x: 0, y: 0, r: 0, set: false}, mouse = {x: 0, y: 0};
  const holo = {state: 'loading', voice: 0, form: 1, formSpeed: .7, beams: [], mouse: {x: 0, y: 0}, ink: [.24, .75, 1], warn: [1, .62, .2],
    goal: {x: 0, y: 0, r: 100}, glide: 6,
    at(x, y, r, jump) { this.goal = {x, y, r}; if (jump || !here.set) Object.assign(here, this.goal, {set: true}); },
    pulse() { if (!still) shock = .2; },  // a shockwave from the middle, for moments that matter
    get formed() { return formed; }, set formed(v) { formed = v; },
    start() { if (!running) { running = true; last = performance.now(); frame = requestAnimationFrame(step); } },
    stop() { running = false; cancelAnimationFrame(frame); }, once() { step(performance.now(), true); }};

  const mat = (x, y, z) => { const [a, b, c, d, e, f] = [Math.cos(x), Math.sin(x), Math.cos(y), Math.sin(y), Math.cos(z), Math.sin(z)];
    return [c * e, b * d * e + a * f, b * f - a * d * e, -c * f, a * e - b * d * f, a * d * f + b * e, d, -b * c, a * c]; };
  function use(name, values) {
    const {p, at} = programs[name]; gl.useProgram(p);
    for (const [k, v] of Object.entries(values)) if (at[k]) v.length === 9 ? gl.uniformMatrix3fv(at[k], false, v) : v.length ? gl['uniform' + v.length + 'fv'](at[k], v) : gl.uniform1f(at[k], v);
    return (k, v) => at[k] && (v.length === 9 ? gl.uniformMatrix3fv(at[k], false, v) : v.length ? gl['uniform' + v.length + 'fv'](at[k], v) : gl.uniform1f(at[k], v));
  }
  function scene(all, scale) {
    const v = {...all, P: all.P * scale};
    if (o.floor && !holo.plain) { use('floor', {...v, H: [all.horizon, 1.15 + mouse.y * .06, .92 * all.S[0] / all.S[1], 0]}); draw(shapes.grid, gl.LINES); }
    if (shapes.web && !holo.plain) { use('web', {...v, O: [mouse.x, -mouse.y]}); draw(shapes.web, gl.LINES); }
    if (o.dust) { use('dust', {...v, O: [mouse.x, -mouse.y]}); draw(shapes.motes, gl.POINTS); }
    use('glow', v); draw(shapes.quad, gl.TRIANGLE_STRIP);
    use('traces', v); draw(shapes.traces, gl.LINES);
    use('dots', v); draw(shapes.dots, gl.POINTS);
    const set = use('rings', v);
    rings.forEach((r, i) => { const w = r.wander * Math.sin(time * .5 + i * 1.7); set('M', mat(r.tiltX + w + mouse.y * .10, r.tiltY + w * .7 + mouse.x * .14, r.angle)); set('G', 1 + (1 - ease(formed)) * (.25 + i * .12)); set('B', all.B * Math.min(1, Math.max(0, formed * 1.6 - i * .08))); draw(r.mesh, gl.TRIANGLES); });
    use('bars', {...v, V: look[4]}); draw(shapes.bars, gl.TRIANGLES);
    const beam = use('beams', v);
    for (const b of holo.beams) if (b.on > .01) { const e2 = clip(b.x, b.y), e0 = [all.C[0], all.C[1]]; beam('E0', e0); beam('E2', e2); beam('E1', [e0[0] + (e2[0] - e0[0]) * .55, e2[1]]); beam('H', b.on); draw(shapes.stream, gl.POINTS); }
  }
  const ease = x => x * x * (3 - 2 * x), clip = (x, y) => [x * ratio / W * 2 - 1, 1 - y * ratio / H * 2];
  function pass(from, to, dx, dy, gain) {
    gl.bindFramebuffer(gl.FRAMEBUFFER, to ? to.f : null); gl.viewport(0, 0, to ? to.w : W, to ? to.h : H); gl.bindTexture(gl.TEXTURE_2D, from.t);
    use('blur', {D: [dx / from.w, dy / from.h], G: gain}); draw(shapes.quad, gl.TRIANGLE_STRIP);
  }
  function step(now, single) {
    if (!running && !single) return;
    if (!single) frame = requestAnimationFrame(step);
    // Full speed while something's going on. A sphere that's only turning slowly looks the same at half the frames, for half the work.
    const busy = !CALM.has(holo.state) || holo.voice > .02 || shock < 7 || Math.abs(holo.form - formed) > .01 || Math.abs(here.x - holo.goal.x) + Math.abs(here.y - holo.goal.y) + Math.abs(here.r - holo.goal.r) > 1 || Math.abs(holo.mouse.x - mouse.x) + Math.abs(holo.mouse.y - mouse.y) > .02;
    if (busy) lively = now; const rate = Math.min(holo.fps || o.fps, now - lively < 900 ? 60 : o.rest);
    const gap = now - last; if (!single && gap < 1000 / rate - 3) return;
    const dt = Math.min(.05, Math.max(0, gap / 1000)); last = now; fit(); if (!W || !H) return;
    const to = LOOKS[holo.state] || LOOKS.idle, slow = 1 - Math.exp(-dt * 4.5);
    for (let i = 0; i < look.length; i++) look[i] += (to[i] - look[i]) * slow;
    voice += (holo.voice - voice) * (1 - Math.exp(-dt * (holo.voice > voice ? 26 : 8)));
    const glide = 1 - Math.exp(-dt * holo.glide); for (const k of ['x', 'y', 'r']) here[k] += (holo.goal[k] - here[k]) * glide;
    for (const k of ['x', 'y']) mouse[k] += ((still ? 0 : holo.mouse[k]) - mouse[k]) * (1 - Math.exp(-dt * 4));
    formed = holo.form > formed ? Math.min(holo.form, formed + dt * holo.formSpeed) : Math.max(holo.form, formed - dt * 2.2);
    const pace = still ? .15 : 1; time += dt * pace; turned += dt * look[0] * pace; swirled += dt * look[2] * 1.5 * pace;
    shock = Math.min(9, shock + dt * 3.4);
    for (const r of rings) r.angle += dt * r.speed * pace * (.6 + look[0] * 3.2);
    const radius = here.r * look[5] * (1 + voice * .05), c = clip(here.x, here.y), ink = holo.ink.map((k, i) => k + (holo.warn[i] - k) * look[6]);
    const all = {C: c, S: [radius * ratio / W * 2, radius * ratio / H * 2], R: mat(.32 + mouse.y * .22, turned + mouse.x * .35, 0), T: time, L: voice, X: [shock, Math.max(0, 1 - shock / 6)], F: formed, Q: swirled, W: look[2], N: look[1],
      P: ratio * Math.max(.75, Math.min(1.5, here.r / 150)), B: look[3] * (holo.plain ? Math.max(.2, Math.min(1, here.r / 150)) : 1), K: ink, A: o.solid, horizon: c[1] * .35 - .12};
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); gl.activeTexture(gl.TEXTURE0);
    if (o.bloom) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, small[0].f); gl.viewport(0, 0, small[0].w, small[0].h); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); scene(all, .5);
      gl.disable(gl.BLEND); pass(small[0], small[1], 1, 0, 1); pass(small[1], small[0], 0, 1, 1); pass(small[0], wide[0], 1, 1, 1); pass(wide[0], wide[1], 1, 0, 1); pass(wide[1], wide[0], 0, 1, 1); pass(wide[0], wide[1], 1.6, 0, 1); pass(wide[1], wide[0], 0, 1.6, 1);
      gl.enable(gl.BLEND);
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, W, H); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); scene(all, 1);
    if (o.bloom) { pass(small[0], null, 0, 0, .55 * o.bloom); pass(wide[0], null, 0, 0, .85 * o.bloom); }
  }
  canvas.addEventListener('webglcontextlost', e => { e.preventDefault(); holo.stop(); });
  canvas.addEventListener('webglcontextrestored', () => location.reload());
  return holo;
}
