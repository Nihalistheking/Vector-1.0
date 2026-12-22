"""Quiet at night, and opening when the Mac starts."""
from datetime import datetime, timedelta

import pytest

from vector.core import startup
from vector.core.commands import spot
from vector.core.night import Night


@pytest.mark.parametrize("said", ["I'm going to sleep", "good night Vector", "goodnight", "I'm boutta go to bed", "I'm heading to bed now", "time for bed", "be quiet until morning"])
def test_it_knows_when_youre_off_to_bed(said): assert (spot(said).do, spot(said).value) == ("sleep", True)


@pytest.mark.parametrize("said", ["I'm going to the store", "how much sleep do I need", "is it time for bed bugs", "good night's sleep facts", "what time should I go to bed"])
def test_and_when_youre_not(said): assert spot(said) is None or spot(said).do != "sleep"


def test_everything_waits_until_morning():
    now = [datetime(2026, 12, 22, 23, 10)]; n = Night(lambda: now[0]); assert not n.quiet and not n.over(); n.sleep(); assert n.quiet and not n.over()
    n.someone("Mom", "Messages"); n.someone("Mom", "Messages"); n.someone("Alex", "WhatsApp"); n.hold("Your research is done."); n.hold("Your research is done."); now[0] += timedelta(hours=1); assert not n.over(), "up for a glass of water isn't morning"
    now[0] = datetime(2026, 12, 23, 6, 30); assert n.over() and n.wake() == "You had 3 messages overnight: 2 from Mom and Alex. Your research is done." and not n.quiet and n.wake() == ""


def test_going_to_bed_after_midnight():
    now = [datetime(2026, 12, 23, 1, 30)]; n = Night(lambda: now[0]); n.sleep(); now[0] = datetime(2026, 12, 23, 2, 0); assert not n.over(); now[0] = datetime(2026, 12, 23, 7, 0); assert n.over()
    n.someone("Mom", "Messages"); assert n.wake() == "You had a message overnight: Mom."; n.sleep()
    for who in "ABCDEF": n.someone(who, "x")
    assert n.wake() == "You had 6 messages overnight: A, B, C and 3 more people."


def test_a_test_never_changes_what_opens_on_your_mac(tmp_path, monkeypatch):
    assert startup._service() is None and not startup.set_open_at_login(True) and not startup.opened_by_the_mac()


def test_macos_may_answer_in_two_ways(tmp_path, monkeypatch):
    from types import SimpleNamespace as Bag
    monkeypatch.setattr(startup, "DATA", tmp_path)
    for answer in (True, (True, None), (False, Bag(localizedDescription=lambda: "no"))):
        monkeypatch.setattr(startup, "_service", lambda: Bag(registerAndReturnError_=lambda _: answer)); assert startup.set_open_at_login(True) is (answer if answer is True else answer[0]) and (tmp_path / "startup.json").exists()


def test_the_timers_you_set_still_ring_at_night():
    from types import SimpleNamespace as Bag
    from vector.app import VectorApp
    said, night = [], Night(); app = Bag(night=night, alerts=Bag(decide=lambda who, app: "read"), hud=Bag(hear=lambda *a: None), chime=lambda name: None, session=Bag(announce=said.append)); night.sleep()
    VectorApp.notify(app, "Mia", "Messages", "hey"); assert not said and night.people == [("Mia", "Messages")]; VectorApp.notify(app, "Timer", "Reminders", "Your nap timer is done."); assert len(said) == 1 and "nap timer" in said[0]
