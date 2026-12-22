# Vector 1.3

A voice assistant that lives on this Mac, with a holographic screen. Hold a key, talk, and it answers out loud.

## Use it

1. Open **Vector** from the Applications folder in your home folder, or with Spotlight. The sphere forms while it wakes up.
2. Hold **Right Option** in any app, talk, then let go. In Vector's own window you can also hold the sphere or the space bar, or type.
3. Hold it again while Vector is speaking to interrupt.
4. **Control Escape** stops everything.

When you talk, the orb flies out of its corner and the panels open over whatever you're doing. Turn them off from the
menu bar, under Controls, or by saying "panels off". You can also say "show me everything" or "open my alerts".

macOS asks for three permissions the first time:

- **Documents folder**, because Vector's own files are in there. It can't start until you allow this.
- **Microphone**, so it can hear you. The mic is only open while you hold to talk.
- **Input Monitoring**, so it notices the talk key in any app. Vector only compares key codes. It never saves what you type.

## Where things are kept

- `data/` has what you choose in the app: your alert list (`alerts.json`) and Controls (`choices.json`). Only your account
  can read them, git ignores them, and they never leave this Mac.
- `settings.toml` has the rest, such as the voice and the keys. Restart Vector after a change.

## Swap a part

| Part | Folder | What it does now |
| --- | --- | --- |
| Ears | `vector/ears` | Parakeet turns speech into text |
| Voice | `vector/voice` | Kokoro speaks, British by default. Also the chimes |
| Brain | `vector/brain` | Qwen4 35B on this Mac, and a slot for Claude |
| Keys | `vector/keys` | Talk and stop keys |
| Screen | `vector/hud` | The orb, the panels over your desktop and the app window |
| Core | `vector/core` | The conversation, alert list, spoken commands, and what connects the parts |

To add your own part, write a class like the one in that folder's `base.py`, then set
`engine = "your_module:YourClass"` in `settings.toml`.

The screen is plain web code in `vector/hud/web`: `core.js` draws the sphere, `hud.js` has the screens and `sample.js` is a
made-up school day. Open `index.html` in a browser to try it without the app.

## Check it

    .venv/bin/python -m pytest              # fast tests, no models
    .venv/bin/python -m tests.behaviour     # questions in text, with the real brain
    .venv/bin/python -m tests.conversation  # a full conversation, without sound

Problems are written to `logs/vector.log`, which includes what you said and stays on this Mac.
Run `launcher/build.sh` again only if you change that folder or move the project. macOS will then ask for permissions again.
`launcher/icon.py` redraws the app icon.
