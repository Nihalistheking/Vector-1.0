# Vector 1.4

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
| Files | "Find my essay on Rome" "Make a study guide from my chapter 9 notes" "Undo that". You can also drop a file on the window |
| Google | "Any new emails?" "Save that as a Google Doc" |
| Texts | "Any new texts?" "Text Mom I'm on my way" (it always asks before sending) |
| School | "What do I need on my chem test to get an A?" "What if I get 45 out of 50 on my essay?" |
| Music | "Play Clair de Lune" "Put on something for studying" "Next song" "What's playing?" |
| Code | "Fix the bug in my robot project" |
| The web | "Open Gmail in my school account" picks one of your Chrome accounts. "In your own browser, look up…" uses Vector's |
| Itself | "What can you do?" "Panels off" "Open my alerts" "Remember that I play trumpet" "Every weekday at 7, brief me" |

## Which brain answers

- Sums, times, conversions and everyday commands need no AI at all.
- **Qwen4**, on this Mac, takes the really easy questions.
- **Claude**, signed in with your plan, takes everything else, one effort level above what the question needs. Below 10% of your
  limit, Qwen4 takes over and Vector tells you.
- When Qwen4 is short on memory or still waking up, Claude covers for it.

## The rules it can't break

They're code in `vector/hands/safety.py`, not instructions to an AI.

- **Never:** passwords, card details and banking pages, deleting anything for good, handing in schoolwork, system files.
- **Asks first:** sending, sharing, buying, changing or trashing something you have, and commands while coding.
- **Private:** texts are read on this Mac and never sent to Claude. Apps under "Hidden from Claude" in Controls are kept from it, and you can add your own.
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

`data/` holds what you choose and what Vector remembers: `choices.json`, `alerts.json`, `memory.md`, `routines.json`, and
`browser/`, the profile of Vector's own Chrome. Only your
account can read them and git ignores them. Logins are in your Mac's Keychain. `settings.toml` has the rest, such as the voice and
the keys. Restart Vector after changing it.

## Swap a part

| Part | Folder | What it does now |
| --- | --- | --- |
| Ears | `vector/ears` | Parakeet turns speech into text, and `wake.py` listens for the name |
| Voice | `vector/voice` | Kokoro speaks, British by default. Also the chimes |
| Brain | `vector/brain` | Qwen4 35B, Claude, and `picker.py`, which chooses between them |
| Hands | `vector/hands` | Everything it can do, behind the safety check |
| Keys | `vector/keys` | Talk and stop keys |
| Screen | `vector/hud` | The orb, the panels over your desktop and the app window |
| Core | `vector/core` | The conversation, commands, alerts, routines and memory |

To add your own part, write a class like the one in that folder's `base.py`, then set `engine = "your_module:YourClass"` in
`settings.toml`. To give Vector a new ability, drop a Python file into `plugins/`. `plugins/README.md` shows how, and `dice.py` is an example.

The screen is plain web code in `vector/hud/web`: `core.js` draws the sphere, `hud.js` has the screens and `sample.js` is a
made-up school day. Open `index.html` in a browser to try it without the app.

## Check it

    .venv/bin/python -m pytest              # fast tests, no models
    .venv/bin/python -m tests.behaviour     # questions in text, with the real brain
    .venv/bin/python -m tests.conversation  # a full conversation, without sound
    .venv/bin/python -m tests.shake         # random presses, interruptions and stops, all at once

**Check everything** under Controls tries what only works with Vector's own permissions. Problems are written to `logs/vector.log` and
`logs/crash.log`. The log includes what you said, and stays on this Mac.
Run `launcher/build.sh` again only if you change that folder or move the project. macOS will then ask for permissions again.
