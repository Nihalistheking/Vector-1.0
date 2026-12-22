'use strict';
// People: who's waiting with three replies ready to edit, promises both ways, everyone at a glance, the professor list, and how you write.
// Sending is never done here. "Send" tells the app, and the app asks you before anything leaves.
(() => {
  const mine = {open: '', person: '', prof: '', kind: '', said: ''}, typed = {}, chosen = {};  // what only the page knows, kept across redraws
  const STAGES = [['found', 'Found'], ['drafted', 'In your drafts'], ['sent', 'Sent by you'], ['followed', 'Followed up'], ['replied', 'Replied']];

  const sample = {
    near: 'Austin, Texas', skip: [], about_me: ['I’m a junior and I took AP Biology last year.', 'I run the science club at my school.'],
    waiting: [
      {id: 'a', who: 'Maya Torres', about: 'your lab partner in chemistry', sure: true, app: 'Messages', group: '', when: '3:12 PM', formal: false, due: 'tomorrow', old: false, text: 'hey did you finish the graph for the lab? its due tomorrow and i still need to write the conclusion', wants: 'She wants the graph so she can write the conclusion.',
        replies: ['yeah almost done, ill send it by 6', 'not yet sorry, can you start the conclusion and ill add it tonight', 'wanna just call and finish it together']},
      {id: 'b', who: 'Mr. Whitlock', about: 'your history teacher', sure: true, app: 'Gmail', group: '', when: '1:40 PM', formal: true, due: '', old: false, text: 'Would you be able to present on Thursday instead of Friday? Two groups had a conflict.', wants: 'He wants to move your presentation to Thursday.',
        replies: ['Hi Mr. Whitlock,\n\nThursday works for me. I’ll have my slides ready.\n\nThank you,\nSam', 'Hi Mr. Whitlock,\n\nI’m sorry, but I still need until Friday to finish. Is there any way I could keep my spot?\n\nThank you,\nSam', 'Hi Mr. Whitlock,\n\nCould you tell me what time on Thursday? I want to check it with my partner first.\n\nThank you,\nSam']},
      {id: 'c', who: 'Leo Park', about: '', app: 'WhatsApp', group: 'Robotics', when: 'Sunday', formal: false, due: '', old: true, text: '@Sam can you bring the drill on saturday', wants: 'He wants you to bring the drill on Saturday.', replies: ['yep got it', 'i cant saturday, can someone else grab it', 'which one, the big one?']}],
    promises: [{id: '1', by: 'me', who: 'Maya Torres', what: 'Send the lab graph', when: 'Tomorrow', late: false}, {id: '2', by: 'me', who: 'Leo Park', what: 'Share the parts list', when: 'Yesterday', late: true}, {id: '3', by: 'them', who: 'Ava Chen', what: 'Lend you her calculus notes', when: 'Friday', late: false}],
    people: [{name: 'Maya Torres', about: 'your lab partner in chemistry', relation: 'classmate', sure: true, topic: 'the lab graph', when: '3:12 PM', from: 'Messages', owe: 1, owed: 0, birthday: 'March 4', skip: false}, {name: 'Mr. Whitlock', about: 'your history teacher', relation: 'teacher', sure: true, topic: 'moving your presentation', when: '1:40 PM', from: 'Gmail', owe: 0, owed: 0, birthday: '', skip: false},
      {name: 'Leo Park', about: 'a friend from robotics', relation: 'friend', sure: false, topic: 'the drill for Saturday', when: 'Sunday', from: 'WhatsApp', owe: 1, owed: 0, birthday: '', skip: false}, {name: 'Ava Chen', about: 'your friend from calculus', relation: 'friend', sure: true, topic: 'her calculus notes', when: 'December 18', from: 'Messages', owe: 0, owed: 1, birthday: 'December 29', skip: false}],
    professors: [
      {id: 'p1', name: 'Dana Lin', title: 'Associate Professor of Neuroscience', school: 'Example University', place: 'Austin, Texas', near: true, lab: 'Lin Lab', field: 'how sleep turns the day into memories', email: 'dana.lin@example.edu', page: 'https://bio.example.edu/lin', facts: [{text: 'Studies how the hippocampus stores new memories during sleep.', url: 'https://bio.example.edu/lin', quote: ''}, {text: 'Takes two high school students each summer.', url: 'https://bio.example.edu/lin/join', quote: ''}], paper: {title: 'Sleep Spindles Shape Early Memory in Mice', url: 'https://bio.example.edu/lin'}, doubts: [], state: 'drafted', to_send: true, next: '', can_write: true,
        draft: {subject: 'Question about your sleep and memory research', body: 'Dear Professor Lin,\n\nMy name is Sam, and I’m a junior in Austin. I read about how your lab studies the way sleep stores new memories, and I kept thinking about it during finals week.\n\nIs there any chance I could help in your lab this summer? I’d be happy to start with small things.\n\nI’ve attached my resume. Thank you for reading this.\n\nSam', again: 0, in_gmail: true, changed: false}},
      {id: 'p2', name: 'Femi Okoro', title: 'Professor of Biology', school: 'Example State', place: 'San Marcos, Texas', near: true, lab: '', field: 'how heart cells repair themselves', email: '', page: 'https://bio.example.edu/okoro', facts: [{text: 'Studies how zebrafish heart cells heal after an injury.', url: 'https://bio.example.edu/okoro', quote: ''}], paper: null, doubts: ['I couldn’t find an email address on their page.'], state: 'found', to_send: false, next: '', can_write: true, draft: null},
      {id: 'p3', name: 'Ruth Adeyemi', title: 'Assistant Professor', school: 'Example Medical School', place: 'Houston, Texas', near: false, lab: 'Adeyemi Lab', field: 'how gut bacteria talk to the brain', email: 'r.adeyemi@example.edu', page: 'https://med.example.edu/adeyemi', facts: [], paper: null, doubts: [], state: 'sent', to_send: false, next: 'Tuesday', can_write: true, draft: null},
      {id: 'p4', name: 'Tom Varga', title: 'Lab Director', school: 'Example Institute', place: 'Austin, Texas', near: true, lab: '', field: 'how vaccines train the immune system', email: 't.varga@example.edu', page: 'https://ex.example.edu/varga', facts: [], paper: null, doubts: [], state: 'replied', to_send: false, next: '', can_write: true, draft: null}],
    style: [{kind: 'school', name: 'School', samples: 23, fixes: ['I don’t use “thus”'], lines: ['You write sentences of about 14 words, and mix short and long ones a lot.', 'You often start a sentence with “This”, “The” and “But”.', 'You join ideas with “because”, “so” and “even though”.', 'You never use “moreover” or “utilize”.', 'You shorten words like “don’t” some of the time.'], examples: [{id: 'x1', when: '2026-11-09', title: 'Essay on The Great Gatsby', text: 'Gatsby doesn’t want Daisy. He wants the five years back. This is why nothing she says is ever enough for him, even though she says almost everything he asked for.'}]},
      {kind: 'email', name: 'Email', samples: 41, fixes: [], lines: ['You write sentences of about 11 words, with some variety.', 'You open with “Hi [name],”.', 'You sign off with “Thank you,”, then “Sam”.'], examples: [{id: 'x2', when: '2026-10-02', title: '', text: 'Hi Ms. Ortiz,\n\nI was out on Tuesday. Could I make up the quiz during lunch tomorrow?\n\nThank you,\nSam'}]},
      {kind: 'texts', name: 'Texts', samples: 600, fixes: [], lines: ['You keep texts to about 7 words.', 'You start texts in lowercase.', 'You leave off the period at the end.'], examples: [{id: 'x3', when: '2026-12-10', title: '', text: 'wait im almost there gimme 5'}]}],
  };

  const button = (what, words, value = '', cls = '', more = '') => `<button type="button" data-do="${what}" data-value="${value}"${cls ? ` class="${cls}"` : ''} ${more}>${words}</button>`;
  const many = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
  const site = url => String(url).replace(/^https:\/\/(?:www\.)?/, '').split('/')[0];

  function reply(x, d, ui) {
    const {esc} = ui, at = chosen[x.id] ?? 0, words = typed[x.id] ?? x.replies[at] ?? '', person = d.people.find(p => p.name === x.who), guess = person && !person.sure && person.about;
    return `<div class="people-open">
      <blockquote class="people-quote">${esc(x.text)}</blockquote>
      ${x.wants ? `<p class="soft">${esc(x.wants)}</p>` : ''}
      ${guess ? `<div class="people-ask"><span>Is this ${esc(person.about)}?</span>${button('who_yes', 'Yes', esc(x.who))}${button('who_no', 'No', esc(x.who))}</div>` : ''}
      ${mine.said === x.who || (person && !person.about) ? `<form data-do="who" class="people-line"><input type="hidden" name="name" value="${esc(x.who)}"><label class="hush" for="people-who">Who is this?</label><input id="people-who" type="text" name="about" maxlength="80" placeholder="Who is this? Like: my cousin" data-in="who" value="${esc(typed.who || '')}"><button>Save</button></form>` : ''}
      ${x.replies.length ? `<div class="people-replies" role="group" aria-label="Suggested replies">${x.replies.map((r, i) => button('choose', `<b>${i + 1}</b><span>${esc(r)}</span>`, i, '', `aria-pressed="${typed[x.id] == null && i === at}" data-id="${esc(x.id)}"`)).join('')}</div>` : '<p class="soft">No suggestions yet. Press “Suggest three” or write your own.</p>'}
      <form data-do="reply"><input type="hidden" name="to" value="${esc(x.id)}"><label for="people-say-${esc(x.id)}">Change it if you like</label>
        <textarea id="people-say-${esc(x.id)}" name="text" data-in="say" data-id="${esc(x.id)}" rows="${Math.min(8, Math.max(2, words.split('\n').length + Math.floor(words.length / 90)))}" maxlength="3000">${esc(words)}</textarea>
        <div class="people-acts"><button class="people-main">Send</button>${button('more', x.replies.length ? 'Three others' : 'Suggest three', esc(x.id))}${x.due ? button('remind', `Remind me ${esc(x.due)}`, esc(x.id)) : ''}${button('done_with', 'No reply needed', esc(x.id), 'people-quiet')}</div>
        <p class="soft">Vector asks you before it sends anything.</p></form></div>`;
  }

  function waiting(d, ui) {
    const {esc} = ui, open = d.waiting.find(x => x.id === mine.open) ?? (mine.open === 'none' ? null : d.waiting[0]);
    if (!d.waiting.length) return ui.plain('Waiting for you', '<p>Nobody’s waiting for a reply.</p><p class="soft">When someone writes and needs an answer, they show up here with three things you could say.</p>', 'c7');
    return ui.plain('Waiting for you', d.waiting.map(x => `<article class="people-wait${x === open ? ' on' : ''}"><button type="button" class="people-head" data-do="open" data-value="${esc(x.id)}" aria-expanded="${x === open}">
        <span><strong>${esc(x.who)}</strong>${x.about ? `<span class="soft">${esc(x.about)}</span>` : ''}${x === open ? '' : `<span class="people-cut">${esc(x.text)}</span>`}</span>
        <span class="people-side"><span class="${x.old ? 'warn' : 'soft'}">${esc(x.when)}</span><span class="soft">${esc(x.group || x.app)}</span>${x.due ? `<span class="warn">Due ${esc(x.due)}</span>` : ''}</span></button>${x === open ? reply(x, d, ui) : ''}</article>`).join(''), 'c7', many(d.waiting.length, 'person').replace('persons', 'people'));
  }

  function promises(d, ui) {
    const {esc} = ui, list = (by, title, none) => { const l = d.promises.filter(p => p.by === by); return `<h3>${title}</h3>${l.length ? l.map(p => `<div class="people-promise"><button type="button" class="people-tick" data-do="kept" data-value="${esc(p.id)}" aria-label="Done: ${esc(p.what)}"></button><span>${esc(p.what)}<span class="soft">${by === 'me' ? 'For' : 'From'} ${esc(p.who)}</span></span><span class="${p.late ? 'warn' : 'soft'}">${esc(p.when)}</span></div>`).join('') : `<p class="soft">${none}</p>`}`; };
    return ui.plain('Promises', `<div class="people-two">${list('me', 'You said you would', 'Nothing right now.')}</div><div class="people-two">${list('them', 'They said they would', 'Nothing right now.')}</div>`, 'c5');
  }

  function everyone(d, ui) {
    const {esc} = ui;
    if (!d.people.length) return ui.plain('Everyone', '<p class="soft">People show up here after they write to you.</p>', 'c5');
    return ui.plain('Everyone', `<div class="people-list">${d.people.map(p => { const on = mine.person === p.name; return `<div class="people-one${on ? ' on' : ''}"><button type="button" class="people-head" data-do="person" data-value="${esc(p.name)}" aria-expanded="${on}"><span><strong>${esc(p.name)}</strong><span class="soft">${esc(p.about || 'You haven’t said who this is')}</span></span><span class="people-side soft">${esc(p.when)}</span></button>
        ${on ? `<dl>${[['Last talked about', p.topic], ['You owe', p.owe ? many(p.owe, 'thing') : ''], ['They owe you', p.owed ? many(p.owed, 'thing') : ''], ['Birthday', p.birthday]].filter(x => x[1]).map(([a, b]) => `<dt>${a}</dt><dd>${esc(b)}</dd>`).join('')}</dl>
        <form data-do="who" class="people-line"><input type="hidden" name="name" value="${esc(p.name)}"><label class="hush" for="people-about">Who are they?</label><input id="people-about" type="text" name="about" maxlength="80" data-in="who" value="${esc(typed.who || p.about)}" placeholder="Like: my cousin"><button>Save</button></form>${button(p.skip ? 'unskip' : 'skip', p.skip ? 'Suggest replies again' : 'Stop suggesting replies', esc(p.name), 'people-quiet')}` : ''}</div>`; }).join('')}</div>`, 'c5');
  }

  function howYouWrite(d, ui) {
    const {esc} = ui, s = d.style.find(x => x.kind === mine.kind) ?? d.style.find(x => x.lines.length) ?? d.style[0], tabs = `<div class="chips" role="group" aria-label="Kind of writing">${d.style.map(x => button('kind', x.name, x.kind, '', `aria-pressed="${x === s}"`)).join('')}</div>`;
    const about = s.lines.length ? `<ul class="people-lines">${s.lines.map(l => `<li>${esc(l)}</li>`).join('')}</ul>` : `<p class="soft">I haven’t read enough of your ${s.kind === 'texts' ? 'texts' : s.kind === 'email' ? 'emails' : 'school writing'} yet.</p>`;
    const fixes = s.fixes.length ? `<h3>You told me</h3>${s.fixes.map(f => `<div class="row"><span>${esc(f)}</span>${button('style_undo', 'Undo', esc(f), 'slight', `data-kind="${s.kind}" aria-label="Undo: ${esc(f)}"`)}</div>`).join('')}` : '';
    const pieces = s.examples.length ? `<h3>Pieces I learn from</h3><div class="people-pieces">${s.examples.map(x => `<figure><blockquote>${esc(x.text)}</blockquote><figcaption class="soft"><span>${esc(x.title || ui.day?.(x.when) || new Date(`${x.when}T12:00`).toLocaleDateString('en-US', {month: 'long', day: 'numeric', year: 'numeric'}))}</span>${button('style_drop', 'Doesn’t sound like me', esc(x.id), 'slight', `data-kind="${s.kind}"`)}</figcaption></figure>`).join('')}</div>` : '';
    return ui.plain('How you write', `${tabs}<div class="people-style"><div>${about}${fixes}<form data-do="style_fix" class="people-line"><input type="hidden" name="kind" value="${s.kind}"><label class="hush" for="people-fix">What did I get wrong?</label><input id="people-fix" type="text" name="line" maxlength="200" data-in="fix" value="${esc(typed.fix || '')}" placeholder="Got something wrong? Tell me here"><button>Fix it</button></form></div>${pieces ? `<div>${pieces}</div>` : ''}</div>`, 'c12', s.samples ? `From ${many(s.samples, 'piece')}` : '');
  }

  function details(p, ui) {
    const {esc} = ui, go = p.state === 'found' ? (p.can_write ? button('write', 'Write the email', esc(p.id), 'people-main') : '') : p.to_send ? button('prof_sent', p.draft?.again ? 'I sent the follow-up' : 'I sent it', esc(p.id), 'people-main') : '';
    const source = url => `<button type="button" class="slight people-link" data-do="open_page" data-value="${esc(url)}">${esc(site(url))}</button>`;
    return `<div class="people-prof" id="people-prof"><div><h3>${esc(p.name)}</h3><p>${esc([p.title, p.school, p.place].filter(Boolean).join(', '))}</p><p class="soft">Studies ${esc(p.field)}</p>
        ${p.facts.map(f => `<div class="people-fact"><span>${esc(f.text)}</span>${source(f.url)}</div>`).join('')}${p.paper ? `<div class="people-fact"><span>Wrote “${esc(p.paper.title)}”</span>${source(p.paper.url)}</div>` : ''}
        ${p.doubts.map(x => `<p class="warn">${esc(x)}</p>`).join('')}${p.next ? `<p>If they don’t answer, a follow-up goes in your drafts ${/^(?:today|tomorrow|yesterday)$/.test(p.next) ? '' : 'on '}${esc(p.next)}.</p>` : ''}
        <div class="people-acts">${go}${['drafted', 'sent', 'followed'].includes(p.state) ? button('prof_replied', 'They replied', esc(p.id)) : ''}${button('prof_drop', 'Take off the list', esc(p.id), 'people-quiet')}</div></div>
      ${p.draft ? `<div><h3>${p.draft.again ? `Follow-up ${p.draft.again}` : 'The email'}</h3><p>${esc(p.email || 'No address yet')}</p><p><b>${esc(p.draft.subject)}</b></p><blockquote class="people-mail">${esc(p.draft.body)}</blockquote><p class="${p.draft.in_gmail && !p.draft.changed ? 'soft' : 'warn'}">${!p.draft.in_gmail ? 'This isn’t in Gmail yet. Copy it from here.' : p.draft.changed ? 'The draft in Gmail came out a little different. Read it before you send it.' : 'It’s in your Gmail drafts. Add your resume, then send it yourself.'}</p></div>` : ''}</div>`;
  }

  function professors(d, ui) {
    const {esc} = ui, open = d.professors.find(p => p.id === mine.prof), ready = d.professors.filter(p => p.state === 'found' && p.can_write).length;
    const find = `<form data-do="find" class="people-find"><label>How many<input type="text" inputmode="numeric" name="count" id="people-count" data-in="count" value="${esc(typed.count ?? '5')}" maxlength="2"></label><label>Who study<input type="text" name="topic" id="people-topic" data-in="topic" value="${esc(typed.topic || '')}" placeholder="Anything in biology or medicine" maxlength="90"></label><button>Find them</button>${ready ? button('write', `Write to ${ready === 1 ? 'the one' : `all ${ready}`} found`, 'all') : ''}</form>`;
    const track = `<div class="people-track">${STAGES.map(([id, name]) => { const l = d.professors.filter(p => p.state === id); return `<section class="${l.length ? 'has' : ''}"><h3><i></i>${name}<span>${l.length}</span></h3>${l.map(p => button('prof', `<strong>${esc(p.name)}</strong><span class="soft">${esc(p.school)}</span>${p.near ? '<span class="people-near">Near you</span>' : ''}`, esc(p.id), 'people-chip', `aria-pressed="${p === open}"`)).join('')}</section>`; }).join('')}</div>`;
    const setup = `<details class="people-setup"${mine.setup ?? !d.near ? ' open' : ''}><summary>What the emails can say about you</summary><form data-do="settings"><label>Your city<input type="text" id="people-near" name="near" data-in="near" value="${esc(typed.near ?? d.near)}" placeholder="Like: Austin, Texas" maxlength="80"></label><label>True things about you, one on each line<textarea id="people-me" name="about_me" data-in="me" rows="4" placeholder="Your grade, classes, clubs and projects">${esc(typed.me ?? d.about_me.join('\n'))}</textarea></label><button>Save</button></form></details>`;
    return ui.plain('Professors', `${find}${d.professors.length ? track : '<p class="soft">Nobody yet. Vector looks for real people, checks each one’s page, and writes drafts for you to send.</p>'}${open ? details(open, ui) : ''}${setup}`, 'c12', d.near ? `Near ${esc(d.near)} first` : '');
  }

  PARTS.people = {
    title: 'People', place: 'people', sample,
    empty: ui => ui.plain('People', '<div class="none"><p>Nobody’s here yet. People show up as they write to you.</p></div>'),
    draw(d, ui) { return waiting(d, ui) + promises(d, ui) + everyone(d, ui) + howYouWrite(d, ui) + professors(d, ui); },
    after(box) { box.querySelector('.people-setup')?.addEventListener('toggle', e => { mine.setup = e.target.open; }); },
    input(field) { const what = field.dataset.in; typed[what === 'say' ? field.dataset.id : what] = field.value; if (what === 'say') field.closest('.people-open').querySelectorAll('.people-replies button').forEach(b => b.setAttribute('aria-pressed', 'false')); },
    press(what, value, d, ui, b) {
      const here = {open: () => { const now = mine.open || d.waiting[0]?.id; mine.open = now === value ? 'none' : value; }, choose: () => { chosen[b.dataset.id] = +value; delete typed[b.dataset.id]; }, person: () => { mine.person = mine.person === value ? '' : value; delete typed.who; }, prof: () => { mine.prof = mine.prof === value ? '' : value; }, kind: () => { mine.kind = value; }, who_no: () => { mine.said = value; }}[what];
      if (here) { here(); ui.redraw(); return true; }
      if (what === 'who_yes') { ui.tell('who', {name: value, about: d.people.find(p => p.name === value).about}); return true; }
      if (what === 'style_drop' || what === 'style_undo') { ui.tell(what, {kind: b.dataset.kind, [what === 'style_drop' ? 'id' : 'line']: value}); return true; }
      if (what === 'more' ) { delete typed[value]; delete chosen[value]; ui.tell('more', {to: value}); return true; }
      if (what === 'reply' && !String(value.text).trim()) return true;
      if (what === 'who') { delete typed.who; mine.said = ''; }
      if (what === 'style_fix') { if (!value.line.trim()) return true; delete typed.fix; const f = document.getElementById('people-fix'); if (f) { f.value = ''; f.blur(); } }
      if (what === 'settings') { delete typed.near; delete typed.me; }
      return false;
    },
  };
})();
