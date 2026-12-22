'use strict';
// The Grades tab. The sums and the letter scale are the same as vector/parts/grades/maths.py and gpa.py, so change both together.
(() => {
  const SCALE = [[92.5, 'A', 4], [89.5, 'A-', 3.7], [86.5, 'B+', 3.3], [82.5, 'B', 3], [79.5, 'B-', 2.7], [76.5, 'C+', 2.3], [72.5, 'C', 2], [69.5, 'C-', 1.7], [66.5, 'D+', 1.3], [62.5, 'D', 1], [59.5, 'D-', .7]];
  const BONUS = {ap: 1, honors: .5, regular: 0}, LEVELS = {ap: 'AP', honors: 'Honors', regular: 'Regular'}, TESTS = /test|exam|summative|assess/i;
  const HAIR = 1e-9; // computers can't hold 92.5-type sums exactly, so a hair under counts as there

  const row = g => SCALE.find(r => g >= r[0] - HAIR) || [0, 'F', 0];
  const letter = g => row(g)[1];
  const fixed = (x, places) => (Math.floor(x * 10 ** places + .5 + 1e-7) / 10 ** places).toFixed(places);
  const shown = g => letter(+fixed(g, 1)) === letter(g) ? fixed(g, 1) : (Math.floor(g * 100 + 1e-7) / 100).toFixed(2);
  function gpa(classes) {
    const counted = classes.filter(c => c.grade !== null && c.count), mean = list => fixed(list.reduce((a, b) => a + b, 0) / list.length, 2);
    if (!counted.length) return null;
    const base = counted.map(c => row(c.grade)[2]);
    return {weighted: mean(counted.map((c, i) => base[i] + (base[i] ? BONUS[c.level] : 0))), unweighted: mean(base), counted: counted.length};
  }

  const weighted = kinds => kinds.some(k => k.weight > 0);
  const sum = (list, f) => list.reduce((a, x) => a + f(x), 0);
  function grade(kinds, byWeight = weighted(kinds)) {
    if (byWeight) {
      const on = kinds.filter(k => k.weight > 0 && k.possible > HAIR), total = sum(on, k => k.weight);
      return total ? 100 * sum(on, k => k.weight * k.got / k.possible) / total : null;
    }
    const possible = sum(kinds, k => k.possible);
    return possible > HAIR ? 100 * sum(kinds, k => k.got) / possible : null;
  }
  function kindOf(kinds, name) {
    let k = kinds.find(k => k.name.toLowerCase() === name.toLowerCase());
    if (!k) kinds.push(k = {name, weight: 0, got: 0, possible: 0});
    return k;
  }
  const counts = w => !w.dropped && w.score !== null && w.out_of !== null;
  function count(kinds, w, way) { if (counts(w)) { const k = kindOf(kinds, w.kind); k.got += way * w.score; k.possible += way * w.out_of; } }
  function apply(cls, changes) {
    const kinds = cls.kinds.map(k => ({...k})), work = cls.work.map(w => ({...w}));
    for (const c of changes) {
      if (c.op === 'weight') { if (c.weight !== null && c.weight >= 0) kindOf(kinds, c.kind).weight = c.weight; continue; }
      const at = work.findIndex(w => w.id === c.id);
      if (c.op === 'add') { const w = {id: c.id, name: c.name || 'New score', kind: c.kind || '', date: '', score: c.score ?? null, out_of: c.out_of === undefined ? 100 : c.out_of, dropped: false, missing: false, note: '', changed: true}; work.push(w); count(kinds, w, 1); }
      else if (at < 0) continue;
      else if (c.op === 'delete') count(kinds, work.splice(at, 1)[0], -1);
      else if (c.op === 'edit') {
        const old = work[at], w = {...old, changed: true};
        for (const key of ['score', 'out_of']) if (key in c) w[key] = c[key];
        w.dropped = old.dropped && !('score' in c);
        count(kinds, old, -1); count(kinds, w, 1); work[at] = w;
      }
    }
    return {kinds, work};
  }
  const changed = (cls, changes) => grade(apply(cls, changes).kinds, weighted(cls.kinds));
  function usualKind(kinds, byWeight) {
    if (!byWeight) return kinds.find(k => TESTS.test(k.name))?.name || '';
    const real = kinds.filter(k => k.weight > 0), named = real.find(k => TESTS.test(k.name));
    return (named || [...real].sort((a, b) => b.weight - a.weight)[0])?.name || '';
  }
  function need(cls, goal, worth = 100, kind = '', changes = []) {
    const {kinds} = apply(cls, changes), byWeight = weighted(cls.kinds);
    kind = kind ? kinds.find(k => k.name.toLowerCase() === kind.toLowerCase())?.name ?? kind : usualKind(kinds, byWeight);
    if (!(worth > 0) || !kinds.some(k => k.possible > HAIR)) return null;
    const withScore = score => { const t = kinds.map(k => ({...k})); count(t, {kind, score, out_of: worth, dropped: false}, 1); return grade(t, byWeight); };
    const start = withScore(0), full = withScore(worth);
    if (start === null || Math.abs(full - start) < HAIR) return null;
    const exactly = (goal - start) / ((full - start) / worth);
    return {points: Math.ceil(exactly - 1e-7) + 0, percent: Math.ceil(100 * exactly / worth - 1e-7) + 0, kind};
  }
  function perfect(cls, goal, worth, kind, changes) {
    for (let n = 2; n < 13; n++) {
      const got = changed(cls, [...changes, ...Array.from({length: n}, (_, i) => ({op: 'add', id: `perfect${i}`, kind, score: worth, out_of: worth}))]);
      if (got !== null && got >= goal - HAIR) return n;
    }
    return null;
  }

  // What you're looking at, and your what-ifs. None of it is real, so it's kept on the page only.
  const S = {open: null, changes: {}, goals: {}, period: null, made: 0};

  const day = iso => iso ? new Date(`${iso.slice(0, 10)}T12:00`).toLocaleDateString('en-US', {month: 'short', day: 'numeric'}) : '';
  const num = x => x === null || x === undefined ? '' : String(Math.round(x * 100) / 100);
  const typed = v => { const t = v.trim(); return t === '' ? null : /^\d*\.?\d+$/.test(t) ? +t : undefined; };

  function spark(values) {
    if (values.length < 2) return '<span class="grades-spark"></span>';
    const low = Math.min(...values) - 1, high = Math.max(...values) + 1;
    const at = values.map((v, i) => `${(2 + i * 96 / (values.length - 1)).toFixed(1)},${(26 - (v - low) / (high - low) * 22).toFixed(1)}`);
    const [x, y] = at.at(-1).split(',');
    return `<svg class="grades-spark" viewBox="0 0 100 30" role="img" aria-label="Trend: ${num(values[0])} to ${num(values.at(-1))}"><polyline points="${at.join(' ')}"/><circle cx="${x}" cy="${y}" r="2.6"/></svg>`;
  }

  function gpaPanel(d, ui) {
    const g = gpa(d.classes), under = d.classes.filter(c => c.grade !== null && c.grade < 92.5 - HAIR).length;
    const html = g ? `<div class="grades-gpa"><div><strong>${g.weighted}</strong><span>Weighted</span></div><div class="grades-small"><strong>${g.unweighted}</strong><span>Unweighted</span></div></div>
      <p class="soft">From ${g.counted} ${g.counted === 1 ? 'class' : 'classes'}. ${under ? `${under} under an A.` : 'An A in every class.'}</p>` : '<p class="soft">No class grades are in yet.</p>';
    return ui.plain('GPA', html, 'c4', d.checked ? `Checked ${day(d.checked)}` : '');
  }

  function classPanel(d, ui) {
    const rows = d.classes.map((c, i) => {
      const missing = c.work.filter(w => w.missing).length;
      return `<li class="grades-class${S.open === c.name ? ' grades-on' : ''}">
        <button class="grades-name" data-do="open" data-value="${i}" aria-expanded="${S.open === c.name}"><span>${ui.esc(c.name)}</span>${missing ? `<small class="warn">${missing} missing</small>` : c.teacher ? `<small class="soft">${ui.esc(c.teacher)}</small>` : ''}</button>
        ${spark(c.trend)}
        <span class="grades-now">${c.grade === null ? '<small class="soft">No grade</small>' : `<b>${shown(c.grade)}</b> <small class="${c.grade < 89.5 - HAIR ? 'warn' : 'soft'}">${letter(c.grade)}</small>`}</span>
        ${ui.pickOne(`grades-level-${i}`, LEVELS, c.level, `data-in="level" data-i="${i}" aria-label="Level of ${ui.esc(c.name)}"`)}
        <button class="grades-count" data-do="count" data-value="${i}" aria-pressed="${c.count}" title="Whether this class is part of your GPA">${c.count ? 'In GPA' : 'Left out'}</button></li>`;
    }).join('');
    return ui.plain('Classes', rows ? `<ul class="grades-list">${rows}</ul>` : '<p class="soft">Classes show up once StudentVUE sends them.</p>', 'c8');
  }

  function needLine(cls, changes, ui) {
    const g = S.goals[cls.name], n = need(cls, g.goal, g.worth, g.kind, changes), name = SCALE.find(r => r[0] === g.goal)[1];
    if (!(g.worth > 0)) return 'Type how many points it’s worth.';
    if (!n) return 'There’s nothing scored yet that this would move.';
    const what = `${num(g.worth)} point ${!n.kind || TESTS.test(n.kind) ? 'test' : `score in ${ui.esc(n.kind)}`}`, a = name[0] === 'A' ? 'an' : 'a';
    if (n.percent <= 0) return `Any score on the next ${what} leaves you at ${a} ${name} or better.`;
    if (n.percent <= 100) return `You need <strong>${n.points} out of ${num(g.worth)}</strong> (${n.percent}%) on the next ${what} for ${a} ${name}.`;
    const many = perfect(cls, g.goal, g.worth, n.kind, changes);
    return `<span class="warn">One score can’t do it: you’d need ${n.percent}% on the next ${what}.</span>${many ? ` ${many} perfect ones would.` : ''}`;
  }

  function detail(d, ui) {
    const i = d.classes.findIndex(c => c.name === S.open); if (i < 0) return '';
    const cls = d.classes[i], changes = S.changes[cls.name] ??= [], now = apply(cls, changes), byWeight = weighted(cls.kinds);
    S.goals[cls.name] ??= {goal: 92.5, worth: 100, kind: usualKind(cls.kinds, byWeight)};
    const g = S.goals[cls.name], then = changed(cls, changes), worked = grade(cls.kinds), real = cls.grade ?? worked;
    const big = (label, value, cls2 = '') => `<div class="${cls2}"><span>${label}</span><strong>${value === null ? '–' : shown(value)}</strong><span>${value === null ? '' : letter(value)}</span></div>`;
    const moved = then !== null && real !== null ? then - real : 0;
    const head = `<div class="grades-compare">${big(changes.length ? 'Real grade' : 'Your grade', real)}${changes.length ? big('What if', then, 'grades-if') : ''}
      <div class="grades-acts">${changes.length ? `<span>${Math.abs(moved) < .005 ? 'No change' : `${moved > 0 ? 'Up' : 'Down'} ${Math.abs(moved).toFixed(2)}`} · ${changes.length} ${changes.length === 1 ? 'change' : 'changes'}, none of them real</span><button data-do="undo">Undo last</button><button data-do="reset">Reset</button>` : '<span class="soft">Change any score below to see what would happen.</span>'}<button data-do="close">Close</button></div></div>`
      + (worked !== null && cls.grade !== null && Math.abs(worked - cls.grade) > .05 ? `<p class="soft">StudentVUE shows ${shown(cls.grade)}. From the points alone it works out to ${shown(worked)}, which is what what-ifs start from.</p>` : '');

    const goals = Object.fromEntries(SCALE.map(r => [r[0], `${r[1]} (${r[0]})`])), kinds = now.kinds.filter(k => k.name), pick = Object.fromEntries(kinds.map(k => [k.name, k.name]));
    const goal = `<div class="grades-goal"><h3>What do I need?</h3><div class="when">
      <label>Goal${ui.pickOne('grades-goal', goals, String(g.goal), 'data-in="goal"')}</label>
      <label>Next one is out of<input id="grades-worth" type="text" inputmode="decimal" data-in="worth" value="${num(g.worth)}"></label>
      ${kinds.length > 1 ? `<label>Counts as${ui.pickOne('grades-kind', pick, g.kind, 'data-in="kind"')}</label>` : ''}</div>
      <p class="grades-need" aria-live="polite">${needLine(cls, changes, ui)}${changes.length ? ' <span class="soft">With your what-ifs.</span>' : ''}</p></div>`;

    const weights = kinds.length ? `<div class="grades-kinds">${kinds.map(k => `<div class="grades-kind"><span>${ui.esc(k.name)}<small class="soft">${num(k.got)} of ${num(k.possible)}${k.possible > HAIR ? `, ${num(100 * k.got / k.possible)}%` : ''}</small></span>
      ${byWeight ? `<label><input id="grades-weight-${ui.esc(k.name)}" type="text" inputmode="decimal" data-in="weight" data-kind="${ui.esc(k.name)}" value="${num(k.weight)}" aria-label="Weight of ${ui.esc(k.name)}">%</label>` : ''}</div>`).join('')}</div>${byWeight ? '' : '<p class="soft">This class counts every point the same.</p>'}` : '';

    const scores = now.work.map(w => {
      const id = ui.esc(w.id), tags = [w.missing && '<small class="warn">Missing</small>', w.dropped && '<small class="soft">Dropped</small>', w.score === null && !w.dropped && '<small class="soft">Not graded</small>', w.changed && '<small class="grades-tag">What if</small>'].filter(Boolean).join(' ');
      return `<li class="grades-score${w.changed ? ' grades-changed' : ''}"><span class="grades-what">${ui.esc(w.name)}<small class="soft">${[w.kind && ui.esc(w.kind), day(w.date)].filter(Boolean).join(', ')}</small>${tags ? `<span>${tags}</span>` : ''}</span>
        <span class="grades-points"><input id="grades-score-${id}" type="text" inputmode="decimal" data-in="score" data-id="${id}" value="${num(w.score)}" placeholder="–" aria-label="Score on ${ui.esc(w.name)}">
        <span>of</span><input id="grades-outof-${id}" type="text" inputmode="decimal" data-in="out_of" data-id="${id}" value="${num(w.out_of)}" aria-label="Points possible for ${ui.esc(w.name)}">
        <button data-do="delete" data-value="${id}" aria-label="Delete ${ui.esc(w.name)}" title="Delete (what if)">×</button></span></li>`;
    }).join('');
    const add = `<form class="when grades-add" data-do="add"><label class="grades-wide">New score, what if<input id="grades-new-name" name="name" placeholder="Name"></label>
      ${kinds.length ? `<label>Counts as${ui.pickOne('grades-new-kind', pick, g.kind, 'name="kind"')}</label>` : ''}
      <label>Score<input id="grades-new-score" name="score" type="text" inputmode="decimal" required></label><label>Out of<input id="grades-new-outof" name="out_of" type="text" inputmode="decimal" value="100" required></label><button>Add</button></form>`;

    return ui.plain(ui.esc(cls.name), `${head}<div class="grades-two"><div>${goal}<h3>Categories</h3>${weights || '<p class="soft">Nothing has been scored yet.</p>'}</div>
      <div><h3>Scores</h3>${scores ? `<ul class="grades-scores">${scores}</ul>` : '<p class="soft">No scores yet.</p>'}${add}</div></div>`, `c12${changes.length ? ' grades-whatif' : ''}`, changes.length ? 'What if' : [cls.period && `Period ${ui.esc(cls.period)}`, cls.room && `Room ${ui.esc(cls.room)}`].filter(Boolean).join(', '));
  }

  const none = text => `<p class="soft">${text}</p>`;
  function periods(d, ui) {
    const list = d.periods || [], on = list[S.period] ?? list.find(p => p.current) ?? list[0];
    const html = on ? `<div class="grades-picks" role="group" aria-label="Grading period">${list.map((p, i) => `<button data-do="period" data-value="${i}" aria-pressed="${p === on}">${ui.esc(p.name)}</button>`).join('')}</div>
      <p class="soft">${day(on.start)} to ${day(on.end)}${on.current ? ', now' : ''}${on.gpa ? `. GPA ${on.gpa.weighted} weighted, ${on.gpa.unweighted} unweighted` : ''}</p>
      ${on.classes ? on.classes.map(c => ui.row(c.name, `${shown(c.grade)} ${letter(c.grade)}`)).join('') || none('No grades in this period.') : none('Not loaded yet.')}` : none('Grading periods show up once StudentVUE sends them.');
    return ui.plain('Grading periods', html, 'c6');
  }
  function attendance(d, ui) {
    const a = d.attendance;
    const html = a ? `<div class="grades-totals">${Object.entries({excused: 'Excused', unexcused: 'Unexcused', tardies: 'Tardy', activities: 'Activities'}).map(([k, label]) => `<div><strong>${a.totals[k]}</strong><span>${label}</span></div>`).join('')}</div>
      ${a.days.slice(0, 12).map(x => ui.row(`${day(x.date)}${x.reason ? `, ${x.reason}` : ''}`, x.marks.map(m => `Period ${m.period} ${m.status}`).join(', ') || 'Absent')).join('') || none('No days listed.')}` : none('Attendance shows up once StudentVUE sends it.');
    return ui.plain('Attendance', html, 'c6');
  }
  const schedule = (d, ui) => ui.plain('Schedule', d.schedule?.length ? `<div class="scroll"><table class="grades-table"><thead><tr><th>Period</th><th>Class</th><th>Room</th><th>Teacher</th></tr></thead><tbody>${d.schedule.map(r => `<tr><td>${ui.esc(r.period)}</td><td>${ui.esc(r.course)}</td><td>${ui.esc(r.room)}</td><td>${ui.esc(r.teacher)}</td></tr>`).join('')}</tbody></table></div>` : none('Your schedule shows up once StudentVUE sends it.'), 'c7');
  const documents = (d, ui) => ui.plain('Documents', d.documents?.length ? d.documents.map(x => ui.row(x.name, [x.kind, day(x.date)].filter(Boolean).join(', '))).join('') : none('Report cards and other documents show up once StudentVUE sends them.'), 'c5');

  // Made-up classes, for the preview
  const w = (id, name, kind, date, score, out_of, more = {}) => ({id, name, kind, date, score, out_of, dropped: false, missing: false, note: '', ...more});
  const k = (name, weight, got, possible) => ({name, weight, got, possible});
  const c = (name, teacher, period, room, level, gradeNow, kinds, trend, work) => ({name, teacher, period, room, level, count: true, grade: gradeNow, kinds, trend, work, weighted: weighted(kinds)});
  const classes = [
    c('AP Chemistry', 'Ms. Rivera', '1', '214', 'ap', 91.6, [k('Tests', 60, 262, 300), k('Labs', 30, 147, 150), k('Homework', 10, 59, 60)], [93.8, 94.1, 93.2, 92.9, 93.4, 91.6],
      [w('1', 'Unit 4 Test: Kinetics', 'Tests', '2026-12-17', 82, 100), w('2', 'Titration Lab', 'Labs', '2026-12-10', 49, 50), w('3', 'Problem Set 9', 'Homework', '2026-12-08', 19, 20), w('4', 'Equilibrium Lab', 'Labs', '2026-12-21', null, 50, {missing: true, note: 'Missing'}),
        w('5', 'Unit 3 Test', 'Tests', '2026-11-19', 88, 100), w('6', 'Unit 2 Test', 'Tests', '2026-10-29', 92, 100), w('7', 'Warm-up quiz', 'Homework', '2026-10-20', 4, 10, {dropped: true})]),
    c('Honors English 10', 'Mr. Okafor', '2', '12', 'honors', 94.6, [k('Essays', 50, 188, 200), k('Reading', 50, 95.2, 100)], [92.0, 93.5, 94.0, 94.6], [w('11', 'Gatsby essay', 'Essays', '2026-12-15', 95, 100), w('12', 'Chapter check', 'Reading', '2026-12-03', 47.6, 50)]),
    c('Precalculus', 'Mrs. Lindqvist', '3', '108', 'regular', 87.4, [k('All work', 0, 437, 500)], [90.1, 89.0, 88.2, 87.4], [w('21', 'Trig identities test', 'All work', '2026-12-18', 76, 100), w('22', 'Homework 14', 'All work', '2026-12-11', 10, 10)]),
    c('World History', 'Mr. Abara', '4', '31', 'regular', 96.2, [k('All work', 0, 481, 500)], [95.0, 95.8, 96.2], [w('31', 'Revolutions project', 'All work', '2026-12-09', 98, 100)])];
  const sample = {
    classes, checked: '2026-12-22T16:00',
    periods: [{name: '1st Quarter', start: '2026-08-10', end: '2026-10-09', current: false, gpa: {weighted: '4.45', unweighted: '4.00'}, classes: [{name: 'AP Chemistry', grade: 94.0}, {name: 'Honors English 10', grade: 93.1}, {name: 'Precalculus', grade: 92.8}, {name: 'World History', grade: 95.4}]},
      {name: '2nd Quarter', start: '2026-10-12', end: '2026-12-18', current: true, classes: classes.map(x => ({name: x.name, grade: x.grade}))}],
    attendance: {totals: {excused: 3, unexcused: 0, tardies: 1, activities: 2}, days: [{date: '2026-11-13', reason: '', marks: [{period: '3', status: 'Tardy'}]}, {date: '2026-10-02', reason: 'Appointment', marks: [{period: '1', status: 'Excused'}, {period: '2', status: 'Excused'}]}]},
    schedule: classes.map(x => ({period: x.period, course: x.name, room: x.room, teacher: x.teacher})),
    documents: [{id: 'd1', name: 'Quarter 1 report card', kind: 'Report card', date: '2026-10-20'}, {id: 'd2', name: 'Fall progress report', kind: 'Progress report', date: '2026-09-14'}]};

  PARTS.grades = {
    title: 'Grades', place: 'school', sample,
    maths: {letter, shown, gpa, grade, changed, need, usualKind},
    draw: (d, ui) => gpaPanel(d, ui) + classPanel(d, ui) + detail(d, ui) + periods(d, ui) + attendance(d, ui) + schedule(d, ui) + documents(d, ui),
    empty: ui => ui.plain('Grades', '<div class="none"><p>Your classes, grades and GPA show up here once StudentVUE is connected.</p></div>', 'c12'),
    press(what, value, d, ui, button) {
      const cls = d.classes.find(c => c.name === S.open), changes = cls && (S.changes[cls.name] ??= []);
      if (what === 'open') { const name = d.classes[value].name; S.open = S.open === name ? null : name; ui.redraw(); if (S.open) document.getElementById('grades-goal')?.closest('.panel').scrollIntoView({block: 'nearest'}); return true; }
      if (what === 'count') { const c = d.classes[value]; c.count = !c.count; ui.tell('count', {name: c.name, count: c.count}); }
      else if (what === 'period') S.period = +value;
      else if (what === 'close') S.open = null;
      else if (what === 'reset') S.changes[cls.name] = [];
      else if (what === 'undo') changes.pop();
      else if (what === 'delete') changes.push({op: 'delete', id: value});
      else if (what === 'add') {
        const score = typed(value.score), out_of = typed(value.out_of);
        if (score == null || out_of == null) return true;
        changes.push({op: 'add', id: `new${++S.made}`, name: value.name.trim(), kind: value.kind || '', score, out_of});
        button.reset();
      } else return false;
      ui.redraw(); return true;
    },
    input(field, d, ui, kind) {
      if (kind !== 'change') return; // not at every key, so the page doesn't move while you type
      const what = field.dataset.in, later = () => setTimeout(() => ui.redraw()); // after Tab has moved on
      if (what === 'level') { const c = d.classes[field.dataset.i]; c.level = field.value; ui.tell('level', {name: c.name, level: c.level}); return later(); }
      const cls = d.classes.find(c => c.name === S.open); if (!cls) return;
      const g = S.goals[cls.name], changes = S.changes[cls.name] ??= [];
      if (what === 'goal') g.goal = +field.value;
      else if (what === 'kind') g.kind = field.value;
      else if (what === 'worth') g.worth = typed(field.value) || g.worth;
      else {
        const value = typed(field.value);
        if (value !== undefined) changes.push(what === 'weight' ? {op: 'weight', kind: field.dataset.kind, weight: value} : {op: 'edit', id: field.dataset.id, [what]: value});
      }
      later();
    }
  };
})();
