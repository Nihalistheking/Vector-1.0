"""Qwen4's hours. No model is ever loaded."""
from threading import Event

import pytest

from vector.core.shift import Shift


@pytest.fixture
def made():
    class Brain:
        ready, log = False, []
        def start(self): self.ready = True; self.log.append("woke")
        def stop(self): self.ready = False; self.log.append("slept")
    class Now: away, free, on, always = True, 20.0, True, False
    now, brain, did = Now(), Brain(), []; brain.log = []
    s = Shift(brain, lambda: now.away, lambda messages, shape, stop: {"stopped": stop.wait(1.5)}, on=lambda: now.on, stays=lambda: now.always, room=lambda: now.free); s.LOOK = 0; return s, brain, now, did


def test_it_works_while_youre_away_then_gives_the_memory_back(made):
    s, brain, now, did = made; s.add("Reading", lambda: True, lambda ask, may: did.append((s.now, may())) or 4); s.add("Marking", lambda: False, lambda ask, may: did.append("never")); s.add("Ideas", lambda: True, lambda ask, may: 1)
    assert s.once() == 5 and did == [("Reading", True)] and brain.log == ["woke", "slept"] and s.state() == {"now": "", "awake": False}


def test_it_sleeps_when_there_is_no_room_or_nothing_to_do(made):
    s, brain, now, did = made; assert s.once() == 0 and not brain.log, "nothing to do"; s.add("Reading", lambda: True, lambda ask, may: 1)
    for name, value in (("away", False), ("free", 5.0), ("on", False)): was = getattr(now, name); setattr(now, name, value); assert s.once() is None and not brain.log, name; setattr(now, name, was)
    assert s.once() == 1


def test_it_stops_the_moment_youre_back_or_your_apps_need_room(made):
    s, brain, now, did = made
    def work(ask, may): now.away = False; did.append(ask([], {})); return 0
    s.add("Reading", lambda: True, work); s.add("Ideas", lambda: True, lambda ask, may: did.append("never")); s.once(); assert did == [{"stopped": True}] and brain.log == ["woke", "slept"]
    now.away = True; s._memory = (-1e9, 0); s.now = "x"; now.free = 1.0; assert not s.may()


def test_awake_all_day_if_you_want(made): s, brain, now, did = made; now.always = True; s.add("Reading", lambda: True, lambda ask, may: 1); s.once(); assert brain.log == ["woke"]


def test_one_broken_job_doesnt_stop_the_rest(made): s, brain, now, did = made; s.add("Reading", lambda: True, lambda ask, may: 1 / 0); s.add("Ideas", lambda: True, lambda ask, may: 2); assert s.once() == 2 and brain.log[-1] == "slept"
