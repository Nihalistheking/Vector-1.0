'use strict';
// Study: the flipping card, what's due, your sets, the practice test and video notes. The app keeps the truth; this page draws it.
// In the web preview there's no app, so `pretend` plays its part with made-up data.
(() => {
  const turned = {}, typed = {}, picked = {}, open = new Set();  // what only the page knows, kept across redraws
  let clock = 0, blankOk = '', now = null;

  const cards = [
    {id: 'c1', kind: 'card', q: 'What does the mitochondrion do?', a: 'Makes most of the cell’s ATP', choices: [], why: 'It runs cellular respiration, which turns sugar into ATP.', source: 'your notes: Cell biology', exact: false, hint: ''},
    {id: 'c2', kind: 'choice', q: 'Which part of the cell makes proteins?', a: 'Ribosome', choices: ['Nucleus', 'Ribosome', 'Golgi body', 'Vacuole'], why: 'Ribosomes join amino acids into chains.', source: 'your notes: Cell biology', exact: false, hint: ''},
    {id: 'c3', kind: 'card', q: 'What is the word for water moving across a membrane?', a: 'Osmosis', choices: [], why: 'It moves toward the side with more dissolved stuff.', source: 'chapter 7.pdf', exact: true, hint: ''},
  ];
  const sample = {
    busy: '', note: '', quiz: null, test: null,
    due: {count: 5, later: 8, items: [{q: 'What does the mitochondrion do?', deck: 'Cell biology'}, {q: 'the strawberry', deck: 'Spanish food'}, {q: 'Moles of water from 2 mol of hydrogen?', deck: 'Limiting reactants'}]},
    decks: [{id: 'a', name: 'Cell biology', source: 'your notes: Cell biology', count: 14, known: 72, due: 2}, {id: 'b', name: 'Spanish food', source: 'general knowledge about Spanish food', count: 16, known: 45, due: 2},
      {id: 'c', name: 'Limiting reactants', source: 'chapter 9.pdf', count: 14, known: 30, due: 1}, {id: 'd', name: 'Causes of World War One', source: 'the video The road to 1914', count: 11, known: 0, due: 0}],
    results: [{name: 'Limiting reactants', score: 9, of: 14, when: '2026-12-20'}, {name: 'Cell biology', score: 12, of: 14, when: '2026-12-18'}],
    videos: [{id: 'abcdefghijk', title: 'The road to 1914', channel: 'A history teacher', deck: 'd', cut: false, summary: 'Why one killing in Sarajevo turned into a war across Europe.',
      ideas: [{at: '0:40', title: 'Alliances', idea: 'Europe had split into two sides that promised to defend each other.'}, {at: '4:15', title: 'The assassination', idea: 'Franz Ferdinand was shot in June 1914.'}],
      terms: [{term: 'Militarism', means: 'Building up armies and seeing force as the answer.'}], check: [{q: 'Who was assassinated in 1914?', a: 'Archduke Franz Ferdinand.'}]}],
    times: {test: 'Chemistry unit 4 test', when: 'on Monday', booked: [], blind: false, slots: [{value: '1', label: 'Tomorrow at 5 PM'}, {value: '2', label: 'Saturday at 11 AM'}, {value: '3', label: 'Sunday at 11 AM'}]},
    tests: [{name: 'Chemistry unit 4 test', day: 'Mon Dec 28'}, {name: 'Spanish vocab quiz', day: 'Wed Dec 30'}],
  };
  const sampleTest = () => ({id: 't1', name: 'Cell biology', minutes: 0, started: false, ends: null, answers: {}, result: null, marking: false, items: [
    {id: 'q1', kind: 'choice', q: 'Which part of the cell makes proteins?', choices: cards[1].choices},
    {id: 'q2', kind: 'short', q: 'What moves across a membrane in osmosis?', choices: []},
    {id: 'q3', kind: 'worked', q: 'A cell is 20 micrometers wide and drawn 4 centimeters wide. What is the magnification?', choices: []}]});

  const bar = (percent, label) => `<div class="bar" role="img" aria-label="${label}"><i style="width:${Math.max(0, Math.min(100, percent))}%"></i></div>`;
  const button = (what, text, value = '', cls = '') => `<button data-do="${what}" data-value="${value}"${cls ? ` class="${cls}"` : ''}>${text}</button>`;
  const lines = (esc, text) => esc(text).replace(/\n/g, '<br>');
  const line = (left, right) => `<div class="row"><span>${left}</span><span>${right}</span></div>`;  // ui.row escapes, and these hold markup
  const many = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

  function quizPanel(d, ui) {
    const {esc} = ui, q = d.quiz, c = q.card, number = q.asked ? `${q.right} of ${q.asked} right` : '';
    const front = `<p class="study-q">${esc(c.q)}</p>${c.kind === 'choice' ? `<div class="study-choices">${c.choices.map((x, i) => button('choose', `<b>${'ABCDE'[i]}</b><span>${esc(x)}</span>`, i)).join('')}</div>` : ''}${c.hint ? `<p class="study-hint">Hint: ${esc(c.hint)}</p>` : ''}<p class="study-tip soft">Tap to flip</p>`;
    const back = `<p class="study-a">${esc(c.a)}</p>${c.why ? `<p class="soft">${lines(esc, c.why)}</p>` : ''}<p class="study-tip soft">From ${esc(c.source)}</p>`;
    const last = q.last ? `<p class="study-last${q.last.right === false ? ' missed' : ''}" role="status"><i aria-hidden="true">${q.last.right ? '✓' : q.last.right === false ? '✗' : '·'}</i><span>${esc(q.last.line)}</span></p>` : '';
    return ui.plain(esc(q.name), `${last}
      <div class="study-flip" data-do="flip"><div class="study-card${turned[c.id] ? ' turned' : ''}" id="study-card"><div class="study-face study-front">${front}</div><div class="study-face study-back">${back}</div></div></div>
      <div class="study-row study-marks">${button('flip', 'Flip <kbd>F</kbd>')}${button('wrong', 'Missed it <kbd>←</kbd>')}${button('right', 'Got it <kbd>→</kbd>')}</div>
      ${c.kind === 'choice' ? '' : `<form data-do="typed" class="study-row study-type"><input id="study-answer" name="answer" data-in value="${esc(typed['study-answer'] || '')}" placeholder="Type it, or just say it" aria-label="Your answer" autocomplete="off"><button${q.checking ? ' disabled' : ''}>${q.checking ? 'Checking' : 'Check'}</button></form>`}
      <div class="study-row study-foot"><span class="soft">${q.of} in this set</span><span>${button('hint', 'Hint')}${button('skip', 'Skip')}${button('end', 'Stop')}</span></div>
      ${bar(100 * Math.min(q.asked, q.of) / q.of, `${Math.min(q.asked, q.of)} of ${q.of} done`)}`, 'c12 big', number);
  }

  function todayPanel(d, ui) {
    const {esc} = ui, t = d.times;
    const times = t ? `<div class="study-block"><p>Study times for <b>${esc(t.test)}</b> ${esc(t.when)}</p><div class="study-row">${t.slots.map(s => t.booked.includes(s.value) ? `<span class="fixed">✓ ${esc(s.label)}</span>` : button('book', esc(s.label), esc(s.value))).join('')}${button('no_times', 'Not now')}</div>${t.blind ? '<p class="warn study-small">I couldn’t check your calendar, so make sure you’re free.</p>' : '<p class="soft study-small">Nothing goes on your calendar until you pick one.</p>'}</div>`
      : d.tests.length ? `<div class="study-row">${button('suggest', 'Find me study times')}</div>` : '';
    return ui.plain('Today', `<div class="study-due"><span class="hero">${d.due.count}<small>to review</small></span>${d.due.count ? button('due', 'Review now', '', 'study-main') : '<span class="soft">You’re all caught up.</span>'}</div>
      ${d.due.items.slice(0, 3).map(i => line(`<span class="study-clip">${esc(i.q)}</span>`, `<span class="soft">${esc(i.deck)}</span>`)).join('')}
      ${d.due.later ? `<p class="soft study-small">${d.due.later} more coming back this week.</p>` : ''}
      ${d.tests.length ? `<div class="study-block">${d.tests.map(x => line(esc(x.name), `<span class="soft">${esc(x.day)}</span>`)).join('')}</div>` : ''}${times}`, 'c7 big');
  }

  function makePanel(d, ui) {
    const {esc} = ui, style = typed['study-style'] || 'quiz';
    return ui.plain('Make something new', `<form data-do="make" class="study-form">
        <input id="study-topic" name="topic" data-in value="${esc(typed['study-topic'] || '')}" placeholder="A topic, like limiting reactants" aria-label="Topic" autocomplete="off">
        <details data-open="paste"${open.has('paste') ? ' open' : ''}><summary>Paste notes to study from</summary><textarea id="study-material" name="material" data-in rows="4" aria-label="Notes to study from">${esc(typed['study-material'] || '')}</textarea></details>
        <div class="study-row">${ui.pickOne('study-style', {quiz: 'Quiz', cards: 'Flashcards', test: 'Practice test'}, style, 'name="style" data-in aria-label="What to make"')}<button class="study-main"${d.busy ? ' disabled' : ''}>Make it</button></div>
      </form>
      ${d.busy ? `<p class="study-busy" role="status">${esc(d.busy)}…</p>` : d.note ? `<p role="status">${esc(d.note)}</p>` : '<p class="soft study-small">You can also just say “quiz me on chapter 9”.</p>'}`, 'c5 big');
  }

  function setsPanel(d, ui) {
    const {esc} = ui;
    const sets = d.decks.map(x => `<div class="study-set"><div class="study-name"><b>${esc(x.name)}</b><span class="soft">${many(x.count, 'question')}${x.due ? `, ${x.due} due` : ''}</span></div>
      <div class="study-known">${bar(x.known, `${x.known}% known`)}<span>${x.known}% known</span></div><div class="study-acts">${button('quiz', 'Quiz', esc(x.id))}${button('test', 'Test', esc(x.id))}</div></div>`).join('');
    const past = d.results.length ? `<div class="study-block"><p class="soft study-small">Practice tests</p>${d.results.map(r => line(esc(r.name), `${r.score} of ${r.of}`)).join('')}</div>` : '';
    return ui.plain('Your sets', (sets || '<div class="none"><p>No sets yet. Make one, or say “flashcards for Spanish”.</p></div>') + past, 'c7');
  }

  function videoPanel(d, ui) {
    const {esc} = ui;
    const one = v => `<details class="study-video" data-open="${esc(v.id)}"${open.has(v.id) ? ' open' : ''}><summary>${esc(v.title)}</summary>
      <p class="soft">${esc(v.summary)}</p>
      ${v.ideas.map(i => `<div class="study-idea">${button('watch', esc(i.at), esc(`${v.id} ${i.at}`))}<div><b>${esc(i.title)}</b><p>${esc(i.idea)}</p></div></div>`).join('')}
      ${v.terms.length ? `<p class="study-head">Key terms</p>${v.terms.map(t => `<p><b>${esc(t.term)}:</b> ${esc(t.means)}</p>`).join('')}` : ''}
      ${v.check.length ? `<p class="study-head">Check yourself</p>${v.check.map((c, n) => `<details data-open="${esc(v.id)}-${n}"${open.has(`${v.id}-${n}`) ? ' open' : ''}><summary>${esc(c.q)}</summary><p class="soft">${esc(c.a)}</p></details>`).join('')}` : ''}
      ${v.cut ? '<p class="warn study-small">This video is very long, so the notes only cover the first part.</p>' : ''}
      ${v.deck ? `<div class="study-row">${button('video_quiz', 'Quiz me on it', esc(v.id), 'study-main')}</div>` : ''}</details>`;
    return ui.plain('Video notes', `<form data-do="video" class="study-row study-type"><input id="study-link" name="link" data-in value="${esc(typed['study-link'] || '')}" placeholder="Paste a YouTube link" aria-label="YouTube link" autocomplete="off"><button>Take notes</button></form>
      ${d.videos.map(one).join('') || '<p class="soft">Notes you take on videos are kept here.</p>'}`, 'c5');
  }

  const timeLeft = ends => { const s = Math.max(0, Math.round(ends - Date.now() / 1000)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')} left`; };
  const answered = t => { const all = {...t.answers, ...picked[t.id]}; return t.items.filter(i => String(all[i.id] || '').trim()).length; };

  function testPanel(d, ui) {
    const {esc} = ui, t = d.test, mine = {...t.answers, ...picked[t.id]}, title = `Practice test: ${esc(t.name)}`;
    if (t.result) {
      const r = t.result;
      return ui.plain(title, `<div class="study-due"><span class="hero">${r.score}<small>of ${r.of}, ${r.percent}%</small></span>${button('close_test', 'Done', '', 'study-main')}</div>
        <p class="study-next"><b>Study next:</b> ${esc(r.next)}</p>${r.unmarked ? `<p class="warn">${r.unmarked} couldn’t be marked, so they don’t count.</p>` : ''}
        ${r.misses.map(m => `<div class="study-miss"><p>${esc(m.q)}</p><p class="soft">You said: ${esc(m.said || 'nothing')}</p><p>Answer: <b>${esc(m.a)}</b></p>${m.why ? `<p class="soft">${lines(esc, m.why)}</p>` : ''}</div>`).join('') || '<p>No misses. Nice work.</p>'}
        ${r.misses.length ? '<p class="soft study-small">What you missed comes back for review tomorrow.</p>' : ''}`, 'c12 big', `${r.percent}%`);
    }
    if (t.marking) return ui.plain(title, '<p class="study-busy" role="status">Marking your test…</p>', 'c12 big');
    if (!t.started) return ui.plain(title, `<p>${many(t.items.length, 'question')}. You’ll get your score at the end.</p>
      <div class="study-row">${ui.pickOne('study-minutes', {0: 'No timer', 10: '10 minutes', 20: '20 minutes', 30: '30 minutes', 45: '45 minutes', ...(t.minutes ? {[t.minutes]: `${t.minutes} minutes`} : {})}, String(typed['study-minutes'] ?? t.minutes), 'data-in aria-label="Timer"')}${button('test_start', 'Start the test', '', 'study-main')}${button('close_test', 'Not now')}</div>`, 'c12 big');
    const questions = t.items.map((i, n) => `<li class="study-item"><p>${esc(i.q)}</p>${i.kind === 'choice'
      ? `<div class="study-choices">${i.choices.map((c, k) => `<button data-do="pick" data-value="${esc(i.id)} ${k}" aria-pressed="${mine[i.id] === c}"><b>${'ABCDE'[k]}</b><span>${esc(c)}</span></button>`).join('')}</div>`
      : i.kind === 'worked' ? `<textarea id="study-a-${esc(i.id)}" data-in data-q="${esc(i.id)}" rows="4" placeholder="Show your work, then your answer" aria-label="Answer to question ${n + 1}">${esc(mine[i.id] || '')}</textarea>`
        : `<input id="study-a-${esc(i.id)}" data-in data-q="${esc(i.id)}" value="${esc(mine[i.id] || '')}" placeholder="Your answer" aria-label="Answer to question ${n + 1}" autocomplete="off">`}</li>`).join('');
    const blank = t.items.length - answered(t);
    return ui.plain(title, `<ol class="study-test">${questions}</ol><div class="study-row study-foot"><span class="soft" id="study-count">${answered(t)} of ${t.items.length} answered</span>
      <span>${button('close_test', 'Leave the test')}${button('finish', blankOk === t.id && blank ? `Finish with ${blank} blank` : 'Finish and mark it', '', 'study-main')}</span></div>`, 'c12 big', t.ends ? `<span id="study-time" role="timer">${timeLeft(t.ends)}</span>` : '');
  }

  function finish(d, ui) {
    const t = d.test; if (!t || t.result || t.marking) return;
    clearInterval(clock); blankOk = '';
    if (ui.bridge) { t.marking = true; ui.tell('finish', {answers: {...t.answers, ...picked[t.id]}}); }
    else { t.result = {score: 2, of: 3, percent: 67, unmarked: 0, next: 'Practice magnification: drawn size divided by real size.', misses: [{q: t.items[2].q, said: picked[t.id]?.q3 || '', a: '2000 times', why: '4 centimeters is 40,000 micrometers, and 40,000 divided by 20 is 2,000.'}]}; }
    ui.redraw();
  }

  // ---- the preview: what the app would do, in small
  function pretend(what, value, d, ui) {
    let at = d.quiz ? cards.findIndex(c => c.id === d.quiz.card.id) : 0;
    const show = (i, more) => { delete turned[cards[i].id]; d.quiz = {name: 'Cell biology', style: 'quiz', asked: 0, right: 0, of: cards.length, flipped: false, checking: false, last: null, ...more, card: {...cards[i]}}; };
    if (what === 'quiz' || what === 'due' || what === 'video_quiz') show(0);
    else if (['right', 'wrong', 'choose', 'typed', 'idk'].includes(what) && d.quiz) {
      const c = d.quiz.card, ok = what === 'right' || (what === 'choose' && c.choices[+value] === c.a) || (what === 'typed' && value.answer.trim().toLowerCase() === c.a.toLowerCase());
      delete typed['study-answer'];
      show((at + 1) % cards.length, {asked: d.quiz.asked + 1, right: d.quiz.right + ok, last: {right: ok, line: ok ? `Right. ${c.why}` : `Not quite, it’s ${c.a}.`}});
    } else if (what === 'skip') show((at + 1) % cards.length, {asked: d.quiz.asked, right: d.quiz.right});
    else if (what === 'hint') d.quiz.card.hint = `It starts with ${d.quiz.card.a[0]}.`;
    else if (what === 'end') d.quiz = null;
    else if (what === 'test') d.test = sampleTest();
    else if (what === 'close_test') d.test = null;
    else if (what === 'test_start') { d.test.started = true; d.test.ends = +value ? Date.now() / 1000 + value * 60 : null; }
    else if (what === 'book') d.times.booked.push(value);
    else if (what === 'no_times') d.times = null;
    else if (what === 'suggest') d.times = {...sample.times, booked: []};
    else d.note = 'That works in the app.';
    ui.redraw();
  }

  PARTS.study = {
    title: 'Study', place: 'school',
    sample: JSON.parse(JSON.stringify(sample)),
    draw(d, ui) {
      now = d;
      if (d.test) return testPanel(d, ui);
      return (d.quiz ? quizPanel(d, ui) : todayPanel(d, ui) + makePanel(d, ui)) + setsPanel(d, ui) + videoPanel(d, ui);
    },
    after(box, d, ui) {
      now = d;
      box.querySelectorAll('details[data-open]').forEach(x => x.addEventListener('toggle', () => open[x.open ? 'add' : 'delete'](x.dataset.open)));
      const card = box.querySelector('#study-card'), id = d.quiz?.card.id;
      Object.keys(turned).forEach(k => k !== id && delete turned[k]);  // a card that comes round again starts face up
      // drawn the way it was, then turned the way it should be, so it really flips
      if (card && !!d.quiz.flipped !== !!turned[id]) { turned[id] = d.quiz.flipped; void card.offsetWidth; card.classList.toggle('turned', d.quiz.flipped); }
      clearInterval(clock);
      const t = d.test;
      if (t && t.started && t.ends && !t.result && !t.marking) clock = setInterval(() => {
        const label = document.getElementById('study-time'), left = t.ends - Date.now() / 1000;
        if (label) { label.textContent = timeLeft(t.ends); label.classList.toggle('warn', left < 60); }
        if (now?.test?.id !== t.id) clearInterval(clock); else if (left <= 0) finish(now, ui);
      }, 500);
    },
    input(field, d, ui, kind) {
      if (field.dataset.q && d.test) {
        const mine = picked[d.test.id] ??= {}; mine[field.dataset.q] = field.value;
        const count = document.getElementById('study-count'); if (count) count.textContent = `${answered(d.test)} of ${d.test.items.length} answered`;
        if (kind === 'change' && ui.bridge) ui.tell('answer', {id: field.dataset.q, text: field.value});
      } else typed[field.id] = field.value;
    },
    press(what, value, d, ui, b) {
      if (what === 'flip') {
        const card = document.getElementById('study-card'); if (!card || !d.quiz) return true;
        d.quiz.flipped = turned[d.quiz.card.id] = !turned[d.quiz.card.id]; card.classList.toggle('turned', d.quiz.flipped);
        if (ui.bridge) ui.tell('flip');
        return true;
      }
      if (what === 'pick') {
        const [id, k] = value.split(' '), t = d.test, choice = t.items.find(i => i.id === id).choices[+k];
        (picked[t.id] ??= {})[id] = choice;
        b.parentElement.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', x === b));
        document.getElementById('study-count').textContent = `${answered(t)} of ${t.items.length} answered`;
        if (ui.bridge) ui.tell('answer', {id, text: choice});
        return true;
      }
      if (what === 'finish') {
        if (answered(d.test) < d.test.items.length && blankOk !== d.test.id) { blankOk = d.test.id; ui.redraw(); } else finish(d, ui);
        return true;
      }
      if (what === 'test_start') value = document.getElementById('study-minutes').value;
      if (what === 'typed' && !value.answer.trim()) return true;
      if (what === 'video' && !value.link.trim()) return true;
      if (what === 'make') { if (!value.topic.trim()) { document.getElementById('study-topic').focus(); return true; } delete typed['study-topic']; delete typed['study-material']; }
      if (what === 'video') delete typed['study-link'];
      if (!ui.bridge) { pretend(what, value, d, ui); return true; }
      if (what === 'typed') delete typed['study-answer'];
      if (what === 'test_start') { ui.tell(what, value); return true; }
      return false;
    },
    key(key, d, ui) {
      if (!d?.quiz || d.test) return false;
      const k = key.toLowerCase();
      const what = k === 'f' || k === 'arrowup' ? 'flip' : k === 'arrowright' ? 'right' : k === 'arrowleft' ? 'wrong' : d.quiz.card.kind === 'choice' && +k >= 1 && +k <= d.quiz.card.choices.length ? 'choose' : '';
      if (!what) return false;
      const value = what === 'choose' ? String(+k - 1) : '';
      if (this.press(what, value, d, ui) !== true) ui.tell(what, value);
      return true;
    },
  };
})();
