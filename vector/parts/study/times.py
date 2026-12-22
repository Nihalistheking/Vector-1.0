"""When to study: the tests coming up, and the free time before them."""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta

TEST = re.compile(r"\b(?:test|tests|quiz|quizzes|exam|exams|midterm|finals?|assessment)\b", re.I)
LENGTH = 45  # minutes
MARGIN = timedelta(minutes=15)  # left free around anything on the calendar


def tests(courses: list, assignments: list, today: date, days: int = 12) -> list[dict]:
    """Tests and quizzes coming up, soonest first, from both the school calendar and the gradebook."""
    plain = lambda s: re.sub(r"[^a-z0-9]", "", re.sub(r"\(.*?\)", "", s.lower()))
    found: dict[tuple, dict] = {}
    everything = [(w, "") for w in assignments] + [(w, c.name) for c in courses for w in c.work if w.score is None]
    for w, course in everything:
        if w.due and today < w.due <= today + timedelta(days=days) and (TEST.search(w.name) or TEST.search(w.kind or "")):
            found.setdefault((plain(w.name), w.due), {"name": w.name[:80], "due": w.due, "course": course})
    return sorted(found.values(), key=lambda t: (t["due"], t["name"]))


def _free(start: datetime, events: list[dict]) -> bool:
    end = start + timedelta(minutes=LENGTH)
    return not any(e["start"] - MARGIN < end and e["end"] + MARGIN > start for e in events if not e.get("all_day") and e.get("kind") != "reminder")


def _on(day: date, now: datetime, events: list[dict], taken: list[datetime]) -> datetime | None:
    """The best free start that day: after school on weekdays, late morning at weekends."""
    weekend = day.weekday() >= 5
    first, prefer, last = (time(10), time(11), time(19)) if weekend else (time(16), time(17), time(20, 30))
    at, options = datetime.combine(day, first), []
    while at <= datetime.combine(day, last):
        if at >= now + timedelta(minutes=30) and _free(at, events) and all(abs((at - t).total_seconds()) >= 7200 for t in taken):
            options.append(at)
        at += timedelta(minutes=30)
    best = datetime.combine(day, prefer)
    return min(options, key=lambda a: (a < best, abs((a - best).total_seconds())), default=None)


def slots(events: list[dict], now: datetime, test_day: date, most: int = 3) -> list[datetime]:
    """Two or three times before the test, spread out, always including the latest day that has room."""
    days = [d for d in (now.date() + timedelta(days=i) for i in range((test_day - now.date()).days)) if _on(d, now, events, [])]
    if len(days) > most:
        days = [days[round(i * (len(days) - 1) / (most - 1))] for i in range(most)]
    out = [_on(d, now, events, []) for d in days]
    for d in days:  # a test that's close still gets a second choice
        if len(out) >= 2:
            break
        if extra := _on(d, now, events, out):
            out.append(extra)
    return sorted(out)[:most]


def label(at: datetime, now: datetime) -> str:
    gap = (at.date() - now.date()).days
    day = "Today" if gap == 0 else "Tomorrow" if gap == 1 else f"{at:%A}" if gap < 7 else f"{at:%a %b %-d}"
    return f"{day} at {at:%-I:%M %p}".replace(":00 ", " ")
