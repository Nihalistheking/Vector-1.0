"""Cutting in while Vector talks. No models, no microphone and no speakers: the voices are shaped noise."""
import types

import numpy as np
import pytest

from tests.test_session import talk, until, v  # noqa: F401
from vector.ears.echo import FRAME, Echo, offset
from vector.ears.interrupt import CUT_IN, OWN, STOP
from vector.ears.wake import Wake
from vector.voice.played import Clock, Played
from vector.voice.player import Player

START = 5000.0


def voice(seconds, rate, seed, loud=.1):
    """Noise that comes and goes like syllables, with nothing above 4 kHz."""
    rng, n = np.random.default_rng(seed), int(seconds * rate)
    pitch = np.fft.rfft(rng.standard_normal(n)); pitch[np.fft.rfftfreq(n, 1 / rate) > 4000] = 0
    sound = np.fft.irfft(pitch, n) * np.clip(np.sin(np.arange(n) / rate * 9) + .5, 0, 1)
    return (sound * loud / np.sqrt(np.mean(sound ** 2))).astype(np.float32)


def in_the_room(sound24, late=.012, seed=3):
    """What the microphone hears of it: later, filtered, and with an echo."""
    n = len(sound24) * 2 // 3
    sound = np.interp(np.arange(n) * 1.5, np.arange(len(sound24)), sound24)
    rng, t = np.random.default_rng(seed), np.arange(3200) / 16000
    room = .15 * rng.standard_normal(3200) * np.exp(-25 * t); room[0] = 1
    heard = np.convolve(sound, room)[:n] * .5
    return np.concatenate((np.zeros(int(late * 16000)), heard))[:n].astype(np.float32)


def times(when): return types.SimpleNamespace(currentTime=when, outputBufferDacTime=when)


class Ears:
    """Says whatever it's told to for your sound, and for a check of what Vector itself was saying."""
    def __init__(self, played):
        self.you, self.own, self.asked, self.its_sound, look = "", "It's nine thirty.", 0, None, played.at
        def at(*asked): self.its_sound = look(*asked); return self.its_sound
        played.at = at
    def transcribe(self, sound): self.asked += 1; return self.own if sound is self.its_sound else self.you


class Loud:
    """Stands in for the speech detector."""
    calls = 0
    def reset(self): pass
    def __call__(self, frame): self.calls += 1; return float(np.sqrt(np.mean(frame ** 2)) > .02)


class Stage:
    """Vector talking through a player that never touches the speakers, with a microphone made of arrays."""
    def __init__(self):
        self.state, self.events, self.player = "speaking", [], Player()
        self.ears = Ears(self.player.played)
        self.quietly = None  # what plays in your headphones, so the microphone never hears it
        self.player.play = lambda sound, *_: setattr(self, "quietly", sound)
        self.wake = Wake(self.ears, self.woke, lambda sound: self.events.append("asked"), busy=lambda: self.state in ("speaking", "key"),
                         speaking=lambda: self.state == "speaking", stopped=self.stopped, player=self.player)
        self.wake._talking = self.loud = Loud()
        self.at = 0

    def woke(self): self.events.append("woke"); self.state = "listening"
    def stopped(self): self.events.append("stopped"); self.state = "stopped"

    def run(self, seconds, says=None, you=None, at=1.5, before=None):
        """`says` is Vector's sound, and `you` is yours, starting `at`."""
        mic = np.zeros(int(seconds * 16000) // FRAME * FRAME, dtype=np.float32)
        if says is not None:
            heard = in_the_room(says)[:len(mic)]; mic[:len(heard)] += heard
        if you is not None:
            i = int(at * 16000); mic[i:i + len(you)] += you[:len(mic) - i]
        mic += np.random.default_rng(1).standard_normal(len(mic)).astype(np.float32) * .0005
        out = np.zeros(len(mic) * 3 // 2 + FRAME, dtype=np.float32)  # what comes out of the speakers, at their own rate
        if (plays := says if says is not None else self.quietly) is not None:
            out[:min(len(plays), len(out))] = plays[:len(out)]
        for i in range(0, len(mic), FRAME):
            when = START + (self.at + i) / 16000
            self.player.played.add(out[i * 3 // 2:(i + FRAME) * 3 // 2], when)
            if before: before(i / 16000)
            self.wake.feed(mic[i:i + FRAME], when)
        self.at += len(mic)
        return self.events


@pytest.fixture
def stage(): return Stage()


# The words
@pytest.mark.parametrize("said", ["Stop.", "stop", "Stop!", "Vector, stop.", "Victor stop", "Hey Vector, stop talking.", "Okay, stop.", "Stop, stop, stop.", "It's nine. Stop.", "Please stop it."])
def test_these_stop_it(said): assert STOP.search(said)

@pytest.mark.parametrize("said", ["I'll stop by the store.", "Stop by the shop.", "The bus stop.", "Stopped.", "Don't stop.", "The top one is the best.", "Nonstop.", ""])
def test_these_dont(said): assert not STOP.search(said)

@pytest.mark.parametrize("said, called", [("Vector.", True), ("Hey Vector, what's next?", True), ("Vector, what about Friday?", True), ("Oh no. Vector, wait.", True),
                                          ("The vector is long.", False), ("My doctor said so.", False), ("Vectorise it.", False), ("K Vector.", True), ("Say Victor", True), ("The vector.", False), ("A vector has length.", False)])
def test_its_name(said, called): assert bool(CUT_IN.search(said)) is called

@pytest.mark.parametrize("said", ["the bus stop is here", "It stopped raining", "add the vectors", "Victor texted", "your doctor's appointment", "factor it", "top of the list", "the director", "one more step"])
def test_vectors_own_words_that_sound_like_it(said): assert OWN.search(said)

def test_most_of_what_it_says_sounds_nothing_like_it():
    assert not OWN.search("It's nine thirty, and your next class is chemistry. Your mother will pick you up after history.")


# What was played, and taking it out
def test_it_knows_what_was_playing_when():
    played, tone = Played(), np.sin(np.arange(24000) / 24000 * 2 * np.pi * 440).astype(np.float32)
    rng = np.random.default_rng(0)
    for i in range(0, 24000, 480): played.add(tone[i:i + 480], START + i / 24000 + rng.normal() * 1e-5)
    got = played.at(START + .5, 1600)
    assert np.abs(got - np.sin((.5 + np.arange(1600) / 16000) * 2 * np.pi * 440)).max() < .03
    assert not played.at(START + 1.5, 512).any() and not played.at(START - 1, 512).any()
    assert played.within(START + 1.2, .7) and not played.within(START + 2, .7)
    played.add(tone[:480], START + 1.5)  # it was quiet for half a second
    assert np.abs(played.at(START + 1.1, 1600)).max() < .01 and np.abs(played.at(START + 1.505, 160)).max() > .5

def test_shaky_times_are_smoothed_and_gaps_are_kept():
    clock, rng = Clock(16000), np.random.default_rng(0)
    got = [clock(START + i * .032 + rng.normal() * 1e-4, 512) for i in range(300)]
    assert np.abs(np.diff(got)[100:] - .032).max() < 5e-6
    assert clock(START + 20, 512) == START + 20

def test_its_own_voice_is_taken_out_and_yours_isnt():
    says, you = voice(8, 24000, 1), voice(1, 16000, 2, .05)
    heard = in_the_room(says); mixed = heard.copy(); mixed[6 * 16000:7 * 16000] += you
    played = Played(10)
    for i in range(0, len(says), 480): played.add(says[i:i + 480], START + i / 24000)
    echo = Echo()
    left = np.concatenate([echo(mixed[i:i + FRAME], played.at(START + i / 16000 + .02, FRAME)) for i in range(0, len(mixed) - FRAME, FRAME)])[FRAME:]
    power = lambda x: 10 * np.log10(np.mean(x ** 2))
    assert power(left[4 * 16000:6 * 16000 - FRAME]) < power(heard[4 * 16000:6 * 16000]) - 25
    assert np.corrcoef(left[6 * 16000:7 * 16000 - FRAME], you[:16000 - FRAME])[0, 1] > .8

def test_speakers_that_are_a_long_way_behind():
    says = voice(3, 16000, 4)
    behind, sure = offset(in_the_room(np.repeat(says, 3)[::2], 0)[8000:40000] + 1e-4, says)
    assert abs(behind - 8000) < 5 and sure > 9


# Cutting in
def test_stop(stage):
    stage.ears.you = "Stop."
    assert stage.run(4, voice(4, 24000, 1), voice(.4, 16000, 2), at=2.5) == ["stopped"]

def test_its_name_then_a_question(stage):
    stage.ears.you = "Vector, what about Friday?"
    assert stage.run(6, voice(4, 24000, 1), voice(1.4, 16000, 2), at=2.5) == ["woke", "asked"]

def test_its_name_then_stop(stage):
    stage.ears.you = "Vector, stop."
    stage.run(6, voice(4, 24000, 1), voice(1.2, 16000, 2), at=2.5)
    assert stage.events[-1] == "stopped" and "asked" not in stage.events

def test_anything_else_is_ignored(stage):
    stage.ears.you = "What's for dinner?"
    assert stage.run(5, voice(5, 24000, 1), voice(1.4, 16000, 2), at=2.5) == [] and stage.ears.asked
    assert stage.state == "speaking"

def test_its_own_words_never_count(stage):
    stage.ears.you, stage.ears.own = "Stop.", "the bus stop is on Main"
    assert stage.run(4, voice(4, 24000, 1), voice(.4, 16000, 2), at=2.5) == [] and stage.ears.asked >= 2

def test_its_own_voice_is_rarely_even_checked(stage):
    stage.ears.you = "Stop."
    stage.run(4, voice(4, 24000, 1)); stage.ears.asked = 0; stage.events.clear(); stage.state = "speaking"
    assert stage.run(6, voice(6, 24000, 5)) == [] and stage.ears.asked == 0

def test_with_headphones_there_is_nothing_to_take_out(stage):
    stage.ears.you = "Stop."; says = voice(4, 24000, 1); stage.player.play(says)
    assert stage.run(4, None, voice(.4, 16000, 2), at=2.5) == ["stopped"]

def test_holding_the_key_is_left_alone(stage):
    stage.state, stage.ears.you = "key", "Stop."
    assert stage.run(3, voice(3, 24000, 1), voice(.4, 16000, 2)) == [] and not stage.ears.asked and not stage.loud.calls

def test_hey_vector_still_works_when_its_quiet(stage):
    stage.state, stage.ears.you = "idle", "Hey Vector, what's next?"
    stage.wake._over.clean = lambda *_: pytest.fail("nothing is playing") if stage.wake._over._played.within(START + stage.at / 16000, .7) else _[0]
    assert stage.run(4, None, voice(1.4, 16000, 2)) == ["woke", "asked"]

def test_no_work_is_done_while_its_silent(stage):
    stage.state = "idle"; stage.wake._over._echo.__class__ = type("Never", (Echo,), {"__call__": lambda *_: pytest.fail("nothing to take out")})
    assert stage.run(3) == []

def test_if_it_fails_vector_carries_on(stage):
    def broken(_): raise RuntimeError("no hearing")
    stage.ears.transcribe = broken
    assert stage.run(4, voice(4, 24000, 1), voice(.4, 16000, 2), at=2.5) == [] and stage.state == "speaking"
    stage.state, stage.ears.transcribe = "idle", lambda _: "Hey Vector, hello"
    assert stage.run(4, None, voice(1.4, 16000, 2)) == ["woke", "asked"], "and its name still works afterwards"
    stage.state, stage.ears.transcribe = "speaking", lambda sound: "Stop." if sound is not stage.ears.its_sound else ""; stage.events.clear()
    assert stage.run(4, voice(4, 24000, 1), voice(.4, 16000, 2), at=2.5) == ["stopped"], "and so does cutting in on the next answer"

def test_a_wake_without_a_player_works_as_before(stage):
    stage.wake._over = None; stage.ears.you = "Stop."
    assert stage.run(4, voice(4, 24000, 1), voice(.4, 16000, 2), at=2.5) == [] and not stage.ears.asked


# What the conversation does about it
def test_a_question_said_over_it_is_answered_next(v):
    v.s.ask("time?"); until(lambda: v.s.state == "speaking"); first = v.s.last_turn
    v.ears.text = "Vector, what about Friday?"; v.s.woke(); until(lambda: v.s.state == "listening")
    assert first.cancel.is_set() and v.player.silenced
    v.player.auto = True; v.s.heard_request(np.ones(16000, dtype=np.float32)); until(lambda: v.s.state == "idle" and len(v.brains.seen) == 2)
    assert v.brains.seen[-1][-1]["content"].endswith("What about Friday?") and any("interrupted" in m["content"] for m in v.s.history)

def test_answering_over_the_question_itself_quietens_it(v):
    v.s.ask("time?"); until(lambda: v.s.state == "speaking"); v.s.approvals = types.SimpleNamespace(waiting=True, answer=lambda yes: None); turn, before = v.s.last_turn, v.player.silenced
    v.states.clear(); v.s.woke(); until(lambda: "listening" in v.states)
    assert v.player.silenced > before and not turn.cancel.is_set()

def test_stop_forgets_that_it_was_listening(v):
    v.s.woke(); until(lambda: v.s.woken); v.s.stop(); until(lambda: v.s.state == "stopped")
    assert not v.s.woken
