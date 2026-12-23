import time
from threading import Event

import numpy as np
import pytest

from vector.brain.base import BrainError
from vector.brain.switchboard import Pick
from vector.core.bus import Bus
from vector.core import session
from vector.core.session import Session


class Ears:
    text = "what time is it"
    def start(self): pass
    def transcribe(self, audio): return self.text


class Voice:
    def __init__(self): self.lines = []
    def start(self): pass
    def speak(self, text): self.lines.append(text); return np.ones(10, dtype=np.float32)


class Mic:
    level, opened, audio = 0, 0, np.ones(16000, dtype=np.float32)
    def open(self): self.opened += 1
    def close(self): return self.audio


class Player:
    """Plays each line until released, so tests can interrupt in the middle."""
    level, auto = 0, False
    def __init__(self): self.free, self.silenced, self.started = Event(), 0, []
    def play(self, audio, on_start, wanted=lambda: True):
        if wanted(): self.free.clear(); on_start(); self.started.append(1)
    def wait(self): self.auto or self.free.wait(3)
    def silence(self): self.silenced += 1; self.free.set()
    def close(self): pass


class Brains:
    brains, cloud, auto, shows_working, label, nap, trusted, ready = {}, False, True, True, "Fake", False, True, True
    def after(self, pick, reason): return None
    def __init__(self): self.brain, self.pieces, self.seen, self.problem = self, ["It is noon, sir. ", "Shall I ring for lunch?"], [], None
    def pick(self, text): return Pick(self, "Fake")
    def start(self): pass
    def stop(self): pass
    def quit(self): pass
    def prepare(self, messages): self.prepared = messages
    def reply(self, messages, cancel, effort=None):
        self.seen.append(messages)
        if self.problem: raise BrainError(self.problem)
        yield from self.pieces


@pytest.fixture
def v():
    class V: pass
    v = V(); v.bus = Bus(); v.states, v.captions = [], []
    v.bus.on("state", v.states.append); v.bus.on("caption", v.captions.append)
    v.ears, v.voice, v.brains, v.mic, v.player = Ears(), Voice(), Brains(), Mic(), Player()
    v.s = Session({"keys": {"min_hold_seconds": 0.05}, "brain": {"remember_turns": 2}}, v.bus, v.ears, v.voice, v.brains, v.mic, v.player)
    v.s.load(); until(lambda: v.s.state == "idle")
    v.states.clear(); v.captions.clear(); v.voice.lines.clear()
    return v


def until(check, seconds=2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check(): return
        time.sleep(0.005)
    raise AssertionError("waited too long")


def talk(v, hold=0.08):
    v.s.talk_down(); time.sleep(hold); v.s.talk_up()


def test_a_full_turn(v):
    v.player.auto = True; talk(v)
    until(lambda: v.states[-1:] == ["idle"] and len(v.states) > 2)
    assert [s for i, s in enumerate(v.states) if i == 0 or v.states[i - 1] != s] == ["listening", "thinking", "speaking", "idle"]
    assert v.voice.lines == ["It is noon, sir.", "Shall I ring for lunch?"]
    assert v.s.history[1]["content"] == "It is noon, sir. Shall I ring for lunch?"


def test_it_remembers_but_not_forever(v):
    v.player.auto = True
    for i in range(3):
        v.s.ask(f"question {i}"); until(lambda: len(v.brains.seen) == i + 1 and v.s.state == "idle")
    assert [m["content"] for m in v.s.history if m["role"] == "user"][-1].endswith("question 2") and len(v.s.history) == 4
    assert v.brains.seen[2][1] == v.brains.seen[0][-1], "history must match what was sent, word for word"


def test_working_is_hidden_but_remembered(v):
    v.player.auto = True; v.brains.pieces = ["<work>3 squ", "ared</work>It is ", "nine, sir."]
    v.s.ask("three squared?"); until(lambda: v.voice.lines and v.s.state == "idle")
    assert v.voice.lines == ["It is nine, sir."] and "3 squared" in v.s.history[-1]["content"] and "Working it out" in v.captions
    v.brains.pieces = ["<work>lost"]; v.s.ask("again?"); until(lambda: "train of thought" in v.voice.lines[-1])


def test_it_fills_a_long_silence_once(v):
    v.player.auto = True; v.s.fill_after = 0.15; v.s._fillers = {w: np.ones(5, dtype=np.float32) for w in session.FILLERS}
    def slow(messages, cancel, effort=None): time.sleep(0.3); yield "It is noon, sir."
    v.brains.reply = slow; v.s.ask("time?"); until(lambda: v.s.history and v.s.state == "idle")
    assert [c for c in v.captions if c in session.FILLERS] == ["Let me see."] and v.captions[-1] == "It is noon, sir."
    assert v.s.history[-1]["content"] == "It is noon, sir."
    v.captions.clear(); v.brains.reply = lambda m, c, e=None: iter(["<work>3x3</work>", "It is nine, sir."]); v.s.ask("3x3?"); until(lambda: "It is nine, sir." in v.captions)
    assert v.captions.index("Let me work that out.") < v.captions.index("It is nine, sir.")
    until(lambda: v.s.state == "idle"); v.captions.clear(); v.brains.reply = lambda m, c, e=None: iter(["Right away, sir."]); v.s.ask("hi"); until(lambda: "Right away, sir." in v.captions)
    time.sleep(0.25); assert not set(v.captions) & set(session.FILLERS)


def test_talking_over_it_interrupts(v):
    talk(v); until(lambda: v.s.state == "speaking")
    v.s.talk_down(); until(lambda: v.s.state == "listening")
    assert v.player.silenced and v.s.last_turn.cancel.is_set()
    until(lambda: v.s.history); assert "interrupted" in v.s.history[-1]["content"]
    assert v.s.state == "listening"


def test_what_it_calls_you(v):
    assert "Never call the user sir" in v.brains.prepared[0]["content"]
    v.s.call_you = "boss"; assert "call the user boss" in v.s._instructions(v.brains)["content"]


def test_stop_is_immediate_while_thinking(v):
    gate = Event()
    def slow(messages, cancel, effort=None):
        while not cancel.wait(0.01): pass
        gate.set(); return; yield
    v.brains.reply = slow
    talk(v); until(lambda: v.s.state == "thinking" and v.s.last_turn)
    v.s.stop(); until(lambda: v.s.state == "stopped"); assert gate.wait(1)
    time.sleep(0.05); assert v.voice.lines == [] and v.s.state == "stopped"


def test_a_quick_tap_does_nothing(v):
    talk(v, hold=0.0); until(lambda: v.states[-1:] == ["idle"]); assert v.brains.seen == []


def test_silence_and_missing_permission(v):
    v.player.auto = True; v.ears.text = ""; talk(v); until(lambda: v.voice.lines == ["I didn't catch that."])
    until(lambda: v.s.state == "idle"); assert v.brains.seen == [] and v.s.history == []
    v.mic.audio = np.zeros(16000, dtype=np.float32); talk(v)
    until(lambda: any("microphone" in c for c in v.captions))


def test_brain_problem_is_spoken(v):
    v.player.auto = True; v.brains.problem = "I lost contact with the brain."; talk(v)
    until(lambda: v.voice.lines == ["I lost contact with the brain."]); until(lambda: v.s.state == "idle"); assert v.s.history == []


def test_commands_answer_without_a_brain(v):
    v.s.load(); until(lambda: v.s.state == session.IDLE)
    v.player.auto = True
    v.s.before = lambda text: "Panels off." if "panels" in text else None
    v.s.ask("hide the panels"); until(lambda: "Panels off." in v.voice.lines and v.s.state == session.IDLE)
    assert v.brains.seen == []
    v.s.ask("what time is it"); until(lambda: v.brains.seen)


def test_announcements_never_interrupt(v):
    v.s._ready = False
    v.s.announce("too early"); v.s.load(); until(lambda: v.s._ready and v.s.state == session.IDLE)
    v.player.auto = True
    v.s.announce("Mom says, dinner at seven?"); until(lambda: "Mom says, dinner at seven?" in v.captions and v.s.state == session.IDLE)
    assert "too early" not in v.voice.lines and v.s.history == []
    v.s.talk_down(); until(lambda: v.s.state == session.LISTENING)
    v.s.announce("not now"); time.sleep(.1)
    assert "not now" not in v.voice.lines and v.s.state == session.LISTENING


def test_typing_before_it_is_ready(v):
    v.s._ready = False
    v.s.ask("hello"); until(lambda: "Still waking up" in v.captions)
    assert v.brains.seen == []


def test_changing_your_name_is_told_to_the_brain(v):
    v.s.load(); until(lambda: v.s.state == session.IDLE)
    v.s.call("Ace"); until(lambda: "call the user Ace" in v.brains.prepared[0]["content"])
    v.s.call(""); until(lambda: "Never call the user" in v.brains.prepared[0]["content"])


def test_saying_stop_ends_the_turn_even_while_the_brain_rereads(v):
    release = Event()
    v.brains.prepare = lambda messages: release.wait(3)
    v.s.before = lambda text: v.s.stop()
    v.s.call("Ace"); v.s.ask("never mind")
    until(lambda: v.s.state == session.STOPPED)
    release.set(); time.sleep(.05)
    assert v.s.state == session.STOPPED and v.brains.seen == [] and v.voice.lines == []


def test_only_the_real_answer_counts_as_said(v):
    heard = []; v.bus.on("said", heard.append); v.player.auto = True
    v.s._fillers = {"One moment.": np.ones(3)}
    v.s.announce("Mom says, hi."); until(lambda: "Mom says, hi." in v.captions and v.s.state == session.IDLE)
    assert heard == []
    v.s.ask("time?"); until(lambda: len(heard) == 2 and v.s.state == session.IDLE)
    assert "One moment." not in heard


def test_waking_up_by_name(v):
    v.player.auto = True; v.ears.text = "Hey Vector, what time is it?"
    v.s.woke(); until(lambda: v.s.state == session.LISTENING); assert v.mic.opened == 0, "the name listener already has the sound"
    v.s.heard_request(np.ones(16000, dtype=np.float32)); until(lambda: v.brains.seen and v.s.state == session.IDLE)
    assert v.brains.seen[0][-1]["content"].endswith("What time is it?")
    v.s.woke(); until(lambda: v.s.state == session.LISTENING); v.s.gave_up(); until(lambda: v.s.state == session.IDLE)
    v.s.heard_request(np.ones(16000, dtype=np.float32)); time.sleep(.1); assert len(v.brains.seen) == 1, "too late, it had given up"


def test_answering_yes_does_not_end_the_job(v):
    from vector.hands.approvals import Approvals
    v.player.auto = True; v.s.approvals = a = Approvals(say=v.s.interject, patience=4); got = []
    def job(messages, cancel, effort=None):
        yield "Let me see.\n"
        got.append(a.ask("Send it?")); yield "Sent." if got[-1] else "Left it."
    v.brains.reply = job
    v.s.ask("email her"); until(lambda: a.waiting and "Send it?" in v.captions); v.ears.text = "Yes, go ahead."; talk(v)
    until(lambda: got == [True] and v.s.state == session.IDLE); assert v.voice.lines == ["Let me see.", "Send it?", "Sent."]
    v.s.ask("again"); until(lambda: a.waiting); v.s.ask("no"); until(lambda: got == [True, False] and v.s.state == session.IDLE); assert "Left it." in v.voice.lines
    v.s.ask("again"); until(lambda: a.waiting); v.s.stop(); until(lambda: got == [True, False, False] and v.s.state == session.STOPPED)


def test_a_timer_waits_for_a_gap_instead_of_being_lost(v):
    v.s.gap = .05; v.s.ask("long story"); until(lambda: v.s.state == "speaking"); v.s.announce("Your timer is done."); time.sleep(.2)
    assert "Your timer is done." not in v.voice.lines, "it never talks over a conversation"
    v.player.auto = True; v.player.free.set(); until(lambda: "Your timer is done." in v.voice.lines, 3)


def test_a_greeting_is_skipped_if_youre_already_talking(v):
    s = v.s; s.gap = .01; s._ready = True; s.state = "listening"; s._announce("I'm listening.", 0); s.state = "idle"; time.sleep(.06); assert "I'm listening." not in s.voice.lines
