'use strict';
// Assignments: what's coming, how far along each one is, and everything behind the one you've opened. See vector/parts/work.
(() => {
  const STEPS = ['Read', 'List', 'Rubric', 'Plan', 'Research', 'Write', 'Check', 'Document'];
  const typed = {};                                   // what you've typed but not sent, so a redraw never loses it
  let at = '', shownVersion = {}, seen = '';
  const one = d => d.list.find(a => a.id === at) || d.list[0];
  const n = x => String(Math.round(x * 10) / 10);

  // Eight pieces of a ring, one for each step
  const ring = (a, size) => {
    const piece = i => { const r = 19, from = (i * 45 - 86) * Math.PI / 180, to = (i * 45 - 53) * Math.PI / 180; return `<path class="${i < a.step ? 'did' : i === a.step && a.status === 'working' ? 'doing' : ''}" d="M${(24 + r * Math.cos(from)).toFixed(2)} ${(24 + r * Math.sin(from)).toFixed(2)}A${r} ${r} 0 0 1 ${(24 + r * Math.cos(to)).toFixed(2)} ${(24 + r * Math.sin(to)).toFixed(2)}"/>`; };
    return `<svg class="work-ring" viewBox="0 0 48 48" width="${size}" height="${size}" aria-hidden="true">${STEPS.map((_, i) => piece(i)).join('')}<text x="24" y="29" text-anchor="middle">${a.step >= 8 ? '✓' : a.status === 'new' ? '' : a.step + 1}</text></svg>`;
  };
  const says = a => a.gaps.length && a.step >= 5 ? `Needs you for ${a.gaps.length} thing${a.gaps.length === 1 ? '' : 's'}` : a.status === 'done' ? 'Ready' : a.status === 'new' ? 'Not started' : a.status === 'working' || a.status === 'go' ? a.words : {waiting: 'Look at the plan', limit: 'Paused until your limit resets', paused: 'Paused', you: 'Needs you', trouble: 'Hit a problem', nothing: 'Nothing to write'}[a.status] || a.words;
  const worried = a => (a.gaps.length > 0 && a.step >= 5) || ['you', 'trouble'].includes(a.status);

  // A draft as a page: titles, quotes, lists, tables, and gaps that stand out
  function page(text, ui) {
    const inline = s => ui.esc(s).replace(/\[\[Needs you: ([\s\S]+?)\]\]/g, '<mark class="work-gap">Needs you: $1</mark>').replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/(^|[^\w*])\*(?!\s)(.+?)\*(?![\w*])/g, '$1<i>$2</i>');
    return text.split(/\n\s*\n/).map(part => {
      const lines = part.split('\n').filter(x => x.trim()); if (!lines.length) return '';
      if (/^\s*\|/.test(lines[0])) return `<div class="scroll"><table>${lines.filter(x => !/^[\s|:-]+$/.test(x)).map((x, i) => `<tr>${x.trim().replace(/^\||\|$/g, '').split('|').map(c => i ? `<td>${inline(c.trim())}</td>` : `<th>${inline(c.trim())}</th>`).join('')}</tr>`).join('')}</table></div>`;
      let out = '', para = []; const end = () => { if (para.length) out += `<p>${inline(para.join(' '))}</p>`; para = []; };
      for (const x of lines) { const h = x.match(/^(#{1,4})\s+(.*)/), q = x.match(/^\s*>\s?(.*)/), li = x.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)/);
        if (h) { end(); out += h[1].length === 1 ? `<h3 class="work-title">${inline(h[2])}</h3>` : `<h4>${inline(h[2])}</h4>`; } else if (q) { end(); out += `<blockquote>${inline(q[1])}</blockquote>`; } else if (li) { end(); out += `<p class="work-item">${inline(x.trim().replace(/^[-*]\s/, '• '))}</p>`; } else if (/[=≈→]/.test(x) && x.length < 160) { end(); out += `<p class="work-item">${inline(x)}</p>`; } else para.push(x.trim()); }
      end(); return out; }).join('');
  }

  const area = (id, name, hint, ui, rows = 2) => `<textarea id="${ui.esc(id)}" name="${name}" data-in="typed" rows="${rows}" placeholder="${ui.esc(hint)}" aria-label="${ui.esc(hint)}">${ui.esc(typed[id] || '')}</textarea>`;
  const field = (id, name, hint, ui, value = '') => `<input type="text" id="${ui.esc(id)}" name="${name}" data-in="typed" placeholder="${ui.esc(hint)}" aria-label="${ui.esc(hint)}" value="${ui.esc(typed[id] ?? value)}">`;
  const form = (what, id, inside, button) => `<form class="work-form" data-do="${what}"><input type="hidden" name="id" value="${id}">${inside}<button class="work-main">${button}</button></form>`;
  const fold = (title, inside, open) => `<details class="work-fold"${open ? ' open' : ''}><summary>${title}</summary><div>${inside}</div></details>`;

  const list = (d, ui) => ui.plain('Coming up', `<div class="work-list">${d.list.map(a => `<button class="work-pick" data-do="see" data-value="${ui.esc(a.id)}" aria-pressed="${a.id === one(d).id}">${ring(a, 46)}<span><b>${ui.esc(a.title)}</b><small>${ui.esc([a.course, a.due].filter(Boolean).join(', '))}</small><small class="${worried(a) || a.soon ? 'warn' : ''}">${ui.esc(says(a))}</small></span></button>`).join('')}</div>`, 'c5', `${d.list.length}`);

  function hero(a, d, ui) {
    const v = a.versions.length === 1 || a.chosen >= 0 ? a.versions[Math.max(0, a.chosen)] : null, id = ui.esc(a.id), busy = a.status === 'working' || a.status === 'go';
    const buttons = [a.document && `<button class="work-main" data-do="open" data-value="${id}">Open the document</button>`, busy ? `<button data-do="pause" data-value="${id}">Pause</button>` : a.status !== 'done' && !(a.plan?.waiting) && `<button class="${a.document ? '' : 'work-main'}" data-do="start" data-value="${id}">${a.step ? 'Carry on' : 'Start'}</button>`].filter(Boolean).join('');
    return ui.plain(ui.esc(a.title), `<div class="work-hero"><div><p class="soft">${ui.esc([a.course, a.due].filter(Boolean).join(', '))}</p><p class="work-now${worried(a) ? ' warn' : ''}">${ui.esc(a.status === 'done' ? (a.gaps.length ? says(a) : 'Ready for you') : a.words || says(a))}</p></div>${v && v.score !== null ? `<div class="work-score"><span class="hero">${n(v.score)}<small>of ${n(v.of)}</small></span></div>` : ''}</div>
      <ol class="work-rail" aria-label="Steps">${STEPS.map((s, i) => `<li class="${i < a.step ? 'did' : i === a.step && a.status !== 'new' ? (busy ? 'doing' : 'here') : ''}"${i === a.step ? ' aria-current="step"' : ''}><i></i><span>${s}</span></li>`).join('')}</ol>
      ${buttons ? `<div class="chips">${buttons}</div>` : ''}<p class="soft">You always turn it in yourself.</p>`, 'c7 big', a.document ? (a.document.drive ? 'In your Drive' : 'Word file on this Mac') : '');
  }

  const plan = (a, ui) => a.plan && a.plan.waiting ? ui.plain('Does this plan sound good?', `<p>${ui.esc(a.plan.summary)}</p><p class="soft">Main idea: ${ui.esc(a.plan.idea)}</p>${a.plan.parts.length ? `<ol class="work-parts">${a.plan.parts.map(p => `<li><b>${ui.esc(p.name)}</b> <span class="soft">${ui.esc(p.what)}</span></li>`).join('')}</ol>` : ''}
      ${a.no_ai ? `<p class="warn">The instructions say “${ui.esc(a.no_ai.replace(/\.$/, ''))}.” I won’t write anything until you say so.</p>` : ''}${a.rubric.by === 'Vector' ? '<p class="soft">I didn’t find a rubric, so I made one. If your teacher gave you one somewhere else, add it below.</p>' : ''}
      <div class="chips"><button class="work-main" data-do="plan_ok" data-value="${ui.esc(a.id)}">Go ahead</button></div>${form('change', ui.esc(a.id), area(`w-change-${a.id}`, 'text', 'Or tell me your idea, or what to change', ui), 'Change the plan')}`, 'c12') : '';

  const gaps = (a, ui) => a.gaps.length ? ui.plain('Only you know this', a.gaps.map(g => `<div class="work-ask"><p>${ui.esc(g.question)}</p>${g.why ? `<p class="soft">${ui.esc(g.why)}</p>` : ''}<form class="work-form" data-do="answer"><input type="hidden" name="id" value="${ui.esc(a.id)}"><input type="hidden" name="gap" value="${ui.esc(g.id)}">${area(`w-gap-${a.id}-${g.id}`, 'text', 'Type your answer', ui)}<button class="work-main">Use this</button></form></div>`).join(''), 'c12', 'I won’t make anything up') : '';

  const idea = (a, ui) => a.idea_problem ? ui.plain('Your idea could lose points', `<p class="warn">${ui.esc(a.idea_problem)}</p>${a.idea_fix ? `<p>${ui.esc(a.idea_fix)}</p>` : ''}`, 'c12') : '';

  const needs = (a, ui) => a.needs.length ? ui.plain('What it asks for', `<ul class="work-needs">${a.needs.map(x => `<li class="${x.done === true ? 'did' : x.done === false && !x.yours ? 'not' : ''}"><i aria-label="${x.done === true ? 'Done' : x.yours ? 'Yours' : 'Not yet'}"></i><div>${ui.esc(x.what)}<small>${x.words ? `“${ui.esc(x.words)}”` : 'I couldn’t find the exact words for this one'}${x.yours ? ' This one’s yours.' : ''}</small></div></li>`).join('')}</ul>`, 'c5', a.needs.some(x => x.done !== null) ? `${a.needs.filter(x => x.done).length} of ${a.needs.length}` : '') : '';

  function rubric(a, ui) {
    const which = shownVersion[a.id] ?? Math.max(0, a.chosen), v = a.versions[which], scored = v && v.score !== null;
    const lines = scored ? v.lines : a.rubric.lines; if (!lines.length) return '';
    return ui.plain('Rubric', `${a.versions.length > 1 ? `<div class="chips">${a.versions.map((x, i) => `<button data-do="version" data-value="${i}" aria-pressed="${i === which}">${ui.esc(x.name)}</button>`).join('')}</div>` : ''}<div class="work-lines">${lines.map(x => `<div><div class="row"><b>${ui.esc(x.name)}</b><span class="${scored && x.points < x.of ? '' : 'soft'}">${scored ? `${n(x.points)} of ${n(x.of)}` : `${n(x.of)} points`}</span></div>${scored ? `<div class="bar"><i style="width:${x.of ? 100 * x.points / x.of : 0}%"></i></div><p>${ui.esc(x.reason)}</p>${x.better && x.points < x.of ? `<p class="soft">To get more: ${ui.esc(x.better)}</p>` : ''}` : `<p class="soft">${ui.esc(x.wants)}</p>`}</div>`).join('')}</div>
      ${scored && v.rounds.length > 1 ? `<p class="soft">Each check scored ${v.rounds.map(n).join(', ')}. I kept the best one.</p>` : ''}${fold(a.rubric.by === 'Vector' ? 'I have my teacher’s rubric' : 'Use a different rubric', form('rubric', ui.esc(a.id), area(`w-rubric-${a.id}`, 'text', 'Paste it, or a link, or where the file is', ui), 'Use this rubric'))}`, 'c7', a.rubric.by === 'teacher' ? 'From your teacher' : 'Made by Vector');
  }

  function drafts(a, ui) {
    if (!a.versions.length) return '';
    const many = a.versions.length > 1;
    const body = many ? `<p class="soft">Three different ways to do it. Pick one, and I’ll make a clean document with only that.</p><div class="work-side" tabindex="0" aria-label="Versions side by side">${a.versions.map((v, i) => `<article class="${a.chosen === i ? 'on' : ''}"><header><b>${ui.esc(v.name)}</b><span class="soft">${v.score === null ? 'Not checked yet' : `${n(v.score)} of ${n(v.of)}`}</span></header><div class="work-page" tabindex="0">${page(v.body, ui)}</div>${a.chosen === i ? '<p class="soft">You picked this one.</p>' : `<button data-do="choose" data-value="${i}">Pick this one</button>`}</article>`).join('')}</div>` : `<div class="work-page" tabindex="0">${page(a.versions[0].body, ui)}</div>`;
    return ui.plain(many ? 'Versions' : 'The draft', `${body}${form('change', ui.esc(a.id), area(`w-edit-${a.id}`, 'text', 'Tell me what to change', ui), 'Change it')}
      ${a.drafts.length ? fold(`Earlier drafts (${a.drafts.length})`, a.drafts.map(x => `<div class="row"><span>${ui.esc(x.what)}<br><span class="soft">${ui.esc(x.at)}, ${x.words} words</span></span><button data-do="open_draft" data-value="${x.n}">Open</button></div>`).join('')) : ''}`, 'c12', many ? '' : `${a.versions[0].words} words`);
  }

  function sources(a, ui) {
    if (!a.sources.length && !a.left_out.length && !a.skipped.length) return '';
    return ui.plain('Sources', `<div class="work-sources">${a.sources.map(s => `<div><div class="row"><span><b>${ui.esc(s.title)}</b><br><span class="soft">${ui.esc([s.who || 'No author given', s.where, s.date].filter(Boolean).join(', '))}</span></span><button data-do="open_source" data-value="${s.n}" aria-label="Open ${ui.esc(s.title)}">Open</button></div>${s.quotes.map(q => `<blockquote>“${ui.esc(q.words)}”${q.page ? ` <span class="soft">${ui.esc(q.page)}</span>` : ''}</blockquote>`).join('')}${s.unsure.length ? `<p class="soft">I couldn’t confirm the ${ui.esc(s.unsure.join(' or '))}, so I left it out.</p>` : ''}${s.used || !a.versions.length ? '' : '<p class="soft">Not used in the draft.</p>'}</div>`).join('')}</div>
      ${a.step > 4 && a.sources.length < a.want ? `<p class="warn">I wanted ${a.want} sources and could only confirm ${a.sources.length}.</p>` : ''}
      ${a.left_out.length ? fold(`Left out because I couldn’t confirm it (${a.left_out.length})`, a.left_out.map(x => `<div>“${ui.esc(x.words)}”<br><span class="soft">${ui.esc(x.why)}</span></div>`).join('')) : ''}${a.skipped.length ? fold(`Didn’t use (${a.skipped.length})`, a.skipped.map(x => `<div>${ui.esc(x.title)}<br><span class="soft">${ui.esc(x.why)}</span></div>`).join('')) : ''}`, 'c7', a.sources.length ? 'Every quote checked' : '');
  }

  const log = (a, ui) => a.log.length ? ui.plain('Work log', `<ol class="work-log" tabindex="0">${a.log.map(x => `<li><span>${ui.esc(x.at)}</span>${ui.esc(x.what)}</li>`).join('')}</ol>`, 'c5') : '';

  const add = (d, ui) => ui.plain('Give me an assignment', `${form('add', '', `${area('w-add', 'text', 'Paste the instructions, a link, or where the file is', ui, 3)}${field('w-title', 'title', 'What it’s called (if you like)', ui)}`, 'Start on it')}<p class="soft">New ones on Schoology start by themselves once it’s connected.</p>`, 'c7');
  const setup = (d, ui) => ui.plain('Set up', `${form('name', '', field('w-name', 'text', 'The name that goes on your papers', ui, d.name), 'Save')}
      <div class="row"><span>Schoology<br><span class="soft">Sign in once in my own window, then close it.</span></span><button data-do="sign_in">Sign in</button></div>
      ${d.libraries.map(l => `<div class="row"><span>${ui.esc(l.name)}<br><span class="soft">I look here first.</span></span><button class="slight" data-do="drop_library" data-value="${ui.esc(l.url)}">Remove</button></div>`).join('')}
      ${fold('Add a school database', form('library', '', `${field('w-lib', 'title', 'What it’s called', ui)}${field('w-liburl', 'text', 'Its web address', ui)}`, 'Add it'))}`, 'c5', d.name ? '' : 'Your name is missing');

  PARTS.work = {
    title: 'Assignments', place: 'school',
    empty: ui => add({}, ui) + setup({name: '', libraries: []}, ui),
    draw(d, ui) {
      if (d.see && d.see !== seen) at = d.see; seen = d.see;
      if (!d.list.length) return this.empty(ui);
      const a = one(d); at = a.id;
      return [list(d, ui), hero(a, d, ui), plan(a, ui), gaps(a, ui), idea(a, ui), needs(a, ui), rubric(a, ui), drafts(a, ui), sources(a, ui), log(a, ui), add(d, ui), setup(d, ui)].join('');
    },
    input(f) { typed[f.id] = f.value; },
    press(what, value, d, ui, from) {
      if (what === 'see') { at = value; ui.redraw(); return true; }
      if (what === 'version') { shownVersion[at] = +value; ui.redraw(); return true; }
      if (from?.tagName === 'FORM') {
        if (!String(value.text || '').trim()) { from.querySelector('textarea,input[type=text]')?.focus(); return true; }
        from.querySelectorAll('[data-in]').forEach(f => { delete typed[f.id]; if (what !== 'name') f.value = ''; });
      }
      if (['open_draft', 'open_source', 'choose'].includes(what)) { value = {id: at, n: String(value)}; if (ui.bridge) { ui.tell(what, value); return true; } }
      return ui.bridge ? false : pretend(what, value, d, ui);
    },
  };

  // The web preview, where there's no Vector behind the page
  function pretend(what, value, d, ui) {
    const a = d.list?.find(x => x.id === (value?.id || value)) || (d.list && one(d)), say = words => a.log.unshift({at: 'Just now', what: words}); if (!a) return true;
    if (what === 'answer') { a.gaps = a.gaps.filter(g => g.id !== value.gap); say('You answered a question'); }
    if (what === 'start') { a.status = 'working'; a.words = 'Reading the instructions'; say('Started'); }
    if (what === 'pause') { a.status = 'paused'; a.words = 'Paused. Press Start to carry on'; say('Paused'); }
    if (what === 'plan_ok') { a.plan.waiting = false; a.status = 'working'; a.step = 5; a.words = 'Writing the draft'; say('You said the plan is good'); }
    if (what === 'choose') { a.chosen = +value.n; shownVersion[a.id] = +value.n; say(`You picked version ${+value.n + 1}`); }
    ui.redraw(); return true;
  }

  // Made up, for the preview
  const base = {soon: false, words: '', needs: [], no_ai: '', rubric: {by: '', lines: []}, plan: null, idea_problem: '', idea_fix: '', gaps: [], versions: [], chosen: -1, sources: [], want: 0, left_out: [], skipped: [], drafts: [], document: null, log: []};
  const marks = (...list) => list.map(([name, points, of, reason, better = '']) => ({name, points, of, reason, better}));
  PARTS.work.sample = {see: '', name: 'Maya Rivera', libraries: [{name: 'Harbor Library Database', url: 'https://db.example.org'}], schoology: '', list: [
    {...base, id: 'lantern', title: 'The Lantern Tax essay', course: 'AP US History', due: 'Due Friday', step: 8, status: 'done', words: 'Ready for you', document: {drive: true, checked: true, name: 'Maya Rivera-AP US History-The Lantern Tax essay'},
      needs: [{what: '600 to 900 words', words: 'Write an essay of 600 to 900 words', done: true}, {what: 'At least three sources in MLA format', words: 'Use at least 3 sources and cite them in MLA format', done: true}, {what: 'One quote from someone who was there', words: 'Include one eyewitness quote', done: true}, {what: 'A rule in your own life that felt unfair', words: 'End with a rule in your own life that felt unfair', done: false}, {what: 'Hand it in by Friday', words: 'Due Friday at 11:59 PM', done: false, yours: true}],
      rubric: {by: 'teacher', lines: []}, plan: {summary: '', idea: '', parts: [], waiting: false}, gaps: [{id: 'g1', question: 'What rule in your own life felt unfair, and what happened?', why: 'The last paragraph needs a real example from you.'}],
      versions: [{name: '', words: 742, score: 94, of: 100, rounds: [81, 90, 94, 93], lines: marks(['Thesis', 20, 20, 'The first paragraph makes one clear claim, and every section comes back to it.'], ['Evidence', 36, 40, 'Three sources back up the main points. The money section leans on one of them.', 'Add one number about how much a family paid.'], ['Explanation', 28, 30, 'Most quotes are explained well. The second one ends its paragraph without a comment.', 'Say in one sentence why the fishermen’s words matter.'], ['Writing', 10, 10, 'Clear, varied sentences and no spelling mistakes.']),
        body: '# A Tax on the Dark\n\nThe lantern tax angered the harbor towns because it charged people for staying safe. Sailors called it “a tax on the dark” (Fenwick). It reached every family that owned a lamp, and it reached them every single night.\n\nFishermen felt it most. One historian explains that they “paid twice, once for the boat and once for the light it carried” (Marsh 42). That made an ordinary night of work feel like a punishment.\n\n[[Needs you: What rule in your own life felt unfair, and what happened?]]'}],
      sources: [{n: 1, title: 'The Lantern Tax', who: 'Rosa Fenwick', where: 'history.example.gov', date: '12 Mar. 2019', used: true, unsure: [], quotes: [{words: 'sailors called it a tax on the dark', page: ''}]}, {n: 2, title: 'Lamps and Laws', who: 'Tobias Marsh', where: 'Example University Press', date: '1987', used: true, unsure: [], quotes: [{words: 'Fishermen paid twice, once for the boat and once for the light it carried', page: 'p. 42'}, {words: 'No clerk could say where the money went', page: 'p. 57'}]}, {n: 3, title: 'Riot Night', who: '', where: 'Harbor Museum', date: '', used: true, unsure: ['date'], quotes: [{words: 'Three hundred people put out their lamps on the same night', page: ''}]}], want: 3,
      left_out: [{words: 'the governor laughed at the poor', why: 'It was in a draft, but not in any source, so I took it out'}], skipped: [{title: 'Lamp taxes explained', why: 'There wasn’t enough there to read.'}],
      drafts: [{n: 3, what: 'Round 3', at: 'Dec 21, 7:42 PM', words: 742}, {n: 2, what: 'Round 2', at: 'Dec 21, 7:31 PM', words: 718}, {n: 1, what: 'First draft', at: 'Dec 21, 7:20 PM', words: 655}],
      log: [{at: 'Dec 21, 7:49 PM', what: 'Made the document in your Drive'}, {at: 'Dec 21, 7:46 PM', what: 'Finished checking. It scores 94 of 100'}, {at: 'Dec 21, 7:31 PM', what: 'Caught 1 quote that wasn’t real, and took it out'}, {at: 'Dec 21, 7:20 PM', what: 'First draft (655 words)'}, {at: 'Dec 21, 7:12 PM', what: 'Read and confirmed 3 sources'}, {at: 'Dec 21, 7:05 PM', what: 'You said the plan is good'}, {at: 'Dec 21, 7:03 PM', what: 'Used your teacher’s rubric'}, {at: 'Dec 21, 7:02 PM', what: 'Found 5 things it asks for'}]},
    {...base, id: 'story', title: 'A story about the sea', course: 'English 10 Honors', due: 'Due Jan 8', step: 8, status: 'done', words: 'Ready for you', document: {drive: true, checked: true, name: ''}, needs: [{what: 'One to two pages', words: '1-2 pages, double spaced', done: true}, {what: 'A clear setting', words: 'The reader should know where we are', done: true}], rubric: {by: 'Vector', lines: []},
      versions: [['Letters', 91, '# What the Keeper Wrote\n\nDear Ana,\n\nThe lamp went out again last night, and I let it. I sat on the step and listened to the boats find their own way home.'], ['A ghost', 88, '# Salt\n\nNobody told the drowned girl that the ferry had stopped running. She waited at the end of the pier with her ticket, the way you wait for something you’re sure of.'], ['One long night', 93, '# Until Six\n\nAt midnight the radio said the storm would miss us. At one it said nothing. By two my father was tying the chairs down and singing, which is how I knew.']].map(([name, score, body]) => ({name, body, score, of: 100, words: 410, rounds: [score - 6, score], lines: marks(['Setting', 24, 25, 'We know where we are by the second sentence.', 'Name one smell.'], ['Voice', score - 59, 40, 'The voice stays the same all the way through.', 'Let one line surprise us.'], ['Structure', 35, 35, 'It ends on the right moment.'])})),
      log: [{at: 'Dec 20, 5:10 PM', what: 'Finished checking all three versions'}]},
    {...base, id: 'enzyme', title: 'Enzyme lab report', course: 'AP Biology', due: 'Due tomorrow', soon: true, step: 5, status: 'waiting', words: 'Have a look at the plan. I’ll start writing at 4:30 PM if I don’t hear from you.', needs: [{what: 'A graph of your results', words: 'Include a graph of your data', done: null}, {what: 'An error analysis', words: 'Discuss two sources of error', done: null}], no_ai: '', rubric: {by: 'Vector', lines: [{name: 'Method', of: 30, wants: 'Clear enough to repeat'}, {name: 'Data', of: 40, wants: 'A labeled graph and a table'}, {name: 'Error analysis', of: 30, wants: 'Two real sources of error'}]},
      plan: {summary: 'I’d open with what the enzyme does, then your method and your numbers, then what could have gone wrong.', idea: 'Heat speeds the enzyme up until it stops working', parts: [{name: 'Question', what: 'What temperature works best?'}, {name: 'Results', what: 'Your table and a graph'}, {name: 'Errors', what: 'Two things that could have changed the numbers'}], waiting: true}, gaps: [{id: 'g1', question: 'What temperatures did your group measure, and what did you get?', why: 'Only your notebook has the numbers.'}], log: [{at: 'Dec 22, 4:00 PM', what: 'Made a plan and asked you about it'}]},
    {...base, id: 'map', title: 'Old map worksheet', course: 'World Geography', due: 'Due Jan 12', step: 0, status: 'new', words: 'Press Start when you want me to begin'},
  ]};
})();
