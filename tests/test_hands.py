"""The toolbox: every action is checked first, asked about when it should be, and can be undone. Uses a pretend home folder."""
import time
from datetime import datetime
from pathlib import Path

import pytest

from vector.hands import files, mac, safety, screen
from vector.hands.approvals import Approvals
from vector.hands.timers import Timers, remaining, spoken
from vector.hands.toolbox import Hands


class Say:
    """Stands in for you, answering every question the same way."""
    def __init__(self, yes): self.yes, self.asked = yes, []
    def ask(self, text, detail=""): self.asked.append(text); return self.yes


@pytest.fixture
def home(tmp_path, monkeypatch):
    me = tmp_path / "me"; (me / "Documents").mkdir(parents=True); (me / "Documents" / "a.txt").write_text("first")
    monkeypatch.setattr(files, "HOME", me); monkeypatch.setattr(Path, "home", lambda: me); return me


def hands(yes=True, **more): return Hands(Say(yes), **more)


def test_files_can_be_made_moved_and_undone(home):
    h = hands()
    d = home / "Documents"
    assert "Saved" in h.do("write_file", {"path": str(d / "new.md"), "text": "hi"}) and (d / "new.md").read_text() == "hi" and h.approvals.asked == []
    h.do("make_folder", {"path": str(d / "Chem")}); assert "Moved" in h.do("move_file", {"path": str(d / "new.md"), "to": str(d / "Chem")})
    assert (d / "Chem" / "new.md").exists() and "Undone" in h.do("undo_last") and (d / "new.md").exists()
    assert "first" in h.do("read_file", {"path": str(d / "a.txt")}) and "a.txt" in h.do("list_folder", {"folder": str(d)})
    assert "nothing to undo" in h.do("undo_last")


def test_changing_a_file_asks_first(home):
    path, no, yes = str(home / "Documents" / "a.txt"), hands(False), hands(True)
    assert "said no" in no.do("write_file", {"path": path, "text": "x"}) and Path(path).read_text() == "first" and no.approvals.asked == ["Shall I change a.txt?"]
    yes.do("write_file", {"path": path, "text": "second"}); assert Path(path).read_text() == "second"
    yes.do("undo_last"); assert Path(path).read_text() == "first"
    assert "said no" in no.do("trash_file", {"path": path}) and Path(path).exists()


def test_refusals_never_reach_the_file_system(home):
    h = hands()
    for name, given in (("read_file", {"path": "/etc/hosts"}), ("read_file", {"path": str(home / ".ssh" / "id")}), ("trash_file", {"path": str(home / "Documents")}), ("open_website", {"url": "file:///etc"}),
                        ("write_file", {"path": "/tmp/x", "text": "x"}), ("list_folder", {"folder": "/"})):
        assert h.do(name, given).startswith("Not allowed"), name
    assert h.approvals.asked == [] and all(e["how"] == "refused" for e in h.log)
    assert not any("delete" in n for n in h.tools), "there is no tool that deletes for good"


@pytest.fixture
def window(monkeypatch):
    v = screen.View("Google Chrome", 7, "Chem quiz", "https://school.schoology.com/quiz", "", {
        1: screen.Thing("e1", "AXButton", "Next"), 2: screen.Thing("e2", "AXButton", "Submit"), 3: screen.Thing("e3", "AXTextField", "Answer"), 4: screen.Thing("e4", "AXTextField", "Password", True), 5: screen.Thing("e5", "AXButton", "Send")})
    done = []; monkeypatch.setattr(screen, "peek", lambda: screen.View(v.app, v.pid, v.title, v.url)); monkeypatch.setattr(screen, "read", lambda: v); monkeypatch.setattr(time, "sleep", lambda s: None)
    monkeypatch.setattr(screen, "press", lambda t: done.append(t.label)); monkeypatch.setattr(screen, "type_into", lambda t, text, r=False: done.append(text)); return v, done


def test_schoolwork_is_never_handed_in(window):
    v, done = window; h = hands(True); h.do("look_at_window")
    assert "Pressed" in h.do("press", {"number": 1}) and "Not allowed" in h.do("press", {"number": 2}) and done == ["Next"]
    assert "Typed" in h.do("type_text", {"number": 3, "text": "42"}) and "Not allowed" in h.do("type_text", {"number": 4, "text": "hunter2"}) and done == ["Next", "42"]
    assert "Pressed" in h.do("press", {"number": 5}) and h.approvals.asked == ["Shall I press “Send” in Google Chrome?"]
    assert "no number" in h.do("press", {"number": 99})


def test_a_changed_window_is_never_pressed(window, monkeypatch):
    v, done = window; h = hands(); h.do("look_at_window")
    monkeypatch.setattr(screen, "peek", lambda: screen.View(v.app, v.pid, "Something else"))
    assert "changed since" in h.do("press", {"number": 1}) and done == []


def test_blocked_apps_stay_hidden_from_claude(window, monkeypatch):
    monkeypatch.setattr(screen, "peek", lambda: screen.View("Messages", 9, "Mom")); h = hands()
    assert "blocked list" in h.do("look_at_window") and "blocked list" in h.do("see_screen")
    monkeypatch.setattr(screen, "peek", lambda: screen.View("Safari", 9, "Loading"))
    monkeypatch.setattr(screen, "read", lambda: screen.View("Safari", 9, "Accounts", "https://www.chase.com/x", "Balance $5"))
    assert "Balance" not in h.do("look_at_window"), "checked again once the address is known"


def test_reminders_and_timers():
    class Day:
        saved = []
        def add_reminder(self, what, when): self.saved.append((what, when)); return True
        def add_event(self, *a): self.saved.append(a); return True
    h = hands(day=Day()); assert "Reminder saved" in h.do("add_reminder", {"what": "SAT prep", "when": "2026-12-21T21:00"}) and Day.saved == [("SAT prep", datetime(2026, 12, 21, 21))]
    assert "10:00 AM" in h.do("add_event", {"what": "Dentist", "start": "2026-12-22T10:00"}) and "didn't work" in h.do("add_reminder", {"what": "x", "when": "soonish"})
    rang = []; t = Timers(rang.append); t.start(.05, "tea"); assert t.left()[0][0] == "tea"
    end = time.monotonic() + 2
    while not rang and time.monotonic() < end: time.sleep(.01)
    assert rang == ["tea"] and t.left() == []
    t.start(600); assert t.cancel() == 1 and spoken(600) == "10 minute" and spoken(90) == "1 minute 30 second" and remaining(3700) == "1 hour and 2 minutes"


def test_documents_are_laid_out_properly(home):
    from vector.hands.pages import to_html
    page = to_html("# Guide\n\nThe **key** idea is *yield* & more.\n\n- one\n- two\n\n1. first\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n- [ ] do it\n<script>alert(1)</script>")
    for part in ("<h1>Guide</h1>", "<b>key</b>", "<i>yield</i> &amp; more", "<ul><li>one</li><li>two</li></ul>", "<ol><li>first</li></ol>", "<th>A</th>", "<td>2</td>", "☐ do it"): assert part in page, part
    assert "<script>" not in page
    p = home / "Documents" / "g.docx"; files.write(str(p), "# Guide\n\nThe **key** idea is that 2 * 3 * 4 = 24."); assert p.read_bytes()[:2] == b"PK" and files.read(str(p)).split() == "Guide The key idea is that 2 * 3 * 4 = 24.".split()


def test_selected_and_copied_words(window, monkeypatch):
    h = hands(); monkeypatch.setattr(screen, "selection", lambda pid: "mitosis"); assert "mitosis" in h.do("selected_text")
    monkeypatch.setattr(screen, "selection", lambda pid: ""); monkeypatch.setattr(screen, "copied", lambda: "from the clipboard"); assert "copied" in h.do("selected_text")
    monkeypatch.setattr(screen, "copied", lambda: None); assert "left it alone" in h.do("selected_text")
    monkeypatch.setattr(screen, "copied", lambda: "4242 4242 4242 4242"); assert "left it alone" in h.do("selected_text")


def test_only_documents_are_opened(home, monkeypatch):
    opened = []; monkeypatch.setattr(files.subprocess, "run", lambda c, **k: opened.append(c[-1])); h = hands(); d = home / "Documents"
    (d / "x.command").write_text("rm"); (d / "tool").write_text("#!/bin/sh"); (d / "tool").chmod(0o755)
    assert "Opened a.txt" in h.do("open_file", {"path": str(d / "a.txt")}) and "program" in h.do("open_file", {"path": str(d / "x.command")}) and "program" in h.do("open_file", {"path": str(d / "tool")}) and len(opened) == 1


def test_you_see_where_it_will_press_first(window, monkeypatch):
    spots = []; monkeypatch.setattr(screen, "where", lambda t: {"x": 1, "y": 2, "w": 30, "h": 10}); h = Hands(Say(False), point=spots.append); h.do("look_at_window")
    h.do("press", {"number": 1}); assert spots == [{"x": 1, "y": 2, "w": 30, "h": 10, "ask": False}]
    spots.clear(); h.do("press", {"number": 5}); assert spots == [{"x": 1, "y": 2, "w": 30, "h": 10, "ask": True}, None], "asked, you said no, and the mark goes away"
    spots.clear(); h.do("press", {"number": 2}); assert spots == [], "nothing is marked when it's refused"


def test_stop_beats_an_action_that_is_already_on_its_way(home):
    p = home / "Documents" / "a.txt"; h = hands(True)
    assert "stopped" in h.do("write_file", {"path": str(p), "text": "x"}, True, lambda: True) and p.read_text() == "first" and h.log[-1]["how"] == "stopped"


def test_stop_ends_the_coding_helper(monkeypatch):
    import asyncio
    from threading import Event, Thread
    from vector.brain.claude import ClaudeBrain, _Gate
    c = ClaudeBrain({"label": "Claude"}); started, ended, got = Event(), Event(), []
    async def code(folder, task, report):
        started.set()
        try: await asyncio.sleep(30)
        except asyncio.CancelledError: ended.set(); raise
    monkeypatch.setattr(c, "_code", code); Thread(target=lambda: got.append(c.workshop(Path("."), "x"))).start(); assert started.wait(2)
    from types import SimpleNamespace as Bag
    busy, waiting, stopped = Event(), Event(), []; gate = _Gate(); gate.cancel = busy; c._lines["medium"] = Bag(gate=gate, client=Bag(interrupt=lambda: stopped.append(1) or asyncio.sleep(0)))
    c._run(c._interrupt("medium", waiting)).result(2); assert not ended.is_set() and not stopped, "stopping something still in the queue leaves the one being answered alone"
    c._run(c._interrupt("medium", busy)).result(2); assert ended.wait(2) and stopped; c._lines.clear()
    end = time.monotonic() + 2
    while not got and time.monotonic() < end: time.sleep(.01)
    assert "stopped" in got[0]; gate = _Gate(); assert not gate.shut(); gate.cancel = Event(); assert not gate.shut(); gate.cancel.set(); assert gate.shut(); c.stop()


def test_playing_one_particular_thing(monkeypatch):
    from vector.hands.connections import NEEDED
    ran = []; monkeypatch.setattr(mac, "script", lambda s: ran.append(s) or ""); monkeypatch.setattr(mac, "spotify_open", lambda: True); h = hands()
    link = "11dFghVXANMlKmJXsNCbNl"[:22]
    assert h.do("play_music", {"link": f"https://open.spotify.com/track/{link}?si=x"}) == "Playing." and ran == [f'tell application "Spotify" to play track "spotify:track:{link}"']
    assert "isn't a Spotify" in h.do("play_music", {"link": 'x" to quit'}) and len(ran) == 1
    for q in ("[4 PM] Play some Daft Punk", "[4 PM] Vector, put on my study playlist", "Can you play Clair de Lune"): assert NEEDED.search(q), q
    for q in ("[4 PM] What role did farms play in the economy?", "[4 PM] Explain fair play"): assert not NEEDED.search(q), q


def test_a_test_copy_never_touches_your_keychain():
    """A copy that did once made macOS ask for the user's password. It must not even get as far as asking."""
    import subprocess, sys
    code = "import Security as S\nfrom vector.hands import keychain as k\nS.SecItemCopyMatching = S.SecItemAdd = S.SecItemDelete = lambda *a: 1 / 0\nassert k.load('schoology') is None and k.save('schoology', {}) is False and k.forget('schoology') is None"
    import os; assert subprocess.run([sys.executable, "-c", code], env={**os.environ, "VECTOR_DATA": "/tmp/x"}, timeout=30).returncode == 0
