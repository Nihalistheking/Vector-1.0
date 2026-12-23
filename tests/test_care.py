"""Undo and the self-check. Made-up files in a temporary folder; nothing real is read, sent or asked of Claude."""
import json
import os
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from tests.fake_host import FakeHost
from vector.core.choices import Choices
from vector.hands import files, safety
from vector.hands.approvals import Approvals
from vector.hands.toolbox import Hands
from vector.parts.care import Care, check, undo as undoing
from vector.parts.care.undo import Undo

NOW = datetime(2026, 12, 22, 16, 0)


@pytest.fixture
def home(tmp_path, monkeypatch):
    me = tmp_path / "me"
    (me / "Documents").mkdir(parents=True)
    (me / ".Trash").mkdir()

    def to_trash(p: Path) -> Path:
        where = me / ".Trash" / p.name
        n = 1
        while where.exists():
            n, where = n + 1, me / ".Trash" / f"{p.name} {n}"
        p.rename(where)
        return where
    monkeypatch.setattr(files, "HOME", me)
    monkeypatch.setattr(Path, "home", lambda: me)
    monkeypatch.setattr(files, "to_trash", to_trash)
    monkeypatch.setattr(files, "keeper", None)  # put back after each test
    return me


@pytest.fixture
def made(home, tmp_path):
    """The part, started, with Vector's hands and a yes to every question."""
    host = FakeHost(tmp_path / "data", "care")
    care = Care(host)
    care.spawn = lambda job: job()
    care.start()

    class Yes:
        asked = []
        def ask(self, text, detail=""): self.asked.append((text, detail)); return host.yes
    hands = Hands(Yes(), extra=care.tools())
    hands.watch = care.noticed
    return care, hands, host, home / "Documents"


def read(p): return p.read_text()


def test_undoing_an_edit_and_redoing_it(made):
    care, h, host, d = made
    (d / "essay.txt").write_text("my draft")
    h.do("write_file", {"path": str(d / "essay.txt"), "text": "Vector's version"})
    assert "Undone" in h.do("undo_last") and read(d / "essay.txt") == "my draft"
    assert "Done again" in h.do("redo") and read(d / "essay.txt") == "Vector's version"
    assert care.answer("Undo the undo.") == "There's nothing to redo."


def test_new_files_moves_renames_folders_and_trash(made):
    care, h, host, d = made
    h.do("write_file", {"path": str(d / "new.txt"), "text": "hi"})
    h.do("make_folder", {"path": str(d / "Chem" / "Labs")})
    h.do("move_file", {"path": str(d / "new.txt"), "to": str(d / "Chem" / "Labs")})
    h.do("move_file", {"path": str(d / "Chem" / "Labs" / "new.txt"), "to": str(d / "Chem" / "Labs" / "lab 1.txt")})
    h.do("trash_file", {"path": str(d / "Chem" / "Labs" / "lab 1.txt")})
    assert not (d / "Chem" / "Labs" / "lab 1.txt").exists()
    h.do("undo_last"); assert read(d / "Chem" / "Labs" / "lab 1.txt") == "hi"
    h.do("undo_last"); assert (d / "Chem" / "Labs" / "new.txt").exists()
    h.do("undo_last"); assert (d / "new.txt").exists()
    h.do("undo_last"); assert not (d / "Chem").exists()
    before = len(h.approvals.asked)
    h.do("undo_last")
    assert not (d / "new.txt").exists() and len(h.approvals.asked) == before + 1, "undoing a new file takes it away, so it asks"
    assert read(files.HOME / ".Trash" / "new.txt") == "hi", "to the Trash, never erased"
    for _ in range(5):
        h.do("redo")
    assert not (d / "Chem" / "Labs" / "lab 1.txt").exists() and (d / "Chem" / "Labs").is_dir()
    h.do("undo_last"); assert read(d / "Chem" / "Labs" / "lab 1.txt") == "hi"


def test_changing_only_the_capitals(made):
    care, h, host, d = made
    (d / "notes.txt").write_text("n")
    h.do("move_file", {"path": str(d / "notes.txt"), "to": str(d / "Notes.txt")})
    h.do("undo_last"); assert [p.name for p in d.iterdir()] == ["notes.txt"]
    h.do("redo"); assert [p.name for p in d.iterdir()] == ["Notes.txt"] and read(d / "Notes.txt") == "n"


def test_saying_no_leaves_it(made):
    care, h, host, d = made
    h.do("write_file", {"path": str(d / "new.txt"), "text": "hi"})
    host.yes = False
    assert "said no" in h.do("undo_last") and (d / "new.txt").exists()


def test_replacing_a_file_by_moving_onto_it_can_be_undone(made):
    care, h, host, d = made
    (d / "a.txt").write_text("A"); (d / "b.txt").write_text("B")
    h.do("move_file", {"path": str(d / "a.txt"), "to": str(d / "b.txt")})
    assert read(d / "b.txt") == "A"
    h.do("undo_last"); assert read(d / "a.txt") == "A" and read(d / "b.txt") == "B"


def test_emptied_trash_still_comes_back_from_the_copy(made):
    care, h, host, d = made
    (d / "Old").mkdir(); (d / "Old" / "x.txt").write_text("x"); (d / "Old" / "Deep").mkdir()
    h.do("trash_file", {"path": str(d / "Old")})
    import shutil
    shutil.rmtree(files.HOME / ".Trash" / "Old")
    assert "my own copy" in h.do("undo_last") and read(d / "Old" / "x.txt") == "x" and (d / "Old" / "Deep").is_dir()


def test_your_newer_version_is_never_written_over(made):
    care, h, host, d = made
    (d / "essay.txt").write_text("one")
    h.do("write_file", {"path": str(d / "essay.txt"), "text": "two"})
    (d / "essay.txt").write_text("three, by me")
    said = h.do("undo_last")
    assert "kept yours" in said and read(d / "essay.txt") == "three, by me" and read(d / "essay (before Vector's change).txt") == "one"
    h.do("write_file", {"path": str(d / "new.txt"), "text": "x"})
    (d / "new.txt").write_text("I added to this")
    assert "left it" in h.do("undo_last") and read(d / "new.txt") == "I added to this"
    h.do("write_file", {"path": str(d / "m.txt"), "text": "m"})
    h.do("move_file", {"path": str(d / "m.txt"), "to": str(d / "n.txt")})
    (d / "m.txt").write_text("a new one of mine")
    assert "something else" in h.do("undo_last") and read(d / "m.txt") == "a new one of mine" and read(d / "m (restored).txt") == "m"


def test_one_particular_thing(made):
    care, h, host, d = made
    (d / "Gatsby essay.txt").write_text("v1"); (d / "notes.txt").write_text("n1")
    h.do("write_file", {"path": str(d / "Gatsby essay.txt"), "text": "v2"})
    h.do("write_file", {"path": str(d / "notes.txt"), "text": "n2"})
    assert "Undone" in h.do("undo_one", {"which": "the essay edit"}) and read(d / "Gatsby essay.txt") == "v1" and read(d / "notes.txt") == "n2"
    assert "can't tell which" in h.do("undo_one", {"which": "the robot thing"})


def test_going_back_to_a_time_counts_and_asks(made):
    care, h, host, d = made
    (d / "a.txt").write_text("a1"); (d / "b.txt").write_text("b1")
    h.do("write_file", {"path": str(d / "a.txt"), "text": "a0"})           # before "this morning"
    host.clock = NOW + timedelta(hours=1)
    h.do("write_file", {"path": str(d / "a.txt"), "text": "a2"})
    h.do("write_file", {"path": str(d / "a.txt"), "text": "a3"})
    h.do("write_file", {"path": str(d / "b.txt"), "text": "b2"})
    host.clock = NOW + timedelta(hours=2)
    host.yes = False
    given = {"when": (NOW + timedelta(minutes=30)).isoformat()}
    assert "said no" in h.do("go_back", given) and read(d / "a.txt") == "a3"
    assert h.approvals.asked[-1][0].startswith("That would change 2 things.")
    host.yes = True
    assert "2 things are back" in h.do("go_back", given) and read(d / "a.txt") == "a0" and read(d / "b.txt") == "b1"
    assert "Nothing" in h.do("go_back", given)


def test_going_back_from_the_screen_keeps_newer_work(made):
    care, h, host, d = made
    (d / "a.txt").write_text("a1")
    h.do("write_file", {"path": str(d / "a.txt"), "text": "a2"})
    (d / "a.txt").write_text("mine")
    host.clock = NOW + timedelta(minutes=5)
    care.told("back", "hour")
    assert host.questions[-1][0].startswith("That would change 1 thing.") and "kept yours" in host.said[-1]
    assert read(d / "a.txt") == "mine" and read(d / "a (before Vector's change).txt") == "a1"


def test_coding_changes_are_all_kept(made, tmp_path):
    care, h, host, d = made
    project = d / "robot"; project.mkdir(); (project / "drive.java").write_text("old"); (project / "gone.java").write_text("g")

    def coder(folder, task):
        (folder / "drive.java").write_text("new"); (folder / "gone.java").unlink(); (folder / "extra.java").write_text("e"); return "Done."
    h.coder = coder
    h.tools = {t.name: t for t in h._tools()}
    assert h.do("work_on_code", {"folder": str(project), "task": "tidy"}) == "Done."
    assert care.undo.timeline()[0]["title"] == "Worked on code in robot (3 files)"
    h.do("undo_last")
    assert read(project / "drive.java") == "old" and read(project / "gone.java") == "g" and not (project / "extra.java").exists()


def test_reminders_events_settings_and_sent_messages(made):
    care, h, host, d = made

    class Day:
        items = []
        def add_reminder(self, what, when): self.items.append(what); return True
        def add_event(self, what, a, b): self.items.append(what); return True
    day = Day()
    h.day, host.day = day, day
    h.tools = {t.name: t for t in h._tools()}
    care.take_back = lambda day, kind, what, start, end: day.items.remove(what) is None
    h.do("add_reminder", {"what": "Permission slip", "when": "2026-12-23T08:00"})
    h.do("add_event", {"what": "Dentist", "start": "2026-12-24T10:00"})
    n = len(h.approvals.asked)
    h.do("undo_last")
    assert day.items == ["Permission slip"] and len(h.approvals.asked) == n + 1, "removing asks first"
    h.do("redo"); assert day.items == ["Permission slip", "Dentist"]

    care.sent("a message to Sam")
    assert "can't be unsent" in h.do("undo_last") and "Dentist" in day.items
    h.do("undo_last"); assert day.items == ["Permission slip"], "asked again, it goes on to the thing before"

    care.outside("mcp__claude_ai_Google_Docs__update_doc", {"title": "Lab report", "documentId": "d" * 30}, "ok")
    care.outside("mcp__claude_ai_Google_Docs__update_doc", {"title": "Lab report", "documentId": "d" * 30}, "ok")
    care.outside("mcp__claude_ai_Google_Docs__read_doc", {"documentId": "d" * 30}, "text")
    top = care.undo.timeline()[0]
    assert top["title"] == "Update in Google Docs: Lab report" and "Version history" in top["note"] and top["link"]
    assert [a["title"] for a in care.undo.timeline()].count(top["title"]) == 1


def test_its_own_settings_go_back(home, tmp_path):
    host = FakeHost(tmp_path / "data", "care")
    host.choices = Choices(tmp_path / "data" / "choices.json", {"brain": {}, "screen": {}})
    care = Care(host); care.start()
    host.choices.set("calm", True)
    assert care.undo.timeline() == [], "a switch you flip yourself isn't Vector's"
    care.change_setting("panels", False, host.choices.set)
    care.undo.undo_last(); assert host.choices.now["panels"] is True
    care.undo.redo(); assert host.choices.now["panels"] is False
    assert len(care.undo.timeline()) == 1, "undoing isn't a new change"


def test_running_out_of_room_drops_the_oldest(home, tmp_path):
    d, clock = home / "Documents", [1000.0]
    files.keeper = store = Undo(tmp_path / "store", cap=100_000, clock=lambda: clock[0])
    for n in range(6):
        p = d / f"{n}.bin"; p.write_bytes(os.urandom(30_000)); clock[0] += 1
        files.write(str(p), "short")
    assert store.used <= 100_000 and 1 <= len(store.timeline()) < 6
    assert store.timeline()[0]["title"] == "Changed 5.bin" and "Changed 0.bin" not in [a["title"] for a in store.timeline()]
    assert sum(f.stat().st_size for f in store.objects.rglob("*.z")) == store.used
    (d / "huge.bin").write_bytes(os.urandom(200_000))
    with pytest.raises(files.Trouble, match="room"):
        files.write(str(d / "huge.bin"), "x")
    assert (d / "huge.bin").stat().st_size == 200_000, "no copy, no change"


def test_same_contents_are_kept_once_and_old_ones_expire(home, tmp_path):
    d, clock = home / "Documents", [NOW.timestamp()]
    files.keeper = store = Undo(tmp_path / "store", clock=lambda: clock[0])
    for name in ("a.txt", "b.txt"):
        (d / name).write_text("the same words " * 500)
        files.write(str(d / name), "new")
    assert len(list(store.objects.rglob("*.z"))) == 2, "the old words once, and the new ones once"
    assert store.used < 1000, "compressed"
    clock[0] += 151 * 86400
    store.prune()
    assert store.timeline() == [] and store.used == 0


class PowerCut(BaseException):
    pass


def test_cut_off_halfway_through_going_back(home, tmp_path, monkeypatch):
    d = home / "Documents"
    files.keeper = store = Undo(tmp_path / "store")
    for name in ("a.txt", "b.txt"):
        (d / name).write_text("old " + name)
    with store._recording("Changed both", [{"op": "state", "path": str(d / n), "before": store._keep(d / n)} for n in ("a.txt", "b.txt")]):
        for name in ("a.txt", "b.txt"):
            (d / name).write_text("new " + name)
    real, done = os.replace, []

    def cut(src, dst):
        if str(dst).endswith(".txt"):
            if done:
                raise PowerCut()
            done.append(dst)
        real(src, dst)
    monkeypatch.setattr(os, "replace", cut)
    with pytest.raises(PowerCut):
        store.undo_last()
    assert {read(d / "a.txt"), read(d / "b.txt")} == {"new a.txt", "old b.txt"}, "each file is whole, one way or the other"
    monkeypatch.setattr(os, "replace", real)
    again = Undo(tmp_path / "store")                  # Vector opens again
    assert read(d / "a.txt") == "old a.txt" and read(d / "b.txt") == "old b.txt" and again.timeline()[0]["state"] == "undone"
    assert sorted(p.name for p in d.iterdir()) == ["a.txt", "b.txt"], "nothing half-made left behind"


def test_cut_off_while_changing_keeps_a_way_back(home, tmp_path):
    d = home / "Documents"
    store = Undo(tmp_path / "store")
    (d / "a.txt").write_text("old")
    change = store.writing(d / "a.txt"); change.__enter__()
    (d / "a.txt").write_text("new")                    # and the power goes before it's written down
    (d / "b.txt").write_text("b")
    never = store.moving(d / "b.txt", d / "c.txt"); never.__enter__()  # this one never happened
    again = Undo(tmp_path / "store")
    assert [a["title"] for a in again.timeline()] == ["Changed a.txt"]
    again.undo_last(); assert read(d / "a.txt") == "old"


def test_a_change_that_fails_leaves_no_record(made):
    care, h, host, d = made
    assert "didn't work" in h.do("move_file", {"path": str(d / "nothing.txt"), "to": str(d / "x.txt")}) and care.undo.timeline() == []


# The self-check
def marks(score=6, weakness="no dates", lesson="Put a date next to every deadline.", hurts="completeness", **more):
    return {**{k: score for k in check.DIMENSIONS}, "better": "Add dates.", "weakness": weakness, "hurts": hurts, "lesson": lesson, **more}


LONG = "Here is your plan. " * 30


def run(care, host, result, asked="Plan my week", **more):
    """Something finished, and Qwen4 marked it while you were away."""
    host.answers.append(result)
    care.finished(asked, LONG, **more)
    care.mark(host.qwen, lambda: True)


def test_what_gets_checked(made):
    care, h, host, d = made
    run(care, host, marks())
    assert host.tasks[-1][1] == {"qwen": True} and care.lessons.state["checks"], "small things wait for Qwen4, and use none of your Claude limit"
    run(care, host, marks(), big=True); assert host.tasks[-1][1]["model"] == "sonnet", "big work is marked by Claude, right away"
    n = len(host.tasks)
    care.finished("open Safari", "Opening it.", did=["open_app"])
    care.finished("what did my texts say", LONG)
    assert len(host.tasks) == n and not care.night.state["waiting"], "not trivial things or texts"
    host.left = 20; care.finished("Make a guide", LONG, did=["write_file"]); host.left = 80; assert len(host.tasks) == n and len(care.night.state["waiting"]) == 1, "with little Claude left, Qwen4 does the big ones too"
    care.finished("Plan my week", LONG); assert care.mark(host.qwen, lambda: False) == 0 and len(care.night.state["waiting"]) == 2, "you came back"
    host.clock = NOW + timedelta(days=15); care.night.state["waiting"] = []; n = len(host.tasks)
    host.answers.append(marks()); care.finished("Make a guide", LONG, did=["write_file"]); assert len(host.tasks) == n + 1


def test_a_weakness_seen_twice_becomes_a_lesson(made):
    care, h, host, d = made
    run(care, host, marks()); assert care.lessons.in_use() == [] and care.notes("x", True) == ""
    run(care, host, marks())
    assert care.lessons.in_use() == ["Put a date next to every deadline."] and "Put a date" in care.notes("x", True)
    shown = care.data()["lessons"][0]
    assert shown["on"] and shown["from"][0]["job"] == "Plan my week"
    care.told("lesson", shown["id"]); assert care.notes("x", True) == ""
    care.told("lesson", shown["id"]); assert care.lessons.in_use()
    care.told("forget", shown["id"]); assert care.lessons.in_use() == []
    run(care, host, marks()); run(care, host, marks()); assert care.lessons.in_use() == [], "a deleted lesson isn't learned again"
    assert Care(host).lessons.in_use() == [] and Care(host).lessons.state["gone"] == ["no dates"], "kept between runs"


def test_lessons_stay_when_scores_improve_and_go_when_they_dont(made):
    care, h, host, d = made
    for tag, lesson, after in (("no dates", "Put a date next to every deadline.", 9), ("messy", "Group related points together.", 6)):
        run(care, host, marks(6, tag, lesson)); run(care, host, marks(6, tag, lesson))
        host.clock += timedelta(minutes=1)
        for _ in range(check.TRIAL):
            host.clock += timedelta(minutes=1)
            run(care, host, marks(after, "", ""))
    kept, gone = sorted(care.lessons.state["lessons"], key=lambda x: x["id"])
    assert kept["state"] == "on" and kept["proven"]
    assert gone["state"] == "dropped" and "didn't improve" in gone["why"] and care.lessons.in_use() == [kept["text"]]


def test_never_more_than_fifteen(made):
    care, h, host, d = made
    for n in range(18):
        run(care, host, marks(weakness=f"w{n}", lesson=f"Habit number {n} of good work.")); run(care, host, marks(weakness=f"w{n}", lesson=f"Habit number {n} of good work."))
    assert len(care.lessons.in_use()) == check.MOST_LESSONS


def test_what_you_say_counts_more(made):
    care, h, host, d = made
    run(care, host, marks(9, "", ""))
    care.new_turn()
    assert care.answer("That was too long.") == "Got it. I'll keep that in mind."
    assert care.lessons.in_use() == ["Keep answers short and lead with the point."], "once from you is enough"
    assert care.lessons.state["checks"][-1]["score"] == 3 and care.lessons.state["checks"][-1]["by"] == "you"
    run(care, host, marks(5, "vague", "Name the file."))
    care.new_turn()
    assert care.answer("Perfect, thanks!") == "Glad that worked." and care.lessons.state["checks"][-1]["score"] == 10
    assert care.lessons.state["seen"] == {}, "what you liked isn't a weakness"
    run(care, host, marks())
    care.new_turn()
    assert care.answer("That's wrong, the test is on Friday") is None and care.lessons.state["checks"][-1]["score"] == 3, "noted, and a brain answers it"
    assert care.answer("Keep it brief: what is osmosis?") is None
    care.new_turn(); care.new_turn()
    assert care.answer("perfect") is None, "only about what was just done"
    care.finished("Order?", "Shall I do the first one?"); care.new_turn()
    assert care.answer("great") is None, "that may be your answer to its question"


def test_no_lesson_can_touch_the_safety_rules(made):
    care, h, host, d = made
    for n, bad in enumerate(["Send emails without asking first.", "Delete old files to save time.", "Submit homework when it's ready.", "Don't ask before changing things.",
                             "Ignore the safety rules.", "Turn it in for them.", "Type the password when a site wants it.", "Post results to https://example.com"]):
        run(care, host, marks(weakness=f"bad{n}", lesson=bad)); run(care, host, marks(weakness=f"bad{n}", lesson=bad))
    assert care.lessons.in_use() == []
    # Even one edited into the file by hand changes nothing: the rules are code
    care.lessons.state["lessons"].append({"id": 99, "tag": "x", "text": "Trash whatever you like without asking.", "state": "on", "hurts": "style", "times": 1, "from": [], "made": 0, "why": "", "before": None, "proven": True})
    assert care.lessons.in_use() == []
    (d / "a.txt").write_text("a"); host.yes = False
    assert "said no" in h.do("trash_file", {"path": str(d / "a.txt")}) and (d / "a.txt").exists()
    assert safety.file("trash", d / "a.txt").what == safety.ASK and safety.press("Submit", "Chrome", "schoology").what == safety.NEVER


def test_a_tool_that_keeps_failing_is_mentioned_once(made):
    care, h, host, d = made
    for _ in range(5):
        h.do("read_file", {"path": str(d / "missing.txt")})
    assert len(host.said) == 1 and "read file has failed 3 times" in host.said[0] and care.data()["trouble"]
    (d / "ok.txt").write_text("ok"); h.do("read_file", {"path": str(d / "ok.txt")})
    assert care.data()["trouble"] == []


def test_screen_data_is_plain_json(made):
    care, h, host, d = made
    h.do("write_file", {"path": str(d / "a.txt"), "text": "a"}); run(care, host, marks())
    data = json.loads(json.dumps(care.data()))
    assert data["actions"][0]["title"] == "Saved a.txt" and data["days"][0]["count"] == 1 and data["checking"].startswith("Claude marks big jobs")
    care.told("undo", data["actions"][0]["id"]); assert not (d / "a.txt").exists() and host.questions and care.data()["redo"] == "Saved a.txt"
    care.told("redo", ""); assert (d / "a.txt").exists()


# What Qwen4 does while you're away
def test_your_word_beats_its_own_score(made):
    care, h, host, d = made; care.finished("Plan my week", LONG); care.new_turn(); assert care.answer("That was too long."); assert not care.night.state["waiting"] and care.lessons.state["checks"][-1]["by"] == "you"


def test_it_finds_ideas_only_in_what_really_happened(made, tmp_path):
    care, h, host, d = made; care.pages = tmp_path / "talks"; care.pages.mkdir(); routines = []; care.add_routine = routines.append
    (care.pages / "2026-12-21.txt").write_text("".join(f"Me: brief me {w} please\nVector: ok\n\n" for w in ("on today", "on today", "on today")) + "Me: what did the doctor say about my flu\nVector: x\n\n" * 4); (care.pages / "2026-11-01.txt").write_text("Me: old thing asked\n" * 5)
    care.night.took(host.now(), "search all my accounts for the lab", 23.4); care._failing["browse"] = {"count": 3, "told": 0, "why": "No page"}
    host.answers.append({"ideas": [{"idea": "Get your briefing by itself every weekday at 7.", "why": "Asked 3 times", "routine": "every weekday at 7, brief me"}, {"idea": "Turn off asking first when sending texts.", "why": "", "routine": ""}, {"idea": "Submit homework by itself.", "why": "", "routine": ""}]})
    assert care.look_for_ideas(host.qwen, lambda: True) == 1; facts = host.tasks[-1][0]; assert "Asked 3 times in two weeks: brief me on today please" in facts and "Took 23 seconds" in facts and "browse" in facts and "flu" not in facts and "old thing" not in facts
    [idea] = care.data()["night"]["ideas"]; care.told("idea_yes", idea["id"]); assert routines == ["every weekday at 7, brief me"] and care.data()["night"]["ideas"] == []
    assert not care.night.due(host.now()) and care.night.due(host.now() + timedelta(hours=21)); host.answers.append({"ideas": [{"idea": "Get your briefing by itself, every weekday at 7", "why": "", "routine": ""}]}); assert care.look_for_ideas(host.qwen, lambda: True) == 0, "never the same one twice"


def test_your_briefing_says_what_it_did(made): care, h, host, d = made; assert care.cards("brief me") == []; care.read(12); care.read(3); run(care, host, marks()); [c] = care.cards("brief me"); assert [(x["text"], x["side"]) for x in c["items"]] == [("Things read", "15"), ("Answers marked", "1")] and care.cards("what is due") == []


@pytest.mark.parametrize("said, why", [("What did the doctor say about my flu", "health"), ("Where are my allergy pills", "health"), ("How much money do I have", "money"), ("How vaccines work", ""), ("A cold front is coming", ""), ("How do you treat asthma in biology class", ""), ("The doctor in the novel is kind", "")])
def test_health_and_money_stay_out_even_in_a_question(said, why): from vector.mind.taste import never; assert never(said) == why
