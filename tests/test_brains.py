"""Which brain answers, what Claude is told, and what it must never see."""
import time

import pytest

from vector.brain import picker
from vector.brain.base import Brain, BrainError
from vector.brain.claude import ClaudeBrain, catch_up, describe, friendly
from vector.brain.switchboard import Switchboard
from vector.core.session import Session


class Local(Brain):
    def reply(self, messages, cancel, effort=None): yield "local"


class Cloud(Brain):
    cloud, shows_working, reason, broken = True, False, None, None
    def unavailable_reason(self): return self.reason
    def reply(self, messages, cancel, effort=None):
        if self.broken: raise BrainError(self.broken)
        yield f"cloud {effort}"


def board(active="auto"):
    here = "tests.test_brains:"
    return Switchboard({"brain": {"active": active}, "brains": {"local": {"engine": here + "Local", "label": "Qwen4 35B"},
                                                               "claude": {"engine": here + "Cloud", "label": "Claude Opus 5.6"}}}, free_gb=lambda: 20)


@pytest.mark.parametrize("said", ["Hey Vector!", "Good morning", "What's 15% of 80?", "what is 12 times 9", "What time is it?", "Thanks, that's all.",
                                  "How many feet are in a mile?", "Convert 5 miles to kilometers", "Flip a coin", "What's the capital of Peru?",
                                  "Say that again", "Tell me a joke", "How do you spell rhythm?", "What's 20 plus 5 minus 3", "Use Qwen: why is the sky blue?"])
def test_really_easy_things_stay_here(said):
    assert picker.need(said) == picker.EASY and board().pick(said).label == "Qwen4 35B"


@pytest.mark.parametrize("said, effort", [
    ("Who wrote The Great Gatsby and when?", "medium"), ("And which one makes skin cells?", "medium"), ("What happened in Congress today?", "medium"),
    ("Why is the sky blue?", "high"), ("Explain limiting reactants", "high"), ("Solve 3x plus 5 equals 20", "high"), ("Should I take AP Physics or AP Chem?", "high"),
    ("Make me a study guide for chapter nine", "max"), ("Write me an essay on the causes of World War One", "max"), ("Research the best colleges for robotics", "max"),
    ("Debug this path follower for me", "max"), ("Think hard: is this proof right?", "max")])
def test_claude_gets_a_step_more_than_it_needs(said, effort):
    pick = board().pick(said)
    assert (pick.effort, pick.label) == (effort, f"Claude Opus 5.6, {effort}") and pick.why


def test_local_steps_in_and_says_why_once():
    b = board(); b.cloud.reason = "Claude is nearly used up until 4:30 AM."
    first, second = b.pick("Why is the sky blue?"), b.pick("Why is grass green?")
    assert first.brain is b.brains["local"] and first.notice == "Claude is nearly used up until 4:30 AM. I'll use Qwen4 for now." and second.notice == ""
    b.cloud.reason = None
    assert b.pick("Why?").brain is b.cloud
    b.cloud.reason = "Claude isn't signed in."
    assert "signed in" in b.pick("Why?").notice


def test_choosing_one_brain_turns_picking_off():
    b = board("local")
    assert b.pick("Write me an essay").label == "Qwen4 35B" and b.mode == "local"
    b.switch("auto"); assert b.mode == "auto" and b.pick("Write me an essay").brain is b.cloud
    b.switch("claude"); assert b.mode == "claude" and b.pick("Hi").brain is b.cloud
    b.switch("auto"); assert b.active == "local" and b.pick("Hi").brain is b.brains["local"]


def test_claude_is_only_told_what_it_missed():
    h = [{"role": "user", "content": "[4 PM] hi"}, {"role": "assistant", "content": "Hello."}, {"role": "user", "content": "[4:01 PM] why?"}]
    assert catch_up(h, set()) == "(Said earlier in this conversation:\nUser: [4 PM] hi\nYou: Hello.\n)\n\n[4:01 PM] why?"
    assert catch_up(h, {"[4 PM] hi", "Hello."}) == "[4:01 PM] why?"


def test_claude_never_sees_private_things_or_working_notes():
    s = object.__new__(Session); s.history, s.remember, s.call_you = [], 12, ""
    s._remember("[4 PM] read my texts", "Mom says dinner at seven.", False, private=True)
    s._remember("[4:01 PM] 3 squared?", "<work>3x3</work>Nine.", False)
    b = board(); cloud, local = str(s._messages("why?", b.cloud)), str(s._messages("why?", b.brains["local"]))
    assert "dinner" not in cloud and "read my texts" not in cloud and "<work>" not in cloud and "Nine." in cloud
    assert "dinner at seven" in local and "3x3" in local


def test_your_limit_is_respected(tmp_path, monkeypatch):
    monkeypatch.setattr("vector.brain.claude.LIMITS", tmp_path / "limits.json")
    c = ClaudeBrain({"label": "Claude"}); c.signed_in = True; soon = time.time() + 3600; seen = []; c.on_limits = seen.append
    c._note_limits({"unifiedWindows": {"five_hour": {"utilization": .3, "resetsAt": soon}, "seven_day": {"utilization": .55, "resetsAt": soon + 86400}}})
    assert c.tightest()["left"] == 45 and c.unavailable_reason() is None and seen[0]["window"] == "seven_day"
    c._note_limits({"unifiedWindows": {"five_hour": {"utilization": .91, "resetsAt": soon}, "seven_day": {"utilization": .55, "resetsAt": soon + 86400}}})
    assert "nearly used up until" in c.unavailable_reason()
    assert "nearly used up" in ClaudeBrain({"label": "Claude"}).unavailable_reason(), "it remembers after a restart"
    c.limits["five_hour"]["resetsAt"] = time.time() - 1
    assert c.unavailable_reason() is None, "the window has reset"
    c.signed_in = False; assert "signed in" in c.unavailable_reason()


def test_plain_words_for_the_screen():
    assert describe("WebSearch", {"query": "FTC rules"}) == "Searching the web for “FTC rules”"
    assert describe("WebFetch", {"url": "https://www.nasa.gov/x"}) == "Reading nasa.gov"
    assert friendly("You've hit your limit") == "Claude's limit is used up for now." and "sign in" in friendly("Please run /login")


def test_its_name_is_taken_off_the_front():
    from vector.ears.wake import CALLED, without_name
    assert without_name("Hey Vector, what's next?") == "What's next?" and without_name("What's a vector?") == "What's a vector?" and without_name("Hey Vector.") == "Hey Vector."
    for said in ("Hey Vector", "OK, vector.", "Hi victor"): assert CALLED.match(said)
    for said in ("The vector points up", "Hey Victoria", "Hey, what's up", "Vector fields"): assert not CALLED.match(said)


def test_claude_covers_while_qwen_is_slow_or_asleep(monkeypatch):
    b = board(); b.cloud.signed_in = True; state = {"ready": False, "slow": False}
    monkeypatch.setattr(Local, "ready", property(lambda s: state["ready"])); monkeypatch.setattr(Local, "slow", property(lambda s: state["slow"]))
    p = b.pick("Tell me a joke"); assert p.brain is b.cloud and p.effort == "medium" and "still waking up" in p.why
    b.nap = True; assert "asleep" in b.pick("Tell me a joke").why
    state.update(ready=True, slow=True); assert "short on memory" in b.pick("Tell me a joke").why
    state["slow"] = False; assert b.pick("Tell me a joke").brain is b.brains["local"]
    state["ready"] = False; b.cloud.reason = "Claude isn't signed in."; assert b.pick("Tell me a joke").brain is b.brains["local"], "nobody else can"
    assert not b.cloud_can_cover(); b.cloud.reason = None; assert b.cloud_can_cover()


def test_offline_goes_local_and_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr("vector.brain.claude.LIMITS", tmp_path / "limits.json"); c = ClaudeBrain({"label": "Claude"}); c.signed_in = True
    def down(*a, **k): raise OSError
    monkeypatch.setattr("vector.brain.claude.socket.create_connection", down); c.look_for_internet(); time.sleep(.1); assert c.unavailable_reason() == "You're offline."
    class Up: 
        def close(self): pass
    monkeypatch.setattr("vector.brain.claude.socket.create_connection", lambda *a, **k: Up()); c.look_for_internet(); time.sleep(.1); assert c.unavailable_reason() is None
