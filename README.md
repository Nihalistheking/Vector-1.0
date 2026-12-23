# Vector 2.0

A voice assistant that lives on this Mac, with a holographic screen. Hold a key, talk, and it answers out loud, or does it.

## Use it

1. Open **Vector** from the Applications folder in your home folder, or with Spotlight. It's ready in about four seconds.
2. Hold **Right Option** in any app, talk, then let go. In Vector's own window you can also hold the sphere or the space bar, or type.
3. Hold it again while Vector is speaking to interrupt. If it asked you a yes-or-no question, that answers it instead.
4. **Control Escape** stops everything.

For hands-free, turn on **Hey Vector** under Controls. It keeps the microphone on, so macOS shows its orange dot.

### Things to say

| | |
| --- | --- |
| Ask anything | "Why does ice float?" "What's in the news about robotics?" |
| Your day | "What's next?" "Remind me to start SAT prep at nine" "Set a timer for ten minutes" "Brief me" |
| Your Mac | "Open Spotify" "Turn it up" "Dark mode" "Tidy my Downloads folder" "What's on my screen?" |
| Anything on your Mac | "Export this as a PDF" "Put Chrome on the left half" "Which tabs do I have open?" "Turn Wi-Fi off" "Find my note about the lab" "Run my homework shortcut" |
| A call | "Let's talk" starts a hands-free call on your Mac, and "goodbye" ends it. You talk back and forth without its name |
| Files | "Find my essay on Rome" "Make a study guide from my chapter 9 notes" "Undo that". You can also drop a file on the window |
| Google | "Any new emails?" "Save that as a Google Doc" |
| Texts | "Any new texts?" "Text Mom I'm on my way" (it always asks before sending) |
| School | "What do I need on my chem test to get an A?" "What if I get 45 out of 50 on my essay?" |
| Music | "Play Clair de Lune" "Put on something for studying" "Next song" "What's playing?" |
| Code | "Fix the bug in my robot project" |
| The web | "Open Gmail in my school account" picks one of your Chrome accounts. "In your own browser, look up…" uses Vector's |
| Your second brain | "What do I owe people right now?" "What do you know about Priya?" "Open my second brain" "Prune my old lab notes" "Bring back lab notes" |
| Studying | "Quiz me on chapter 9" "Give me a practice test on limiting reactants" "Take notes on this video" |
| Assignments | "Start my history assignment" "How's my essay coming?" |
| People | "Who do I need to reply to?" "What do I owe Alex?" "Find me five professors who study memory" |
| Long jobs | "Research summer programs in the background" "Stop the research" |
| Taking it back | "Undo the essay edit" "Put it all back to how it was this morning" |
| Bedtime | "I'm going to sleep" keeps it quiet until morning, except for timers and reminders you set |
| Cutting in | Say "Vector, stop" or just its name while it's talking. This needs Hey Vector switched on |
| Itself | "What can you do?" "Clear the screen" "Keep that up" "Pop-ups off" "Open my alerts" "Remember that I play trumpet" "Every weekday at 7, brief me" |

## Pop-ups

When you're in another app, what Vector has to show draws itself onto your screen from the orb: your next event, a timer, a text with three
replies, steps for a problem. Your screen stays bright and usable. Drag one to move it, flick it to throw it away, press Keep to pin it, or
say "clear the screen".

## School, People and Care

- **Grades:** every score, what-if changes you can stack, what you need for a goal, and your weighted GPA. It tells you about each new score.
- **Assignments:** from the instructions to a checked document. It always works to a rubric, reads every source it quotes, leaves a marked gap when
  only you know something, and never turns anything in.
- **Study:** flashcards, spoken quizzes and practice tests. What you miss comes back over the next few days.
- **People:** three replies in the way you write, promises both ways, and drafts to professors that you send yourself. Nothing is sent without your
  yes to those exact words.
- **Care:** everything Vector changed, with an undo for each, and how well it thinks it's doing. It can learn from its own mistakes, but nothing
  it learns can change the safety rules.

Each of these is a folder in `vector/parts`. `vector/parts/README.md` says how they plug in.

## Texting and calling, from your Mac or your phone

- **Texting it like anyone else:** Vector can have its own contact in Messages. It answers questions, takes photos and documents, and asks before sending
  or deleting ("Reply yes or no"). Messages allows one account for each Mac user, so Vector gets a Mac user and an Apple account of its own. Controls,
  Texting, walks you through it. Two steps need the password of whoever set up this Mac. After each restart, switch to the Vector user once, then back.
  Only your number counts, which you prove by texting it a code. The helper there is `launcher/texts`, and it only talks to Vector on this Mac.
- **On your Mac:** the Chat page answers in writing, without a sound. Call, on the Home or Chat page or in the menu bar, starts a hands-free call.
- **Calling it, and a chat with cards:** a page of Vector's own that you add to your home screen, with the same chat, the same cards and a Call button. Your Mac has to be
  on, awake and running Vector. It stays awake by itself while it's plugged in, unless you turn that off, and closing the lid still puts it to sleep.
- **Setting it up, once:** Controls, Your phone, Set it up. Get Tailscale (free) on the Mac and the phone, sign in to both with the same account, press
  Connect, then point the phone's camera at the code.
- **Who can reach it:** only devices in your own Tailscale account, encrypted all the way, and only after typing the six-number code. It's never on the
  open internet. The Mac is renamed "vector" in Tailscale first, because names with a web address go on a public list. Remove all phones in Controls
  if you ever lose one.
- **Questions follow you.** If you last spoke to Vector from your phone, that's where it asks before sending or deleting. No answer means no.
- **On a call,** only "stop" or its name cuts it off, and it hangs up after two silent minutes.
- **Notifications.** Tap Turn on when the page offers, or text it "notifications on" or "notifications off". Your phone buzzes for finished answers,
  timers and jobs, and when Vector needs a yes, but only if the page isn't already showing it. iPhones allow this once Vector is on your home screen.
  Apple passes them on without being able to read them, and answers about your texts just say one is ready. After "good night" only timers buzz.

## Other Google accounts

Claude's own Google connection reaches one account. For the rest, press **Add an account** under Controls, sign in yourself in Vector's own Chrome
window, and close it. Vector can then search Drive in every account and read any Doc, Slides, Sheet or file they can open, plus pages such as
Classroom. It only reads.

## Your second brain

Everything Vector knows about you, as notes that link to each other. **Brain** in the app shows them as a map, or as timelines with a
branch for each part of your life.

- **It fills itself.** Files, people and calendar show up by name within a minute. Then Qwen4 reads what they say, on this Mac, whenever you've
  left it alone for five minutes and it's plugged in. It stops the moment you touch the Mac. Turn it off under Controls.
- **What you say counts too.** Tell it something lasting and it's saved. Each question brings along the few notes it needs.
- **Pruning.** Click a note, or drag across a branch in Timelines. Pruned notes wait 30 days, then go to your Trash. Reading a file again never
  brings them back, but you can. Every Sunday evening it says if there's something worth pruning.
- **Never saved:** health, money, passwords. Drama is saved, but stays out of emails to professors and writing samples. That check is code, in `vector/mind/taste.py`. Files and events that are clearly about
  health or money aren't even opened.
- **Google accounts.** Export one at takeout.google.com (Drive, Mail and Calendar) and drop the download on the window. Only mail you sent is kept.
- **They're plain files.** One Markdown note each in `data/brain`, so Obsidian can open the folder. Change one by hand and Vector picks it up.

## Which brain answers

- Sums, times, conversions and everyday commands need no AI at all.
- **Free models online**, with your own free keys, added under Controls. Groq takes the really easy questions, and Google's Gemini stands in when Claude
  has under 10% left. Each backs up the other. The lists are in `settings.toml`, best first, and when a model is used up for the day or stops being
  offered, the next takes over. Google may keep what it's asked, and people there may read it. So both only get your question and the last few things
  said. Never your name, notes, calendar, grades, messages, or any answer that used them.
- **Claude**, signed in with your plan, takes everything else, always one step above what the job needs.
- **Qwen4**, on this Mac, works in the empty space: when you've been away for five minutes, the Mac is plugged in and there's memory to spare. It reads
  what's new for your second brain, marks the day's answers, turns repeated weak spots into lessons, and suggests ideas on the Care page. An idea does
  nothing until you press its button. Then it goes back to sleep. If nobody else can answer, such as with no internet, it wakes up for you.

## The rules it can't break

They're code in `vector/hands/safety.py`, not instructions to an AI.

- **Never:** passwords, card details and banking pages, deleting anything for good, handing in schoolwork, system files.
- **Asks first:** sending, sharing, buying, changing or trashing something you have, and commands while coding.
- **Private:** your texts are read on this Mac, and Claude never sees them. It can use notes your second brain made from them, unless you turn that off under Controls. Apps under "Hidden from Claude" in Controls are kept from it, and you can add your own.
- **Stop** ends everything, including anything already on its way.

## Permissions

macOS asks for these in Vector's name. Controls shows which are on.

| Permission | What for |
| --- | --- |
| Documents folder | Vector's own files are in there, so it can't start without this |
| Microphone | Hearing you while you hold to talk |
| Accessibility | The talk key, and reading and using the window in front |
| Screen Recording | Seeing your screen when you ask |
| Calendar, Reminders, Contacts | Your day, and matching a number to a name |
| Full Disk Access | Reading texts from Messages and WhatsApp |
| Automation | Working in Spotify, Finder, Chrome and Messages |

## Where things are kept

`data/` holds what you choose and what Vector remembers: `choices.json`, `alerts.json`, `memory.md`, `routines.json`,
`brain/`, and `browser/`, the profile of Vector's own Chrome. Only your
account can read them and git ignores them. Logins are in your Mac's Keychain. `settings.toml` has the rest, such as the voice and
the keys. Restart Vector after changing it.

## Swap a part

| Part | Folder | What it does now |
| --- | --- | --- |
| Ears | `vector/ears` | Parakeet turns speech into text, and `wake.py` listens for the name |
| Voice | `vector/voice` | Kokoro speaks, British by default. Also the chimes |
| Brain | `vector/brain` | Claude, the free models online (`free.py`), Qwen4 35B, and `picker.py`, which chooses between them |
| Hands | `vector/hands` | Everything it can do, behind the safety check |
| Mind | `vector/mind` | Your second brain: notes, search, reading, pruning and the map |
| Phone | `vector/phone` | The chat, calls, notifications (`push.py`), the page your phone opens (`web`), pairing, and the private link |
| Keys | `vector/keys` | Talk and stop keys |
| Screen | `vector/hud` | The orb, the pop-ups over your screen (`cards.py` picks them) and the app window |
| Core | `vector/core` | The conversation, commands, alerts, routines and memory |

To add your own part, write a class like the one in that folder's `base.py`, then set `engine = "your_module:YourClass"` in
`settings.toml`. To give Vector a new ability, drop a Python file into `plugins/`. `plugins/README.md` shows how, and `dice.py` is an example.

The screen is plain web code in `vector/hud/web`: `core.js` draws the sphere, `mind.js` the map and timelines, `popups.js` what shows over your desktop, `hud.js` has the screens and `sample.js` is a
made-up school day. Open `index.html` in a browser to try it without the app.

## Check it

    .venv/bin/python -m pytest              # fast tests, no models
    .venv/bin/python -m tests.behaviour     # questions in text, with the real brain
    .venv/bin/python -m tests.conversation  # a full conversation, without sound
    .venv/bin/python -m tests.shake         # random presses, interruptions and stops, all at once

**Check everything** under Controls tries what only works with Vector's own permissions. Problems are written to `logs/vector.log` and
`logs/crash.log`. The log includes what you said, and stays on this Mac.
Run `launcher/build.sh` again only if you change that folder or move the project. macOS will then ask for permissions again.
