# How a part plugs in

Each part owns exactly these files, and touches nothing else:

    vector/parts/<name>/            the feature. __init__.py ends with `part = YourPart`
    vector/hud/web/parts/<name>.js  its screen
    vector/hud/web/parts/<name>.css
    tests/test_<name>.py

`vector/parts/__init__.py` has `Part` (what to override) and `Host` (what you can use). `tests/fake_host.py` has a `FakeHost` for tests.

## The screen

Plain JavaScript, no libraries. The file registers one object. `hud.js` does the rest:

    PARTS.study = {
      title: 'Study', place: 'school',   // a tab on the School page. place: 'people' is a page of its own
      sample: {...},                     // made-up data for the web preview
      draw(d, ui) { return ui.plain('Flashcards', `<p>${ui.esc(d.next)}</p>`, 'c6'); },
      after(box, d, ui) {},              // it's on the page now: charts, focus, timers
      input(field, d, ui) {},            // something with data-in changed
    };

- `d` is what `Part.data()` returned, or what `host.show()` sent last, or `sample`.
- `ui` has `esc` (use it on every word that isn't yours), `plain(title, html, width, corner)` for a panel (`c12`, `c7`, `c6`, `c5` or `c4` of 12 columns),
  `row(left, right)`, `pickOne(id, {key: label}, now, extra)`, `redraw()`, `tell(what, value)` and `bridge` (true in the real app).
- A button is `<button data-do="flip" data-value="3">Flip</button>`. Pressing it calls `Part.told("flip", "3")`, or `PARTS.study.press('flip', '3', d, ui)` first if you
  have one. Return true from `press` to handle it on the page alone, which is also how the preview works.
- Colors are the variables at the top of `hud.css`: `--ice`, `--hot`, `--mid`, `--soft`, `--line`, and `--warn` (orange, only for warnings). Prefix your own classes with the part's name.
- `press`, `input` and `key(key, d, ui)` are optional. A `<form data-do="add">` sends all its named fields as one object. `empty(ui)` is what to show before there's any data.
- Redrawing keeps the scroll and whatever is being typed, as long as each field has an `id`.
- Text is at least 14px. Sentence case. It has to work from 390 to 1600 pixels wide.

See it with `.venv/bin/python tests/look.py 1440x900 school study` (page, then tab). The picture lands in a temporary folder, and it prints where, along with any script errors.
