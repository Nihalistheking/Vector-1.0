"""Which pop-ups come up for what you say, what Claude may put on one, and following the Mac's speakers."""
import json
from datetime import date, datetime, timedelta

import numpy as np
import pytest

from vector.core.text import strip_working, without, without_working
from vector.hands.school import Course, Work
from vector.hands.timers import Timers
from vector.hud import cards
from vector.voice.kokoro import louder
from vector.voice.speakers import Sound, Speakers

NOW = datetime(2026, 12, 22, 16, 18)
ev = lambda what, start, hours=1, **more: {"what": what, "start": start, "end": start + timedelta(hours=hours), "all_day": False, "where": "", "kind": "event", **more}


def test_your_day_counts_down_to_what_is_next():
    items = [ev("Robotics practice", NOW.replace(hour=17, minute=0), where="Room 12\n1 Main St"), ev("Piano", NOW.replace(hour=18, minute=30)), ev("Over already", NOW - timedelta(hours=3)), ev("Dentist", NOW + timedelta(days=1)), ev("Break starts", NOW.replace(hour=0, minute=0), all_day=True)]
    c = cards.day(items, NOW); assert (c["kind"], c["next"], c["when"], c["minutes"]) == ("day", "Robotics practice", "At 5 PM, Room 12", 42.0) and [(x["text"], x["side"]) for x in c["items"]] == [("Piano", "6:30 PM"), ("Dentist", "Tomorrow, 4:18 PM"), ("Break starts", "Today")]
    now = cards.day([ev("Robotics", NOW - timedelta(minutes=30))], NOW); assert now["title"] == "Happening now" and now["when"] == "Until 4:48 PM" and now["minutes"] == 0
    assert cards.day([], NOW)["big"] == "Nothing on your calendar." and cards.day(None, NOW) is None


def test_grades_show_all_of_them_or_the_one_you_named():
    chem = Course("AP Chemistry", 89.1, "B+", work=[Work("Quiz 1", "Quiz", date(2026, 12, 1), 8, 10), Work("Lab", "Lab", date(2026, 12, 9), 19, 20)]); courses = [chem, Course("English 10 Honors", 95, "A"), Course("PE", None)]
    every = cards.grades(courses, "what are my grades"); assert [i["name"] for i in every["items"]] == ["English 10 Honors", "AP Chemistry"] and not every["items"][1]["low"]
    one = cards.grades(courses, "how am I doing in chem"); assert one["title"] == "AP Chemistry" and one["corner"] == "B+ 89.1" and one["line"] and one["note"] == "Last score: Lab, 19 of 20"
    assert cards.grades(courses, "what about english")["title"] == "English 10 Honors" and cards.grades([], "grades") is None and cards.grades(None, "grades") is None


@pytest.mark.parametrize("said, about", [("What s next?", "ABOUT_TODAY"), ("am I free tonight", "ABOUT_TODAY"), ("brief me", "ABOUT_TODAY"), ("do I have anything tomorrow", "ABOUT_TODAY"), ("what's my gpa", "ABOUT_GRADES"), ("how am I doing in chem", "ABOUT_GRADES"), ("what homework is due", "ABOUT_DUE")])
def test_they_come_up_for_the_right_questions(said, about): assert getattr(cards, about).search(said)


@pytest.mark.parametrize("said", ["What's in the news today?", "why is the sky blue", "tell me a joke", "write a poem about my free will", "who won last night"])
def test_and_stay_away_from_the_rest(said): assert not any(p.search(said) for p in (cards.ABOUT_TODAY, cards.ABOUT_GRADES, cards.ABOUT_DUE))


def test_naming_someone_brings_up_what_it_knows(tmp_path):
    from vector.mind.mind import Mind
    m = Mind(tmp_path / "b"); m.learn([{"name": "Priya Shah", "kind": "person", "about": "A friend from biology.", "facts": ["Priya is making the poster with you"], "links": ["Bio poster"]}, {"name": "Bio poster", "kind": "project", "facts": ["Due Friday"]}, {"name": "Empty", "kind": "topic", "file": "~/x"}])
    c = cards.note(m, "What do you know about Priya?"); assert (c["kind"], c["title"], c["corner"], c["about"]) == ("note", "Priya Shah", "People", "A friend from biology.") and c["links"] == ["Bio poster"] and cards.note(m, "what's the plan") is None and cards.note(m, "Is it Empty?") is None


def test_claude_can_only_put_safe_things_on_a_card():
    c = lambda **k: cards.clean(json.dumps(k)); assert c(kind="steps", title="How", items=["One", {"text": "Two"}, 3])["items"] == ["One", "Two", "3"]
    s = c(kind="list", title="Sources", items=[{"text": "NASA", "url": "https://www.nasa.gov/moon"}, {"text": "Bad", "url": "javascript:alert(1)"}, {"text": "File", "url": "file:///etc/passwd"}, "Plain"])
    assert s["items"][0]["open"] == "https://www.nasa.gov/moon" and s["items"][0]["side"] == "nasa.gov" and not any("open" in x for x in s["items"][1:]) and s["items"][3]["text"] == "Plain"
    assert c(kind="chart", title="t", values=[1, 2.345, "x", True, 4], labels=["a"], line=True)["values"] == [1, 2.35, 4] and c(kind="compare", title="t", columns=["a", "b"], rows=[["1", "2"], "bad"])["rows"] == [["1", "2"]]
    assert c(kind="number", title="t", value="45", label="percent")["value"] == "45" and len(c(kind="text", title="x" * 200, big="y" * 900)["big"]) == 160
    for bad in ("not json", "[]", '{"kind": "ask", "text": "Send?"}', '{"kind": "message"}', '{"kind": "steps", "items": []}', '{"kind": "text", "title": "x"}'): assert cards.clean(bad) is None, bad
    assert "buttons" not in c(kind="text", title="t", big="hi", buttons=[{"do": "answer"}]) and c(kind="text", big="hi", id="ask")["id"] == "claude", "it can't make buttons or pretend to be one of Vector's own questions"


def test_cards_are_never_read_aloud():
    got = []; said = "".join(without(["Three steps. <ca", 'rd>{"kind": ', '"steps"}</ca', "rd> Shall we?"], "card", got=got.append)); assert said == "Three steps.  Shall we?" and got == ['{"kind": "steps"}']
    assert "".join(without_working(["<work>2+2</work>Four"])) == "Four" and strip_working('Hi <card>{"a": 1}</card>there<work>x') == "Hi there" and "".join(without(["a < b and <card is"], "card")) == "a < b and <card is" and "".join(without(["cut <card>{off"], "card", got=got.append)) == "cut " and len(got) == 1


def test_timers_know_how_long_they_were():
    t = Timers(lambda name: None); t.start(600, "pasta"); t.start(60); going = t.going(); assert [(n, l) for n, l, _ in going] == [("pasta", 600), ("1 minute timer", 60)]
    short, long = cards.timer(*going[1]), cards.timer(*going[0]); assert short["stay"] == 0 and long["stay"] > 0 and t.cancel("Pasta") == 1 and [g[0] for g in t.going()] == ["1 minute timer"] and t.cancel() == 1 and t.going() == []


def test_it_notices_when_you_couldnt_hear_it():
    say = lambda **k: Speakers(**{"name": "MacBook Pro Speakers", "volume": .5, "muted": False, "worn": False, **k})
    assert say(volume=.06).silent and say(muted=True).silent and not say().silent and not say(volume=None).silent
    c = cards.too_quiet(say(volume=.0625)); assert c["big"] == "MacBook Pro Speakers are at 6%." and c["warn"] and c["buttons"][0]["do"] == "turn_up"; assert cards.too_quiet(say(name="LG HDR", muted=True))["big"] == "LG HDR is muted."


def test_new_headphones_are_picked_up_once_they_settle(monkeypatch):
    import sounddevice as sd
    now, calls = ["speakers"], []; monkeypatch.setattr(sd, "_terminate", lambda: calls.append("end")); monkeypatch.setattr(sd, "_initialize", lambda: calls.append("begin"))
    class User: let_go = lambda self: calls.append("let go"); carry_on = lambda self: calls.append("carry on")
    s = Sound(lambda: tuple(now)); s.add(User()); assert not s.tick() and not s.changed; now[:] = ["airpods", "mic"]; assert s.changed and not s.tick(), "it waits a moment, because one plug sets off several changes"
    now.append("more"); assert not s.tick() and s.tick()
    for _ in range(100):
        if len(calls) == 4: break
        import time; time.sleep(.01)
    assert calls == ["let go", "end", "begin", "carry on"] and not s.changed and not s.tick()


def test_a_stronger_voice_never_clips():
    t = np.linspace(0, 1, 24000); quiet = (.2 * np.sin(2 * np.pi * 180 * t)).astype(np.float32); assert np.allclose(louder(quiet.copy())[200:-200], (quiet * 1.7)[200:-200], atol=1e-4) and louder(quiet.copy())[0] == 0, "turned up, with a soft start"
    loud = louder((.95 * np.sin(2 * np.pi * 180 * t)).astype(np.float32)); assert .85 < np.abs(loud).max() < .901


def test_a_sentence_says_when_its_heard_and_stops_at_once():
    import time
    from vector.voice.player import Player
    p, began = Player(), []; one = np.ones(2400, dtype=np.float32) * .1; p.play(one, lambda: began.append("one")); p.play(one, lambda: began.append("two")); time.sleep(.06); assert began == ["one"] and .05 < p.level < .2; p.wait(); assert began == ["one", "two"] and p.level == 0
    p.play(np.ones(24000, dtype=np.float32), lambda: began.append("long")); p.play(one, lambda: began.append("never")); time.sleep(.05); t = time.monotonic(); p.silence(); p.wait(); assert time.monotonic() - t < .1; time.sleep(.1); assert "never" not in began and p.level == 0
