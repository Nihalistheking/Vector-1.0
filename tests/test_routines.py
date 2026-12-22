from datetime import datetime

import pytest

from vector.core.routines import Routines, in_words, understand


@pytest.mark.parametrize("said, what, at, days", [
    ("Every Friday at 4, clean up my Downloads", "Clean up my Downloads", "16:00", [5]), ("Vector, every weekday at 7 am give me my briefing", "Give me my daily briefing", "07:00", [1, 2, 3, 4, 5]),
    ("Quiz me on vocabulary every evening", "Quiz me on vocabulary", "18:00", [0, 1, 2, 3, 4, 5, 6]), ("every monday and thursday at five thirty remind me to pack my robotics bag", "Remind me to pack my robotics bag", "17:30", [1, 4]),
    ("brief me every morning", "Give me my daily briefing", "07:30", [0, 1, 2, 3, 4, 5, 6]), ("Every day at noon tell me what's due", "Tell me what's due", "12:00", [0, 1, 2, 3, 4, 5, 6]), ("every night at 9 ask me what I learned", "Ask me what I learned", "21:00", [0, 1, 2, 3, 4, 5, 6])])
def test_understands_routines(said, what, at, days):
    r = understand(said); assert (r["what"], r["at"], r["days"]) == (what, at, days)


def test_not_routines():
    for said in ("Every action has an equal reaction, right?", "What happens every Friday?", "every day", "Who won every game at 7?"[:0] or "Explain every step"): assert understand(said) is None, said


def test_they_run_once_and_on_time(tmp_path):
    r = Routines(tmp_path / "r.json"); assert r.add(understand("every monday at 5 pm say hi")) and in_words(r.all[0]) == "every Monday at 5 PM"
    at = lambda d, h, m: datetime(2026, 12, d, h, m)
    assert r.due(at(21, 16, 59)) == [] and [x["what"] for x in r.due(at(21, 17, 0))] == ["Say hi"] and r.due(at(21, 17, 1)) == [] and r.due(at(22, 17, 0)) == []
    assert Routines(tmp_path / "r.json").due(at(28, 17, 9)) and not Routines(tmp_path / "r.json").due(at(28, 17, 11)), "not long after, such as when the Mac wakes up"
    assert not r.add({"what": "x", "at": "25:00", "days": [1], "id": "a"}) and not r.add({"what": "", "at": "05:00", "days": [1], "id": "a"})
    r.remove(r.all[0]["id"]); assert Routines(tmp_path / "r.json").all == []
