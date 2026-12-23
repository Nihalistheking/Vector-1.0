'use strict';
// A made-up school day, so every screen can be seen before anything is connected.
// The interface says "Sample day" whenever this is showing. Nothing here is real.
const SAMPLE = {
  chat: [['you', 'what do i need to bring to bio tomorrow'], ['vector', 'A pencil and your lab notes. The test is at nine in room 214, and it covers units four and five.'], ['you', 'ok make me a study guide for it'], ['vector', 'On it. I’ll text you when it’s ready.'], ['vector', 'Your study guide is done. It’s in Google Drive: https://docs.google.com/document/study-guide']],
  free: [{id: 'google', name: 'Google', job: 'strong', model: 'Gemini Helium', on: true, says: '', left: null}, {id: 'groq', name: 'Groq', job: 'easy', model: 'Qwen3.8 27B', on: true, says: '', left: 87}],
  texts: {on: true, here: true, ready: true, user: true, mine: ['+15550100142'], code: '', hello: ''},
  phone: {on: true, step: 'ready', url: 'https://vector.example.ts.net/', qr: '', code: '', phones: [{name: 'iPhone', since: '2026-12-22', buzz: true}], here: 1, call: false},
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
    else if (what === 'chat') {
      const q = TALKS.find(x => x.key.test(value)), lines = q ? q.say() : ['This is only a preview, so I can act out a few questions.', 'The Vector on your Mac can answer that one.']; hear('chat', ['you', value]); hear('chat', ['state', 'thinking']);
      lines.forEach((l, i) => later(1100 + i * 700, () => hear('chat', ['piece', `${l} `]))); later(1200 + lines.length * 700, () => { hear('chat', ['done']); hear('chat', ['state', 'idle']); });
    }
    else if (what === 'call') { hear('call', value); quiet(); hear('state', value ? 'listening' : 'idle'); voice(value ? .5 : 0); }
    else if (what === 'stop') { quiet(); chime('stop'); panel(null); hear('state', 'stopped'); hear('caption', 'Stopped'); later(1500, () => hear('state', 'idle')); }
    else if (what === 'try') { if (value.say) chime('alert'); hear('alert', value); if (value.say) { later(600, () => { hear('state', 'speaking'); hear('caption', value.say); voice(.7); }); later(1500 + value.say.length * 55, () => { quiet(); hear('state', 'idle'); }); } }
  }};
}

// A made-up second brain, so you can see the map full. Every name in it is invented.
function makeMind() {
  const rand = (s => () => (s = (s * 16807) % 2147483647) / 2147483647)(20261222), one = a => a[rand() * a.length | 0], today = Math.floor(Date.now() / 864e5), some = (a, n) => [...a].sort(() => rand() - .5).slice(0, n);
  const nodes = [{id: 'You', name: 'You', kind: 'me', branch: '', day: today - 720, facts: 24}], links = [], at = {You: 0};
  const add = (name, kind, branch, up, facts = 1, day = 0) => { if (at[name] !== undefined) return at[name]; const i = at[name] = nodes.length; nodes.push({id: name, name, kind, branch, day: day || today - Math.floor(Math.pow(rand(), 1.6) * 700), facts}); if (up !== undefined) { links.push([up, i]); const first = nodes[up].day - 30; if (nodes[i].day < first) nodes[i].day = Math.floor(first + rand() * (today - first)); } return i; };
  const tree = {
    School: {Chemistry: 'Limiting reactants|Titration lab|Percent yield|Molar mass|Gas laws|Stoichiometry quiz|Chapter 9 notes|Redox|Equilibrium|Lab safety|Periodic trends|Hess’s law', 'US History': 'Causes of World War One|The New Deal|Reconstruction essay|Trench warfare|The Dust Bowl|Lusitania|Progressive Era|Great Migration|Primary sources|Essay outline', 'Algebra 2': 'Logarithms|Unit circle|Quadratics|Inverse functions|Practice test 4|Polynomials|Sequences|Conics', 'English 10': 'The Great Gatsby|Symbolism|Thesis draft|Macbeth|Vocabulary list|Rhetoric|Poem analysis', Spanish: 'Preterite|Subjunctive|Oral exam|Food words|Travel dialogue', 'SAT prep': 'Reading section|Grammar rules|Math section|Practice score 1380|Timing plan'},
    Robotics: {'Season strategy': 'Autonomous route|Scoring plan|Match schedule|Scouting sheet|Alliance picks|Penalties', 'Path following': 'Tuning notes|Odometry pods|Splines|Drift at high speed|Heading lock|Field map', 'Arm and claw': 'Gear ratio|Servo limits|Broken bracket|PID values|Limit switch|New claw idea', 'Engineering notebook': 'Week 1|Week 2|Week 3|Judging tips|Photos to add|Outreach log', 'Drive code': 'Field centric|Slow mode|Button map|Loop time|Bulk reads'},
    People: {Family: 'Mom|Dad|Grandma|Uncle Ray|Cousin Maya', Friends: 'Alex|Sam|Jordan|Priyanka|Leo|Noor|Theo', Teachers: 'Ms. Rivera|Mr. Okafor|Coach Bell|Dr. Lin|Mrs. Hart', Team: 'Ava, driver|Ben, builder|Zoe, notebook|Eli, code'},
    Internships: {'Neuroscience labs': 'Sleep and memory study|Zebrafish imaging|fMRI basics|Lab reading list|Questions to ask', 'Cold emails': 'First draft|Follow-up plan|Subject lines|Replies|Résumé points', 'Biology reading': 'Synapses|CRISPR|Protein folding|Immune memory|Cell signals|Stem cells'},
    Projects: {Vector: 'Voice|Second brain|Safety rules|Map idea|Plug-ins|Wake word', 'Weather station': 'Sensor order|Wiring|Data log|3D printed case', 'Science fair': 'Topic ideas|Method|Results table|Poster|Judge questions'},
    Ideas: {'App ideas': 'Study swap|Match predictor|Lost and found|Recipe scaler', 'Story ideas': 'The lighthouse|Two moons|A map that lies', 'Things to try': 'Learn chess openings|Bake bread|Night photography|Rock climbing'},
    'Watched and read': {'Science videos': 'How neurons fire|Why ice floats|Black holes|The double slit|Enzymes', Articles: 'Sleep and grades|Learning to learn|Robot ethics|Ocean robots', Books: 'Project Hail Mary|The Gene|Educated|Dune'},
    Plans: {'This week': 'Lab report|History quiz|Practice Thursday|Clean desk', Summer: 'Internship|Driving lessons|Trip to the coast', 'College list': 'Visits|Deadlines|Essay topics|Costs to compare'},
    Conversations: {'With Vector': 'Study plan|Gatsby themes|Fixing the drift|Why the sky is blue|Best study music|Essay feedback|What-if grades'},
  };
  for (const [branch, topics] of Object.entries(tree)) { const b = add(branch, 'branch', branch, 0, 12); for (const [topic, list] of Object.entries(topics)) { const i = add(topic, 'topic', branch, b, 6 + rand() * 9 | 0); list.split('|').forEach(n => add(n, branch === 'People' ? 'person' : 'note', branch, i, 1 + rand() * 4 | 0)); } }
  const months = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' '), extra = {Chemistry: ['Homework', 'Quiz', 'Lab', 'Warm-up'], 'US History': ['Reading', 'Quiz', 'Notes', 'Map'], 'Algebra 2': ['Problem set', 'Quiz', 'Notes'], 'English 10': ['Journal', 'Reading', 'Draft'], Spanish: ['Listening', 'Vocabulary', 'Quiz'], 'Drive code': ['Commit', 'Bug', 'Test run'], 'Path following': ['Run', 'Graph'], 'Engineering notebook': ['Page', 'Sketch'], 'With Vector': ['Talk'], 'Season strategy': ['Match', 'Scrimmage'], 'Biology reading': ['Paper', 'Figure'], 'Science videos': ['Video'], Friends: ['Plan'], 'Arm and claw': ['Test', 'Photo'], Vector: ['Note'], 'Neuroscience labs': ['Paper'], Articles: ['Saved']};
  for (const [topic, kinds] of Object.entries(extra)) { const n = 14 + rand() * 30 | 0; const from = nodes[at[topic]].day; for (let k = 0; k < n; k++) { const day = Math.floor(from + rand() * (today - from)), on = new Date(day * 864e5); add(`${one(kinds)}, ${months[on.getUTCMonth()]} ${on.getUTCDate()}`, 'note', nodes[at[topic]].branch, at[topic], 1, day); } }
  const cross = 'Ms. Rivera>Chemistry|Coach Bell>Season strategy|Eli, code>Drive code|Eli, code>Path following|Ben, builder>Arm and claw|Zoe, notebook>Engineering notebook|Alex>Chemistry|Sam>Robotics|Mr. Okafor>US History|Dr. Lin>Biology reading|Dr. Lin>Neuroscience labs|Synapses>How neurons fire|Synapses>Neuroscience labs|Lab report>Titration lab|Lab report>Chemistry|History quiz>US History|Internship>Internships|Internship>Cold emails|Essay topics>English 10|Vector>With Vector|Gatsby themes>The Great Gatsby|Fixing the drift>Drift at high speed|What-if grades>School|Practice Thursday>Robotics|Why ice floats>Chemistry|Enzymes>Biology reading|Match predictor>Season strategy|Sleep and grades>Sleep and memory study|Jordan>SAT prep|Science fair>Biology reading|Data log>Science fair|Costs to compare>Internship|Study plan>SAT prep|Résumé points>Robotics|Priyanka>Science fair|The Gene>CRISPR|Robot ethics>Robotics|Map idea>Second brain';
  cross.split('|').forEach(s => { const [a, b] = s.split('>'); if (at[a] !== undefined && at[b] !== undefined) links.push([at[a], at[b]]); });
  const free = nodes.map((n, i) => i).filter(i => nodes[i].kind === 'note'), hubs = nodes.map((n, i) => i).filter(i => nodes[i].kind === 'topic'); for (let k = 0; k < 150; k++) links.push([one(free), one(hubs)]);
  return {nodes, links};
}
