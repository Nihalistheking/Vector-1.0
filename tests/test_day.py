from datetime import datetime

from vector.core.facts import ABOUT_YOUR_DAY, Facts
from vector.hands.day import for_screen, in_words

NOW = datetime(2026, 12, 21, 16, 14)
def item(what, start, end=None, **more): return {"what": what, "start": start, "end": end or start, "all_day": False, "kind": "event", "where": "", **more}
WEEK = [item("Turn in form", datetime(2026, 12, 19), kind="reminder", all_day=True, late=True), item("Lunch", datetime(2026, 12, 21, 12), datetime(2026, 12, 21, 13)),
        item("Robotics", datetime(2026, 12, 21, 17), datetime(2026, 12, 21, 18, 30), where="Room 12\nMain St"), item("SAT prep", datetime(2026, 12, 21, 21), kind="reminder"),
        item("Dentist", datetime(2026, 12, 22, 9), datetime(2026, 12, 22, 10)), item("Trip", datetime(2026, 12, 26), all_day=True)]


def test_notes_for_a_brain():
    words = in_words(WEEK, NOW)
    assert words.splitlines() == ["Overdue: Turn in form (reminder)", "Today: 5:00 PM to 6:30 PM Robotics at Room 12; 9:00 PM SAT prep (reminder)",
                                  "Tomorrow: 9:00 AM to 10:00 AM Dentist", "Saturday, December 26: Trip"]
    assert in_words(None, NOW) == "" and "Nothing" in in_words([], NOW)


def test_the_screen_gets_today_and_tomorrow():
    s = for_screen(WEEK, NOW)
    assert [(x["what"], x["day"]) for x in s] == [("Turn in form", -2), ("Lunch", 0), ("Robotics", 0), ("SAT prep", 0), ("Dentist", 1)]
    assert s[2]["to"] == "18:30" and s[3]["to"] == "" and for_screen(None, NOW) is None


def test_notes_are_only_added_when_they_matter():
    f = Facts(); f.add(ABOUT_YOUR_DAY, "Calendar", lambda: "Today: Robotics")
    for q in ("What do I have today?", "Am I free on Friday?", "What's next?", "any plans this weekend"): assert "Robotics" in f(q), q
    for q in ("Why is the sky blue?", "Explain photosynthesis"): assert f(q) == "", q


def test_callbacks_hand_nothing_back_to_macos():
    """macOS stops the whole app if a callback returns something, so none of ours may be a lambda with a value."""
    import re
    from pathlib import Path
    for file in (Path(__file__).parents[1] / "vector").rglob("*.py"):
        for line in file.read_text().splitlines():
            if re.search(r"(usingBlock_|_block_|[cC]ompletion(?:Handler)?_)\(.*lambda", line):
                assert re.search(r"lambda ok: log\.|and None\)", line), f"{file.name}: {line.strip()[:120]}"


def test_notes_know_who_is_asking():
    import re
    f = Facts(); f.add(re.compile(""), "A", lambda: "always"); f.add(re.compile(""), "B", lambda said: said.upper()); f.add(re.compile(""), "C", lambda said, cloud: "for Claude" if cloud else "for the Mac")
    assert all(w in f("hi") for w in ("always", "HI", "for Claude")) and "for the Mac" in f("hi", False) and "for Claude" not in f("hi", False)
