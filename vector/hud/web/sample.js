'use strict';
// A made-up school day, so every screen can be seen before anything is connected.
// The interface says "Sample day" whenever this is showing. Nothing here is real.
const SAMPLE = {
  start: (d => (d.setDate(d.getDate() - (d.getDay() + 6) % 7), d.setHours(16, 14, 0, 0), d))(new Date()),
  today: [{at: '17:00', to: '18:30', what: 'Robotics practice'}, {at: '19:30', to: '20:15', what: 'Algebra review'}, {at: '21:00', to: '21:45', what: 'Start SAT prep'}],
  school: {
    gpa: '3.50',
    classes: [
      {name: 'Chemistry', grade: 88.4, trend: [91, 90, 90.4, 88.6, 88.2, 88.4], last: 'Quiz, 17 of 20', slipping: true},
      {name: 'US History', grade: 93.1, trend: [90, 90.6, 90.4, 92, 92.4, 93.1], last: 'Essay, 47 of 50'},
      {name: 'Algebra 2', grade: 91.7, trend: [90.2, 89.6, 90.6, 90.5, 91.9, 91.7], last: 'Test, 92 of 100'},
      {name: 'English 10', grade: 86.0, trend: [89, 88.4, 87, 87.6, 86.4, 86], last: 'Draft, 40 of 50', slipping: true}],
    due: [{what: 'Chem lab report', when: 'Tomorrow', done: 70, soon: true}, {what: 'History reading quiz', when: 'Tomorrow', done: 20, soon: true}, {what: 'Algebra problem set', when: 'Thursday', done: 45}],
    week: [['Today', '5:00 Robotics practice', '7:30 Algebra review', '9:00 SAT prep'], ['Tuesday', '!Chem lab report due', '!History reading quiz'], ['Wednesday', 'Study block, algebra'], ['Thursday', '!Algebra problem set due', '5:00 Robotics practice'], ['Friday', 'Clean up Downloads']],
    noticed: [['Chemistry is slipping. Your last quiz was 85%.', 'Study guide on the way'], ['English is close behind. Your last draft was 80%.', 'Worth a rewrite'], ['US History is your safest A.', 'Keep going']],
    test: 0, tests: [{name: 'Chemistry', now: 88.4, kind: 0, kinds: [{name: '', weight: 1, got: 442, possible: 500}]},
      {name: 'US History', now: 93.1, kind: 0, kinds: [{name: 'Tests', weight: 60, got: 184, possible: 200}, {name: 'Homework', weight: 40, got: 189.5, possible: 200}]},
      {name: 'Algebra 2', now: 91.7, kind: 0, kinds: [{name: 'Tests', weight: 70, got: 181, possible: 200}, {name: 'Homework', weight: 30, got: 94.5, possible: 100}]},
      {name: 'English 10', now: 86, kind: 0, kinds: [{name: 'Essays', weight: 50, got: 84, possible: 100}, {name: 'Classwork', weight: 50, got: 88, possible: 100}]}]},
  job: {title: 'Chem study guide', brain: 'Claude Opus 5.6, high', steps: [
    {what: 'Read your class notes', did: true, took: '0:41'}, {what: 'Found 6 practice problems', did: true, took: '1:12'},
    {what: 'Writing the answers', doing: true}, {what: 'Save it to Google Docs'}, {what: 'Tell you it’s ready'}]},
  claude: {on: true, left: 62, window: 'five_hour', until: '7:30 PM'},
  messages: [{who: 'Mom', text: 'Dinner at 7?', at: '4:02'}, {who: 'Alex', text: 'did you finish the lab', at: '3:48'}, {who: 'Ms. Rivera', text: 'Lab makeup time', at: '2:40'}],
  mac: {memory: 84, cpu: 23, gpu: 61, battery: 82},
  music: {title: 'Focus playlist', by: 'Playing in Spotify', done: 38},
  plugins: {list: [{name: 'roll dice', about: 'Rolls dice and adds them up', asks: false}], problems: []},
  routines: [{id: 'a', what: 'Give me my daily briefing', at: '07:00', days: [1, 2, 3, 4, 5]}, {id: 'b', what: 'Clean up my Downloads', at: '16:00', days: [5]}],
  talks: [{you: 'What’s the capital of Peru?', say: 'Lima.', at: '3:50 PM', brain: 'Qwen4 35B, on this Mac'}, {you: 'Set a timer for ten minutes', say: '10 minute timer, starting now.', at: '3:51 PM', brain: 'Vector itself, on this Mac'}, {you: 'What do I need on my chem test to get an A?', say: 'You need a ninety-eight. To keep your B, a thirty-eight is enough.', at: '4:02 PM', brain: 'Claude Opus 5.6, high'}],
  did: [{at: '3:49 PM', what: 'open_app', how: 'done', with: {name: 'Spotify'}}, {at: '3:55 PM', what: 'press', how: 'refused', with: {number: 'Submit, in Schoology'}}, {at: '3:58 PM', what: 'move_file', how: 'done', with: {path: 'Lab notes.pdf', to: 'Chemistry'}}],
  memory: ['Plays trumpet in the school band', 'Prefers short answers', 'Robotics is on Mondays and Thursdays'],
  people: {family: ['Mom', 'Dad'], friends: ['Alex'], teachers: ['Ms. Rivera']},
};

// Stands in for the Mac app when this page is opened in a browser: it acts out a few questions.
function Pretend(hear, choices, panel) {
  let timers = [], pulse = 0, turn = 0, sound;
  const name = () => choices().use_name && choices().name ? `, ${choices().name}` : '';
  const TALKS = [
    {key: /left|today|due|schedule|next/i, ask: 'What do I have left today?', panel: 'today', say: () => [`Robotics practice in about three quarters of an hour${name()}.`, 'Then algebra review at seven thirty, and SAT prep at nine.']},
    {key: /chem|grade|test|\bA\b/, ask: 'What do I need on my chem test to get an A?', panel: 'school', work: true, say: () => [`You need a ninety-eight${name()}.`, 'To keep your B, a thirty-eight is enough, though I would aim a little higher.']},
    {key: /study|guide|doing|how.*going/i, ask: 'How’s the study guide going?', panel: 'job', say: () => ['The practice problems are done, and Claude is writing the answers.', 'I’ll save it to your Google Docs and tell you when it’s ready.']}];
  const later = (ms, f) => timers.push(setTimeout(f, ms));
  function quiet() { timers.forEach(clearTimeout); timers = []; clearInterval(pulse); hear('level', 0); }
  function voice(strength) { clearInterval(pulse); const t0 = performance.now(); pulse = setInterval(() => { const t = (performance.now() - t0) / 1000; hear('level', strength * Math.max(0, Math.abs(Math.sin(t * 7.1) * Math.sin(t * 2.3 + .6)) * .8 + .25 * Math.sin(t * 19))); }, 40); }
  function chime(kind) {
    if (!choices().sounds) return;
    try {
      sound ||= new (window.AudioContext || window.webkitAudioContext)(); const t0 = sound.currentTime;
      const notes = {listen: [[880, 0], [1318, .06]], heard: [[1175, 0]], stop: [[330, 0], [220, .07]], alert: [[988, 0], [1318, .1], [1568, .2]], open: [[392, 0], [587, .06], [880, .12], [1175, .18]]}[kind];
      for (const [f, at] of notes) for (const [m, g] of [[1, .05], [2.01, .012]]) { const o = sound.createOscillator(), v = sound.createGain(); o.frequency.value = f * m; v.gain.setValueAtTime(0, t0 + at); v.gain.linearRampToValueAtTime(g, t0 + at + .012); v.gain.exponentialRampToValueAtTime(.0001, t0 + at + .42); o.connect(v).connect(sound.destination); o.start(t0 + at); o.stop(t0 + at + .45); }
    } catch { /* no sound here, and that's fine */ }
  }
  function answer(ask, lines, show, work) {
    quiet(); hear('state', 'thinking'); hear('heard', ask); panel(show); let t = 900;
    if (work) { later(500, () => hear('caption', 'Working it out')); t = 1700; }
    lines.forEach((line, i) => { const secs = .4 + line.length * .058; later(t, () => { hear('state', 'speaking'); hear('voice', secs); hear('caption', line); voice(.8); }); t += secs * 1000 + 350; });
    later(t, () => { quiet(); hear('state', 'idle'); panel(null); });
  }
  return {chime, asks: TALKS.map(q => q.ask), tell(what, value) {
    if (what === 'talk' && value) { quiet(); chime('listen'); hear('state', 'listening'); hear('caption', ''); voice(.75); }
    else if (what === 'talk') { const q = TALKS[turn++ % TALKS.length]; chime('heard'); answer(q.ask, q.say(), q.panel, q.work); }
    else if (what === 'ask') { const q = TALKS.find(x => x.key.test(value)); q ? answer(value, q.say(), q.panel, q.work) : answer(value, ['This is only a preview, so I can act out a few questions.', 'The Vector on your Mac can answer that one.'], null); }
    else if (what === 'stop') { quiet(); chime('stop'); panel(null); hear('state', 'stopped'); hear('caption', 'Stopped'); later(1500, () => hear('state', 'idle')); }
    else if (what === 'try') { if (value.say) chime('alert'); hear('alert', value); if (value.say) { later(600, () => { hear('state', 'speaking'); hear('caption', value.say); voice(.7); }); later(1500 + value.say.length * 55, () => { quiet(); hear('state', 'idle'); }); } }
  }};
}
