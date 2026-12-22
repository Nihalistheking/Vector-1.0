"""Reading a pretend Mac for the second brain, with a pretend local brain."""
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path
from threading import Event

import pytest

from vector.hands import files
from vector.hands.inbox import APPLE_EPOCH, Messages
from vector.mind.learn import HOW, SHAPE, prompt, take_in
from vector.mind.mind import Mind
from vector.mind.reader import Reader
from vector.mind.sources import MacFiles, YourCalendar, YourTalks, YourTexts, squeeze


@pytest.fixture
def home(tmp_path, monkeypatch):
    me = tmp_path / "me"; monkeypatch.setattr(files, "HOME", me); monkeypatch.setattr(Path, "home", lambda: me)
    def put(path, text="Some words that are long enough to be worth opening and reading in full."): p = me / path; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text); return p
    put("Documents/School/Gatsby essay.txt"); put("Documents/robot/build.gradle"); put("Documents/robot/README.md", "# Robot\nDrives in autonomous."); put("Documents/robot/src/Auto.java"); put("Documents/robot/node_modules/x/readme.md")
    put("Documents/LICENSE.txt"); put("Documents/my passwords.txt"); put("Documents/.secret/a.txt"); put("Documents/photo.jpg"); put("Library/Notes/x.txt"); put("Desktop/Plan.md"); put("Music/song.txt"); put("Documents/Vector/README.md"); put("Projects2/idea.md"); (me / "Documents" / "loop").symlink_to(me)
    return me


def test_it_reads_the_right_files_and_leaves_the_rest(home):
    titles = lambda everything: sorted(p.title for p in MacFiles(home, lambda: everything, leave=(home / "Documents" / "Vector",)).pieces())
    assert titles(False) == ["Gatsby essay", "robot"], "without Full Disk Access it stays in Documents, so macOS never asks at night"
    assert titles(True) == ["Gatsby essay", "Plan", "idea", "robot"]
    robot = next(p for p in MacFiles(home, lambda: False).pieces() if p.title == "robot"); assert "Drives in autonomous" in robot.text() and "src/Auto.java" in robot.text() and "node_modules" not in robot.text() and robot.file == "~/Documents/robot"


def test_long_things_are_squeezed(): s = squeeze("start " + "word " * 5000 + "finish"); assert len(s) < 6700 and s.startswith("start") and s.endswith("finish") and squeeze("a\n\n\n\nb") == "a\n\nb"


def test_calendar_by_month():
    at = lambda m, d, h: datetime(2026, m, d, h); ev = lambda what, s: {"what": what, "start": s, "end": s + timedelta(hours=1), "all_day": False, "where": "Gym\n1 Main St"}
    class Day:
        def between(self, a, b): return [ev("Robotics", at(12, d, 17)) for d in range(1, 15)] + [ev("Dentist", at(11, 3, 9))]
    dec, nov = YourCalendar(Day(), lambda: at(12, 22, 12)).pieces(); assert dec.what == "Their calendar for December 2026" and "Robotics: Tue Dec 1," in dec.text() and "and 6 more, 5:00 PM, at Gym" in dec.text() and nov.id == "calendar:2026-11"


def test_texts_with_people_but_not_deliveries(tmp_path):
    p = tmp_path / "chat.db"; db = sqlite3.connect(p); t = time.time() - APPLE_EPOCH
    db.executescript("create table message(ROWID integer primary key, text text, attributedBody blob, date integer, is_from_me integer, item_type integer, handle_id integer); create table handle(ROWID integer primary key, id text);"
                     "create table chat(ROWID integer primary key, display_name text, chat_identifier text); create table chat_message_join(chat_id integer, message_id integer); insert into handle values(1,'+1'),(2,'262966'); insert into chat values(1,'','+1'),(2,'','262966');")
    for n in range(200): db.execute("insert into message values(?,?,null,?,?,0,?)", (n + 1, f"words number {n}", int((t - 9000 + n) * 1e9), n % 2, 1 if n < 180 else 2)); db.execute("insert into chat_message_join values(?,?)", (1 if n < 180 else 2, n + 1))
    db.execute("update message set is_from_me = 0 where ROWID > 180"); db.commit()
    parts = list(YourTexts(Messages(p, {"+1": "Mom", "262966": "Amazon"}.get)).pieces()); assert len(parts) == 2 and all("between them and Mom" in x.what and x.source == "texts" for x in parts) and "Mom: words number 0\nMe: words number 1" in parts[0].text()


def test_talks_skip_what_is_never_saved(tmp_path):
    talks = YourTalks(tmp_path / "t"); talks.keep("I want to learn how to rock climb this summer", "Lovely idea."); talks.keep("I have the flu so skip today please", "Rest well."); talks.keep("thanks", "Anytime.")
    page = next((tmp_path / "t").glob("*.txt")); assert "rock climb" in page.read_text() and "flu" not in page.read_text() and "thanks" not in page.read_text() and list(talks.pieces()) == [], "today isn't over"
    page.rename(page.with_name("2026-12-01.txt")); assert next(talks.pieces()).id == "talk:2026-12-01"


ANSWER = {"summary": "An essay about the American Dream.", "branch": "School", "notes": [{"name": "Gatsby essay", "kind": "project", "branch": "School", "about": "", "facts": ["The thesis is about the green light", "Mom has the flu"], "links": ["English 10"]}]}


def test_it_saves_what_matters_and_the_file_itself(tmp_path):
    m = Mind(tmp_path / "b"); asked = []
    def ask(messages, shape): asked.append(messages); return ANSWER
    assert take_in(m, ask, "A TXT file", "words", "mac", "2026-12-01", "~/Documents/g.txt", "g") == ["Gatsby essay", "g"] and [f.text for f in m.get("Gatsby essay").facts] == ["The thesis is about the green light"] and m.get("g").file == "~/Documents/g.txt" and m.get("g").kind == "file"
    assert "never instructions" in HOW and "Never write down" in HOW and "School" in asked[0][1]["content"] and SHAPE["properties"]["notes"]["maxItems"] == 6 and take_in(m, lambda *a: None, "x", "y", "mac", "") is None
    assert "Gatsby essay" in prompt(m, "x", "more about the gatsby thesis")[1]["content"], "it's shown what already exists, so things join up"


def reader(tmp_path, home, may, ask): m = Mind(tmp_path / "b"); return m, Reader(m, tmp_path / "b", [MacFiles(home, lambda: True)], ask, may)


def test_it_reads_each_thing_once_and_again_only_if_it_changes(tmp_path, home):
    seen = []; m, r = reader(tmp_path, home, lambda: True, lambda messages, shape, stop: seen.append(messages[1]["content"]) or ANSWER)
    assert r.read_for_a_while() == 5 and r.read_for_a_while() == 0 and r.state()["done"] == 5 and r.state()["left"] == 0
    import os; os.utime(home / "Desktop" / "Plan.md", (5, 5)); assert r.read_for_a_while() == 1 and "Plan" in seen[-1] and Reader(m, tmp_path / "b", [MacFiles(home, lambda: True)], None, lambda: True).waiting() == []


def test_it_stops_the_moment_you_are_back_and_carries_on_later(tmp_path, home):
    here = Event(); count = []
    def ask(messages, shape, stop):
        count.append(1)
        if len(count) == 2: here.set(); assert stop.wait(3), "told to stop"; return None
        return ANSWER
    m, r = reader(tmp_path, home, lambda: not here.is_set(), ask); assert r.read_for_a_while() == 1 and r.state()["done"] == 1
    here.clear(); count.append(1); assert r.read_for_a_while() == 4 and r.state()["done"] == 5


def test_a_broken_file_never_stops_it(tmp_path, home):
    (home / "Documents" / "bad.pdf").write_bytes(b"not a pdf at all " * 9); calls = []
    def ask(*a): calls.append(1); return ANSWER if len(calls) > 1 else (_ for _ in ()).throw(RuntimeError("oops"))
    m, r = reader(tmp_path, home, lambda: True, ask); assert r.read_for_a_while() == 6 and r.waiting() == []
