"""Reading a pretend Mac for the second brain, with a pretend local brain."""
import os
import sqlite3
import stat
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
        def between(self, a, b): return [ev("Robotics", at(12, d, 17)) for d in range(1, 15)] + [ev("Chess club", at(11, 3, 9)), ev("Dentist", at(11, 4, 9))]
    dec, nov = YourCalendar(Day(), lambda: at(12, 22, 12)).pieces(); assert dec.what == "Their calendar for December 2026" and "Robotics: Tue Dec 1," in dec.text() and "and 6 more, 5:00 PM, at Gym" in dec.text() and nov.id == "calendar:2026-11" and "Chess club" in nov.text() and "Dentist" not in nov.text(), "health is never even shown to a brain"


def test_texts_with_people_but_not_deliveries(tmp_path):
    p = tmp_path / "chat.db"; db = sqlite3.connect(p); t = time.time() - APPLE_EPOCH
    db.executescript("create table message(ROWID integer primary key, text text, attributedBody blob, date integer, is_from_me integer, item_type integer, handle_id integer); create table handle(ROWID integer primary key, id text);"
                     "create table chat(ROWID integer primary key, display_name text, chat_identifier text); create table chat_message_join(chat_id integer, message_id integer); insert into handle values(1,'+1'),(2,'262966'); insert into chat values(1,'','+1'),(2,'','262966');")
    for n in range(200): db.execute("insert into message values(?,?,null,?,?,0,?)", (n + 1, f"words number {n}", int((t - 9000 + n) * 1e9), n % 2, 1 if n < 180 else 2)); db.execute("insert into chat_message_join values(?,?)", (1 if n < 180 else 2, n + 1))
    db.execute("update message set is_from_me = 0 where ROWID > 180"); db.commit()
    look = lambda: list(YourTexts(Messages(p, {"+1": "Mom", "262966": "Amazon"}.get)).pieces()); parts = look(); assert len(parts) == 3 and all("between them and Mom" in x.what and x.source == "texts" and x.own_dates for x in parts) and "Mom: words number 0\nMe: words number 1" in parts[0].text() and parts[0].text().startswith(f"[{datetime.fromtimestamp(t - 9000 + APPLE_EPOCH):%A, %B} ")
    was = {x.id: x.stamp for x in parts}
    for n in range(300, 330): db.execute("insert into message values(?,?,null,?,1,0,1)", (n, f"later {n}", int((t - 5000 + n) * 1e9))); db.execute("insert into chat_message_join values(1,?)", (n,))
    db.commit(); now = {x.id: x.stamp for x in look()}; assert [i for i in was if now.get(i) == was[i]] == list(was)[:2] and list(was)[2] in now and now[list(was)[2]] > was[list(was)[2]], "only the stretch that grew is read again"
    db.execute("delete from message where ROWID <= 35"); db.execute("delete from chat_message_join where message_id <= 35"); db.commit(); later = {x.id: x.stamp for x in look()}; assert sum(later.get(i) == s for i, s in now.items()) >= 1, "and old ones going away doesn't start everything over"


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


def test_by_friday_can_become_a_real_date(tmp_path):
    m = Mind(tmp_path / "b"); said = prompt(m, "A text", "Print it by Friday", "2026-12-15")[1]["content"]
    assert "Written on: Tuesday, December 15, 2026" in said and "Fri Dec 18" in said and "Tue Dec 22" in said and "real date" in HOW
    assert "Written on" not in prompt(m, "A calendar", "x")[1]["content"] and "Written on" not in prompt(m, "x", "x", "some day")[1]["content"]
    seen = []; take_in(m, lambda messages, shape: seen.append(messages[1]["content"]) or {"summary": "", "branch": "", "notes": []}, "A text", "words", "mac", "2026-12-15", written="2026-12-15"); assert "December 15" in seen[0]; take_in(m, lambda messages, shape: seen.append(messages[1]["content"]) or {"summary": "", "branch": "", "notes": []}, "A text", "words", "texts", "2026-12-15"); assert "December" not in seen[1], "texts carry their own dates"


def test_only_dates_and_nothing_said_is_not_worth_reading(tmp_path):
    from vector.mind.sources import Piece
    asked = []; text = "\n".join(f"[Thursday, December {d}, 2026]\nMe: ok" for d in range(10, 15))
    r = Reader(Mind(tmp_path / "b"), tmp_path / "b", [type("S", (), {"pieces": lambda self: iter([Piece("texts:a", 1.0, "texts", lambda: text, "texts")])})()], lambda *a: asked.append(a), lambda: True)
    assert r.read_for_a_while() == 1 and asked == []


def test_a_changed_page_replaces_what_it_said(tmp_path):
    from vector.mind.sources import Piece
    m = Mind(tmp_path / "b"); page = {"stamp": 1.0, "facts": ["The recital is on January 5", "Bring sheet music"], "id": "calendar:2027-01"}; words = "the calendar for that month with enough words in it to be worth reading at all"
    source = type("S", (), {"pieces": lambda self: iter([Piece(page["id"], page["stamp"], "A calendar", lambda: words, "calendar"), Piece("file:/x", 1.0, "A file", lambda: words, "mac")])})()
    ask = lambda messages, shape, stop: {"summary": "", "branch": "Plans", "notes": [{"name": "Recital", "kind": "event", "branch": "Plans", "about": "", "facts": page["facts"] if "A calendar" in messages[1]["content"] else ["Bring sheet music"], "links": []}]}
    r = Reader(m, tmp_path / "b", [source], ask, lambda: True); said = lambda: sorted(f.text for f in m.get("Recital").facts)
    assert r.read_for_a_while() == 2 and said() == ["Bring sheet music", "The recital is on January 5"] and r.read_for_a_while() == 0
    page.update(stamp=2.0, facts=["The recital is on January 19"]); assert r.read_for_a_while() == 1 and said() == ["Bring sheet music", "The recital is on January 19"], "the old date goes, and what the file also says stays"
    page.update(stamp=3.0, id="project:/robot", facts=["You added the arm"]); r.read_for_a_while(); page.update(stamp=4.0, facts=["You tuned the arm"]); r.read_for_a_while(); assert {"You added the arm", "You tuned the arm"} <= set(said()), "a project keeps its history"


def test_the_calendar_reads_the_same_all_month():
    asked = []; day = type("D", (), {"between": lambda self, a, b: asked.append((a, b)) or []})()
    for d in (1, 15, 31): list(YourCalendar(day, lambda d=d: datetime(2026, 12, d, 9, 30)).pieces())
    assert len(set(asked)) == 1 and asked[0][0].day == 1 and asked[0][1].day == 1 and asked[0][0] < datetime(2026, 1, 2) and asked[0][1] > datetime(2027, 4, 1)


def test_the_map_fills_up_before_anything_is_read(home, tmp_path):
    for path in ("Documents/School/English/Hamlet essay.txt", "Documents/School/English/Reading log.txt", "Downloads/Internship application.txt", "Documents/thoughts.txt", "Documents/Bank statement.txt"):
        p = home / path; p.parent.mkdir(parents=True, exist_ok=True); p.write_text("Some words that are long enough to be worth opening and reading in full.")
    start = datetime(2026, 9, 1, 17); events = [{"what": "Robotics practice", "start": start + timedelta(days=7 * i), "all_day": False, "where": ""} for i in range(12)] + [{"what": "Movie", "start": start, "all_day": False, "where": ""}] + [{"what": "Therapy", "start": start + timedelta(days=i), "all_day": False, "where": ""} for i in range(5)]
    day = type("D", (), {"between": lambda self, a, b: events})(); m = Mind(tmp_path / "b"); asked = []
    r = Reader(m, tmp_path / "b", [MacFiles(home, lambda: True), YourCalendar(day)], lambda *a: asked.append(a), lambda: False); r.waiting(); assert asked == [] and r.left > 5, "no brain was needed"
    place = lambda n: (m.get(n).branch, m.get(n).kind); assert place("Hamlet essay") == ("School", "file") and place("English") == ("School", "topic") and place("robot") == ("Projects", "project") and place("Internship application") == ("Plans", "file") and place("thoughts") == ("Files", "file")
    assert "English" in m.get("Hamlet essay").links and m.get("Robotics practice").about == "On your calendar 12 times, mostly on Tuesdays." and m.get("Movie") is None and m.get("Therapy") is None and m.get("Bank statement") is None, "one-offs, health and money stay off"
    n = len(m); m.prune(["thoughts"]); left = r.left; r.waiting(); assert len(m) == n - 1 and r.left == left - 1, "a pruned file isn't put back, or read"
    g = m.graph(); joined = {i for pair in g["links"] for i in pair}; assert len(joined) == len(g["nodes"]), "every dot hangs on something"


def test_people_you_text_are_on_the_map_by_name(tmp_path):
    talk = lambda who, group, n: (who, group, n, datetime(2026, 12, n), lambda: ["Me: hi"])
    box = type("B", (), {"stretches": lambda self, days: iter([talk("Priya", "", 1), talk("Priya", "", 9), talk("Someone", "", 2), talk("+1 555", "", 3), talk("Sam", "Lab group", 4)])})(); m = Mind(tmp_path / "b")
    Reader(m, tmp_path / "b", [YourTexts(box)], lambda *a: None, lambda: False).waiting()
    assert m.get("Priya").kind == "person" and (m.get("Priya").made, m.get("Priya").seen) == ("2026-12-01", "2026-12-09") and m.get("Lab group").branch == "People" and m.branches() == {"People": 3} and m.get("Priya").about_from == "texts"


def test_files_only_in_icloud_are_on_the_map_but_not_downloaded(home, tmp_path, monkeypatch):
    from vector.mind import sources
    monkeypatch.setattr(sources, "IN_ICLOUD", 0xFFFFFFFF); os.chflags(home / "Documents/School/Gatsby essay.txt", stat.UF_NODUMP); opened = []; monkeypatch.setattr(files, "read", lambda p, n=0: opened.append(p) or "x " * 40)
    m = Mind(tmp_path / "b"); rested = []; r = Reader(m, tmp_path / "b", [MacFiles(home, lambda: False)], lambda *a: {"summary": "", "branch": "", "notes": []}, lambda: True, rest=lambda: rested.append(1)); r.read_for_a_while()
    assert m.get("Gatsby essay") and not any("Gatsby" in p for p in opened) and rested == [1]; assert r.read_for_a_while() == 0 and rested == [1], "nothing was read, so Qwen4 doesn't need to get ready again"


def test_a_brain_that_is_down_doesnt_use_up_the_list(home, tmp_path):
    from vector.brain.base import BrainError
    def down(*a): raise BrainError("Qwen4 was closed.")
    m = Mind(tmp_path / "b"); r = Reader(m, tmp_path / "b", [MacFiles(home, lambda: True)], down, lambda: True); assert r.read_for_a_while() == 0; waiting = len(r.waiting()); assert waiting > 3 and r.state()["done"] == 0
    r._ask = lambda *a: {"summary": "", "branch": "School", "notes": []}; assert r.read_for_a_while() == waiting and r.waiting() == []


def test_an_answer_that_ran_out_of_room_still_counts():
    import json
    from vector.brain.llama import _mend
    whole = {"summary": "s", "branch": "School", "notes": [{"name": "A", "facts": ["x {y}"]}, {"name": "B", "facts": ["z"]}]}; said = json.dumps(whole)
    assert _mend(said[:-8]) == {**whole, "notes": whole["notes"][:1]} and _mend('{"summary": "s", "notes": [') is None and _mend("") is None


def test_what_a_name_alone_said_gives_way(tmp_path):
    m = Mind(tmp_path / "b"); m.learn([{"name": "Priya", "kind": "person", "about": "You text each other."}, {"name": "Chess", "kind": "event", "branch": "Plans", "about": "On your calendar 12 times, mostly on Tuesdays."}], "texts")
    m.learn([{"name": "Priya", "about": "A friend in biology."}, {"name": "Chess", "about": "The chess club."}], "mac"); assert (m.get("Priya").about, m.get("Priya").about_from, m.get("Chess").about) == ("A friend in biology.", "mac", "The chess club.")


def test_people_you_know_are_read_before_groups_and_strangers(tmp_path):
    talk = lambda who, group, n: (who, group, n, datetime(2026, 12, n), lambda: ["Me: hi"])
    box = type("B", (), {"stretches": lambda self, days: iter([talk("Sam", "Lab group", 20), talk("Priya", "", 1), talk("Someone", "", 9), talk("Eli", "", 5)])})()
    assert [p.stamp for p in Reader(Mind(tmp_path / "b"), tmp_path / "b", [YourTexts(box)], lambda *a: None, lambda: False).waiting()] == [datetime(2026, 12, n).timestamp() for n in (5, 1, 20, 9)]


def test_days_people_mention_get_their_real_date():
    from vector.core.when import with_dates
    thursday = datetime(2026, 12, 17, 20)
    for said, means in (("let's do tuesday at 4", "let's do tuesday (Dec 22) at 4"), ("i'll bring it tmrw", "i'll bring it tmrw (Dec 18)"), ("Tomorrow or Saturday?", "Tomorrow (Dec 18) or Saturday (Dec 19)?"), ("that was last monday", "that was last monday (Dec 14)"), ("see you thursday", "see you thursday"), ("on friday (Dec 18) then", "on friday (Dec 18) then"), ("my sundays are free", "my sundays are free"), ("no days here", "no days here")):
        assert with_dates(said, thursday) == means, with_dates(said, thursday)
