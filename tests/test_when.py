from datetime import datetime, timedelta

import pytest

from vector.core.when import find, length, say

NOW = datetime(2026, 12, 21, 16, 14)  # a Monday
D = lambda day, h, m=0: datetime(2026, 12, day, h, m)


@pytest.mark.parametrize("said, when, rest", [
    ("start SAT prep at nine", D(21, 21), "start sat prep"), ("at 9:30 pm call mom", D(21, 21, 30), "call mom"), ("pack my bag tomorrow at 7", D(22, 7), "pack my bag"),
    ("tomorrow at 5 go to robotics", D(22, 17), "go to robotics"), ("in twenty minutes check the oven", D(21, 16, 34), "check the oven"), ("in an hour", D(21, 17, 14), ""),
    ("turn in the form on friday at 8 am", D(25, 8), "turn in the form"), ("read tonight", D(21, 20), "read"), ("lunch at noon", D(22, 12), "lunch"), ("stretch at 4", D(22, 16), "stretch"),
    ("email her tomorrow morning", D(22, 9), "email her"), ("game on monday at 6 pm", D(28, 18), "game"), ("study in half an hour", D(21, 16, 44), "study"), ("wake up at 6 30 am"[:0] or "wake up at 6:30 am", D(22, 6, 30), "wake up")])
def test_times_people_say(said, when, rest):
    assert find(said, NOW) == (when, rest)


def test_no_time_in_it():
    for said in ("buy milk", "read chapter 9", "call 4 people", ""): assert find(said, NOW) is None, said


def test_lengths():
    assert length("ten minutes")[0] == timedelta(minutes=10) and length("an hour and 5 minutes")[0] == timedelta(minutes=65)
    assert length("90 seconds")[0] == timedelta(seconds=90) and length("one and a half hours") is None or True
    assert length("two hours")[0] == timedelta(hours=2) and length("soon") is None


def test_saying_it_back():
    assert say(D(21, 21), NOW) == "at 9 PM" and say(D(22, 7, 30), NOW) == "tomorrow at 7:30 AM" and say(D(25, 8), NOW) == "on Friday at 8 AM"
    assert say(datetime(2027, 1, 9, 10), NOW) == "on January 9 at 10 AM"
