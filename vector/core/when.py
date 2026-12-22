"""Understands times the way people say them: "at nine", "tomorrow at 5", "in twenty minutes", "on Friday"."""
from __future__ import annotations

import re
from datetime import datetime, timedelta

from .instant import _number

_DAYS = {d: i for i, d in enumerate("monday tuesday wednesday thursday friday saturday sunday".split())}
_NUM = r"(?:\d+(?:\.\d+)?|(?:an?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|ninety)(?:[ -](?:one|two|three|four|five|six|seven|eight|nine))?)"
_LENGTH = re.compile(rf"(?:(half an hour)|({_NUM}) (?:and a half )?(seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?))(?: (?:and )?({_NUM}) (seconds?|secs?|minutes?|mins?))?")
_CLOCK = r"(?:(\d{1,2})(?::(\d{2}))?|(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)(?: (fifteen|thirty|forty[ -]five|o clock))?)\s*(am|pm|a m|p m|in the morning|in the afternoon|in the evening|at night)?"
_AT = re.compile(rf"\b(?:at|by|around|for)\s+(?:{_CLOCK}|(noon|midnight))\b|\b(?:(\d{{1,2}})(?::(\d{{2}}))?\s*(am|pm))\b")
_DAY = re.compile(r"\b(?:on |this |next |by )?(today|tonight|tomorrow(?: (?:morning|afternoon|evening|night))?|this (?:morning|afternoon|evening)|(?:mon|tues|wednes|thurs|fri|satur|sun)day)(?: (morning|afternoon|evening|night))?\b")
_PART = {"morning": 9, "afternoon": 15, "evening": 18, "night": 20, "tonight": 20}


def length(text: str) -> tuple[timedelta, str] | None:
    """"ten minutes" or "an hour and 5 minutes", and whatever was left over."""
    m = _LENGTH.search(text)
    if not m:
        return None
    if m[1]:
        total = 1800.0
    else:
        n = 1.0 if m[2] in ("a", "an") else _number(re.split(r"[ -]", m[2]))
        if n is None:
            return None
        n += .5 * ("and a half" in m[0])
        total = n * {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[m[3][0]]
        if m[4]:
            more = _number(re.split(r"[ -]", m[4]))
            total += (more or 0) * (1 if m[5][0] == "s" else 60)
    return timedelta(seconds=total), " ".join((text[:m.start()] + " " + text[m.end():]).split())


def find(text: str, now: datetime) -> tuple[datetime, str] | None:
    """The moment it names, and the text without it. None if there's no time in it."""
    said = " ".join(re.sub(r"[,.!?](?!\d)|’|'", " ", text.lower()).split())
    if m := re.search(r"\b(?:in|after) (.+)", said):
        if found := length(m[1]):
            gap, rest = found
            if m[1].startswith(tuple("0123456789")) or _LENGTH.match(m[1]):
                return (now + gap).replace(second=0, microsecond=0) if gap >= timedelta(minutes=2) else now + gap, " ".join((said[:m.start()] + " " + rest).split())
    day, clock = _DAY.search(said), _AT.search(said)
    if not day and not clock:
        return None
    date, part = now.date(), None
    if day:
        word = day[1].split()[0]
        part = day[2] or (day[1].split()[1] if " " in day[1] else "tonight" if word == "tonight" else None)
        if word == "tomorrow":
            date += timedelta(days=1)
        elif word in _DAYS:
            date += timedelta(days=(_DAYS[word] - now.weekday()) % 7 or 7)
    if clock:
        hour, minute = _read_clock(clock)
        half = clock[5] or clock[9] or ""
        when = datetime.combine(date, datetime.min.time()) + timedelta(hours=hour, minutes=minute)
        if clock[6]:
            when = datetime.combine(date, datetime.min.time()) + timedelta(hours=12 if clock[6] == "noon" else 24)
        elif half or hour > 12 or hour == 0:
            pm = half.startswith("p") or half in ("in the afternoon", "in the evening", "at night")
            if hour <= 12 and half:
                when = when.replace(hour=hour % 12 + 12 * pm)
        else:  # just "at nine": the next time a person would mean
            options = [when.replace(hour=hour % 12), when.replace(hour=hour % 12 + 12)]
            if part:
                options = [options[0 if part == "morning" else 1]]
            elif date > now.date():
                options = [options[1 if hour in (12, 1, 2, 3, 4, 5, 6) else 0]]
            ahead = [o for o in options if o > now and (o.hour >= 6 or len(options) == 1)]
            when = ahead[0] if ahead else min(o + timedelta(days=1) for o in options if o.hour >= 6)
        if when <= now and not day:
            when += timedelta(days=1)
    else:
        when = datetime.combine(date, datetime.min.time()) + timedelta(hours=_PART.get(part or "morning", 9))
        if when <= now:
            return None
    for m in sorted(filter(None, (day, clock)), key=lambda m: -m.start()):
        said = said[:m.start()] + " " + said[m.end():]
    return when, " ".join(said.split())


def _read_clock(m: re.Match) -> tuple[int, int]:
    if m[7]:
        return int(m[7]), int(m[8] or 0)
    if m[1]:
        return int(m[1]), int(m[2] or 0)
    if m[3]:
        words = {"fifteen": 15, "thirty": 30, "forty five": 45, "forty-five": 45}
        return int(_number([m[3]])), words.get(m[4] or "", 0)
    return 0, 0


def say(when: datetime, now: datetime) -> str:
    clock = f"{when:%-I:%M %p}".replace(":00", "")
    days = (when.date() - now.date()).days
    return f"at {clock}" if days == 0 else f"tomorrow at {clock}" if days == 1 else f"on {when:%A} at {clock}" if days < 7 else f"on {when:%B %-d} at {clock}"


_SAID_DAY = re.compile(rf"\b((?:last|this past)\s+)?({'|'.join(_DAYS)})\b(?!\s*\()|\b(tomorrow|tmrw|tmr|tmw|2mrw)\b", re.I)


def with_dates(words: str, said: datetime) -> str:
    """Puts the real date after a day someone mentions, so “tuesday at 4” still means something in a year: “tuesday (Dec 22) at 4”."""
    def date(m: re.Match) -> str:
        if m[3]:
            day = said + timedelta(days=1)
        else:
            ahead = (_DAYS[m[2].lower()] - said.weekday()) % 7
            if ahead == 0 and not m[1]:
                return m[0]  # today, or a week from now? There's no telling
            day = said + timedelta(days=ahead - 7 if m[1] else ahead)
        return f"{m[0]} ({day:%b} {day.day})"
    return _SAID_DAY.sub(date, words)
