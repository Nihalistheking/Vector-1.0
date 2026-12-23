'use strict';
// The Care page: everything Vector changed, with a way back, how well it's been doing, and what it's learned.
(() => {
  const NOW = Date.now() / 1000;
  const when = (at, now) => {
    const then = new Date(at * 1000), days = Math.round((new Date(now * 1000).setHours(0, 0, 0, 0) - new Date(then).setHours(0, 0, 0, 0)) / 864e5);
    const time = then.toLocaleTimeString('en-US', {hour: 'numeric', minute: '2-digit'});
    return days === 0 ? time : days === 1 ? `Yesterday, ${time}` : `${then.toLocaleDateString('en-US', {month: 'short', day: 'numeric'})}, ${time}`;
  };
  const size = bytes => bytes >= 1e9 ? `${(bytes / 1e9).toFixed(1)} GB` : `${Math.max(0, Math.round(bytes / 1e6))} MB`;

  function timeline(d, ui) {
    const rows = d.actions.map(a => `<li class="care-did${a.undone ? ' care-undone' : ''}">
      <time>${when(a.at, d.now)}</time>
      <span><b>${ui.esc(a.title)}</b>${a.can ? '' : `<small class="warn">${ui.esc(a.note || 'This can’t be undone.')}</small>`}</span>
      <span class="care-acts">${a.link ? `<button data-do="open" data-value="${a.id}">Open</button>` : ''}${!a.can ? '' : a.undone ? '<small class="soft">Undone</small>' : `<button data-do="undo" data-value="${a.id}" aria-label="Undo: ${ui.esc(a.title)}">Undo</button>`}</span></li>`).join('');
    return ui.plain('What Vector did', (d.said ? `<p class="care-said" role="status">${ui.esc(d.said)}</p>` : '')
      + (d.redo ? `<div class="care-redo"><span class="soft">Last undone: ${ui.esc(d.redo)}</span><button data-do="redo">Redo</button></div>` : '')
      + (rows ? `<ul class="care-list">${rows}</ul>` : '<p class="soft">Nothing yet. Every file, reminder and setting it changes is listed here, with a way back.</p>'), 'c7');
  }

  function goBack(d, ui) {
    return ui.plain('Go back to a time', `<p class="soft">Everything Vector changed since then goes back. It tells you how many things that is and asks first. Newer work of yours is never written over.</p>
      <div class="care-row"><button data-do="back" data-value="hour">An hour ago</button><button data-do="back" data-value="morning">This morning</button><button data-do="back" data-value="yesterday">Yesterday</button></div>
      <form data-do="back" class="care-row"><input type="datetime-local" id="care-when" name="when" required aria-label="A date and time"><button>Go back to this</button></form>
      <p class="soft">Copies use ${size(d.space.used)} of ${size(d.space.cap)}. The oldest go first.</p>`, 'c5');
  }

  function scores(d, ui) {
    const bars = d.days.map(x => `<li title="${ui.esc(x.day)}: ${x.score} from ${x.count} ${x.count === 1 ? 'check' : 'checks'}"><b>${x.score}</b><i style="height:${x.score * 8}px"></i><span>${ui.esc(x.day)}</span></li>`).join('');
    const recent = d.recent.map(r => `<li><b class="${r.score < 6 ? 'warn' : ''}">${r.score}</b><span>${ui.esc(r.job)}<small>${r.by === 'you' ? '' : 'Could be better: '}${ui.esc(r.better)}</small></span></li>`).join('');
    return ui.plain('How it’s going', (bars ? `<ol class="care-bars" aria-label="Average score each day, out of 10">${bars}</ol><ul class="care-recent">${recent}</ul>` : '<p class="soft">Scores show up after Vector finishes something. What you say about it counts most.</p>')
      + `<p class="soft">${ui.esc(d.checking)}</p>`, 'c5');
  }

  function lessons(d, ui) {
    const rows = d.lessons.map(l => `<li class="care-lesson${l.on ? '' : ' care-off'}">
      <button class="switch" role="switch" aria-checked="${l.on}" data-do="lesson" data-value="${l.id}" aria-label="Use this lesson: ${ui.esc(l.text)}"></button>
      <span><b>${ui.esc(l.text)}</b>${l.why ? `<small class="${l.why.startsWith('Dropped') ? 'warn' : 'soft'}">${ui.esc(l.why)}</small>` : ''}
        ${l.from.map(f => `<small>${ui.esc(f.day)}, from ${f.by === 'you' ? 'what you said' : 'its own check'} on “${ui.esc(f.job)}”: ${ui.esc(f.why)}</small>`).join('')}</span>
      <button data-do="forget" data-value="${l.id}" aria-label="Delete: ${ui.esc(l.text)}">Delete</button></li>`).join('');
    return ui.plain('Lessons', rows ? `<ul class="care-list">${rows}</ul>` : '<p class="soft">When something falls short twice, one short lesson appears here. You can switch it off or delete it.</p>', 'c12');
  }

  function night(d, ui) {
    const n = d.night || {last: {}, ideas: []}, did = [['read', 'things read'], ['marked', 'answers marked'], ['ideas', 'new ideas']].filter(([k]) => n.last[k]).map(([k, w]) => `<span><b>${n.last[k]}</b> ${w}</span>`).join('');
    const ideas = n.ideas.map(i => `<li class="care-idea"><span><b>${ui.esc(i.idea)}</b><small>${ui.esc(i.why)}</small></span><span class="care-acts">${i.routine ? `<button data-do="idea_yes" data-value="${i.id}">Set it up</button><button data-do="idea_no" data-value="${i.id}">No thanks</button>` : `<button data-do="idea_no" data-value="${i.id}">Got it</button>`}</span></li>`).join('');
    return ui.plain('While you were away', `${n.now ? `<p role="status">Qwen4 is working: ${ui.esc(n.now.toLowerCase())}.</p>` : ''}${did ? `<p class="care-night">${did}</p>` : n.now ? '' : '<p class="soft">When you’re away and plugged in, Qwen4 reads what’s new, marks Vector’s answers and looks for ways to do better. It never leaves this Mac, and it only suggests.</p>'}${ideas ? `<ul class="care-list">${ideas}</ul>` : ''}`, 'c12');
  }

  PARTS.care = {
    title: 'Care', place: 'care',
    sample: {
      now: NOW, redo: 'Renamed notes.txt to Bio notes.txt', said: '', checking: 'Claude marks big jobs right away. Qwen4 marks the rest while you’re away.', trouble: [],
      night: {now: '', last: {read: 212, marked: 9, ideas: 2}, ideas: [{id: 2, idea: 'Get your briefing by itself every weekday at 7.', why: 'You asked for it 8 times in two weeks, mostly before school.', routine: 'every weekday at 7, brief me'}, {id: 1, idea: 'Say which account when you search Google. It’s about three times quicker.', why: 'Searching all of them took over 20 seconds, three times this week.', routine: ''}]},
      space: {used: 412e6, cap: 20e9},
      actions: [
        {id: 9, at: NOW - 600, title: 'Changed Gatsby essay.docx', can: true, undone: false, note: '', link: false},
        {id: 8, at: NOW - 2400, title: 'Sent a message to Sam', can: false, undone: false, note: 'A sent message can’t be unsent.', link: false},
        {id: 7, at: NOW - 3300, title: 'Added the reminder “Sign the permission slip”', can: true, undone: false, note: '', link: false},
        {id: 6, at: NOW - 7200, title: 'Renamed notes.txt to Bio notes.txt', can: true, undone: true, note: '', link: false},
        {id: 5, at: NOW - 90000, title: 'Update in Google Docs: Lab report', can: false, undone: false, note: 'Google keeps the older versions: open the file, then File, Version history.', link: true},
        {id: 4, at: NOW - 95000, title: 'Moved old draft.docx to the Trash', can: true, undone: false, note: '', link: false}],
      days: [{day: 'Dec 17', score: 6.8, count: 4}, {day: 'Dec 18', score: 7.2, count: 6}, {day: 'Dec 19', score: 7.0, count: 3}, {day: 'Dec 20', score: 7.9, count: 5}, {day: 'Dec 21', score: 8.3, count: 7}, {day: 'Dec 22', score: 8.6, count: 2}],
      recent: [{job: 'Make a study guide for chapter 9', score: 8.5, better: 'Group the terms by topic.', by: 'vector'}, {job: 'What’s due this week?', score: 3, better: 'You said “that was too long”.', by: 'you'}],
      lessons: [
        {id: 1, text: 'Keep answers short and lead with the point.', on: true, why: '', from: [{day: 'Dec 20', job: 'What’s due this week?', why: 'You said “that was too long”.', by: 'you'}]},
        {id: 2, text: 'Put dates next to every deadline you mention.', on: true, why: '', from: [{day: 'Dec 18', job: 'Plan my week', why: 'Deadlines had no dates.', by: 'vector'}]},
        {id: 3, text: 'Use a table when comparing three or more things.', on: false, why: 'Dropped: style scores didn’t improve (7.5 before, 7.2 after).', from: [{day: 'Dec 10', job: 'Compare summer programs', why: 'Hard to compare in prose.', by: 'vector'}]}]
    },
    draw(d, ui) {
      const trouble = d.trouble.length ? ui.plain('Something keeps failing', d.trouble.map(t => `<p class="warn">${ui.esc(t)}</p>`).join(''), 'c12') : '';
      return `${trouble}${night(d, ui)}${timeline(d, ui)}<div class="care-side">${goBack(d, ui)}${scores(d, ui)}</div>${lessons(d, ui)}`;
    },
    empty: ui => ui.plain('Care', '<p class="soft">This fills up once Vector has done something.</p>', 'c12'),
    press(what, value, d, ui) {
      if (ui.bridge) return false;  // the real app does it; the preview changes its made-up data
      const id = +value;
      if (what === 'lesson') { const l = d.lessons.find(l => l.id === id); l.on = !l.on; l.why = l.on ? '' : 'You switched this off.'; }
      else if (what === 'forget') d.lessons = d.lessons.filter(l => l.id !== id);
      else if (what === 'undo') { const a = d.actions.find(a => a.id === id); a.undone = true; d.redo = a.title; }
      else if (what === 'redo') { const a = d.actions.find(a => a.title === d.redo); if (a) a.undone = false; d.redo = ''; }
      else if (what === 'back') d.said = 'In the app, this counts what would change and asks you first.';
      ui.redraw(); return true;
    }
  };
})();
