"""Picks the pop-ups that fit what you just asked, from what Vector already knows, and checks the ones Claude makes.

A card is a small dictionary: `kind` says what it looks like (see web/popups.js), and the rest is what's on it.
"""
from __future__ import annotations

import json
import re
import time
from datetime import date, datetime, timedelta

from ..hands import school
from ..hands.timers import remaining

ABOUT_TODAY = re.compile(r"\b(?:what s|what is|whats) (?:next|up next|coming up|on (?:today|tomorrow|this week|my (?:calendar|schedule)))\b|\bmy (?:day|week|schedule|calendar|agenda|plans)\b|\bam i (?:free|busy)\b|"
                         r"\bdo i have (?:anything |something |stuff |plans )?(?:going on|today|tonight|tomorrow|this|on)\b|\b(?:briefing|brief me|catch me up)\b|\bup next\b", re.I)
ABOUT_GRADES = re.compile(r"\b(?:grades?|gpa|report card|how am i doing (?:in|at)|what do i (?:have|need) (?:in|on)|averages?)\b", re.I)
ABOUT_DUE = re.compile(r"\b(?:due|homework|assignments?|missing work|turn in|briefing|brief me)\b", re.I)
KINDS = {"steps", "list", "number", "compare", "chart", "text"}  # the ones Claude can make


def _clock(at: datetime) -> str:
    return f"{at:%-I:%M %p}" if at.minute else f"{at:%-I %p}"


def _day(at: datetime | date, now: datetime) -> str:
    gap = ((at.date() if isinstance(at, datetime) else at) - now.date()).days
    return "Today" if gap == 0 else "Tomorrow" if gap == 1 else f"{at:%A}" if 0 < gap < 7 else f"{at:%b %-d}"


def day(items: list[dict] | None, now: datetime) -> dict | None:
    """What's next with a countdown, and what follows it."""
    if items is None:
        return None
    ahead = sorted((x for x in items if x["kind"] != "timer" and not x["all_day"] and x["end"] > now), key=lambda x: x["start"])
    whole = [x for x in items if x["all_day"] and x["start"].date() in (now.date(), now.date() + timedelta(days=1))]
    rest = [{"text": x["what"][:70], "side": f"{'' if x['start'].date() == now.date() else _day(x['start'], now) + ', '}{_clock(x['start'])}"} for x in ahead[1:5]] + [{"text": x["what"][:70], "side": _day(x["start"], now)} for x in whole[:2]]
    if not ahead:
        return {"id": "day", "kind": "list", "title": "Today", "corner": f"{now:%A}", "items": rest} if rest else {"id": "day", "kind": "text", "title": "Today", "corner": f"{now:%A}", "big": "Nothing on your calendar."}
    first = ahead[0]
    going, place = first["start"] <= now, first["where"].splitlines()[0][:50] if first["where"] else ""
    when = f"Until {_clock(first['end'])}" if going else f"{'At' if first['start'].date() == now.date() else _day(first['start'], now) + ' at'} {_clock(first['start'])}"
    return {"id": "day", "kind": "day", "title": "Happening now" if going else "Up next", "corner": f"{now:%A}", "next": first["what"][:70], "when": when + (f", {place}" if place else ""),
            "minutes": 0 if going else round((first["start"] - now).total_seconds() / 60, 1), "items": rest}


def named(courses: list, said: str):
    """The class you mean, if you named one."""
    words = set(re.findall(r"[a-z]{3,}", said.lower()))
    def fits(c) -> int:
        return sum(1 for w in re.findall(r"[a-z]{3,}", c.name.lower()) if any(w == s or (len(s) > 3 and w.startswith(s)) or (len(s) == 3 and w.startswith(s) and s in ("bio", "eng", "alg", "geo", "lit", "gov", "psy")) for s in words) and w not in ("honors", "class", "the", "and", "for"))
    best = max(courses, key=fits, default=None)
    return best if best is not None and fits(best) else None


def grades(courses: list | None, said: str) -> dict | None:
    graded = [c for c in courses or [] if c.grade is not None]
    if not graded:
        return None
    if one := named(graded, said):
        line, last = school.trend(one, 10), next((w for w in sorted((w for w in one.work if w.percent is not None and w.due), key=lambda w: w.due, reverse=True)), None)
        note = f"Last score: {last.name[:40]}, {last.score:g} of {last.out_of:g}" if last else ""
        return {"id": f"class:{one.name}", "kind": "chart", "line": True, "title": one.name, "corner": f"{one.letter} {one.grade:.1f}".strip(), "values": line, "labels": [""] * len(line), "note": note, "stay": 14}
    return {"id": "grades", "kind": "grades", "title": "Your grades", "items": [{"name": c.name[:26], "value": c.grade, "shown": f"{c.grade:.1f}", "low": c.grade < 79.5} for c in sorted(graded, key=lambda c: -c.grade)[:8]], "stay": 14}


def due(courses: list | None, calendar: list | None, today: date) -> dict | None:
    ahead = school.upcoming(courses or [], calendar or [], today)[:6]
    return {"id": "due", "kind": "list", "title": "Due soon", "items": [{"text": w.name[:70], "side": school.day_name(w.due, today)} for w in ahead], "stay": 14} if ahead else None


def note(mind, said: str) -> dict | None:
    """Someone or something from your second brain that you just named."""
    names = mind._mentioned(said, "")
    found = mind.get(names[0]) if names else None
    if not found or not (found.facts or found.about):
        return None
    return {"id": f"note:{found.name}", "kind": "note", "title": found.name, "corner": found.branch, "about": found.about, "facts": [f.text for f in sorted(found.facts, key=lambda f: f.when, reverse=True)[:3]], "links": list(mind.around(found))[:12], "stay": 12}


def timer(label: str, length: float, ends: float) -> dict:
    """A short timer stays the whole time. A long one shows for a moment, and comes back for its last minute."""
    return {"id": f"timer:{label}", "kind": "timer", "title": "Timer", "name": label[:1].upper() + label[1:], "length": length, "ends": ends, "stay": 0 if length <= 180 else 7, "talk": False}


def too_quiet(speakers) -> dict:
    how = "muted" if speakers.muted else f"at {round(100 * (speakers.volume or 0))}%"
    return {"id": "quiet", "kind": "text", "warn": True, "title": "You can't hear me", "big": f"{speakers.name} {'is' if not speakers.name.endswith('s') else 'are'} {how}.", "stay": 20, "talk": False,
            "buttons": [{"text": "Turn it up", "do": "turn_up", "main": True}, {"text": "Leave it", "do": "stay_quiet"}]}


def clean(text: str) -> dict | None:
    """A card Claude wrote, with only the parts that are allowed, cut to a sensible size. None if it isn't one."""
    try:
        said = json.loads(text)
    except ValueError:
        return None
    if not isinstance(said, dict) or said.get("kind") not in KINDS | {"sources"}:
        return None
    short = lambda v, n=160: " ".join(str(v).split())[:n]
    card = {"id": "claude", "kind": said["kind"], "title": short(said.get("title") or "", 60) or "For you", "stay": 25}
    items = said.get("items") if isinstance(said.get("items"), list) else []
    if card["kind"] == "steps":
        card["items"] = [short(x if isinstance(x, str) else x.get("text", "") if isinstance(x, dict) else x, 220) for x in items[:10]]
    elif card["kind"] in ("list", "sources"):
        card["kind"], card["items"] = "list", []
        for x in items[:9]:
            x = x if isinstance(x, dict) else {"text": x}
            row = {"text": short(x.get("text", "")), "sub": short(x.get("sub", ""), 200), "side": short(x.get("side", ""), 24)}
            if re.fullmatch(r"https://[^\s\"'<>]{4,600}", str(x.get("url", ""))):
                row["open"], row["side"] = x["url"], row["side"] or re.sub(r"^www\.", "", x["url"].split("/")[2])[:28]
            card["items"].append(row)
    elif card["kind"] == "number":
        card.update(value=short(said.get("value", ""), 24), label=short(said.get("label", ""), 90))
    elif card["kind"] == "compare":
        card.update(columns=[short(c, 30) for c in (said.get("columns") or [])[:4]], rows=[[short(v, 90) for v in r[:4]] for r in (said.get("rows") or [])[:8] if isinstance(r, list)], wide=460)
    elif card["kind"] == "chart":
        values = [round(float(v), 2) for v in (said.get("values") or [])[:14] if isinstance(v, (int, float)) and not isinstance(v, bool)]
        card.update(values=values, labels=[short(v, 12) for v in (said.get("labels") or [])[:14]], unit=short(said.get("unit") or "", 4), line=bool(said.get("line")))
    elif card["kind"] == "text":
        card.update(big=short(said.get("big", ""), 160), text=short(said.get("text", ""), 500))
    if said.get("note"):
        card["note"] = short(said["note"], 200)
    has = card.get("items") or card.get("value") or card.get("rows") or card.get("values") or card.get("big") or card.get("text")
    return card if has else None


def in_words(card: dict) -> str:
    """The same card as plain lines, for places that can't show one, such as a text message."""
    kind, items, lines = card.get("kind"), card.get("items") or [], []
    line = lambda a, b="": f"{a}: {b}" if a and b else str(a or b or "")
    if kind in ("list", "day"):
        lines = ([line(card.get("next"), card.get("when"))] if kind == "day" else []) + ["• " + line(x.get("text"), x.get("open") or x.get("side")) if isinstance(x, dict) else f"• {x}" for x in items]
    elif kind == "steps":
        lines = [f"{i}. {x}" for i, x in enumerate(items, 1)]
    elif kind == "grades":
        lines = ["• " + line(x["name"], x["shown"]) for x in items]
    elif kind == "number":
        lines = [line(card.get("label"), card.get("value"))]
    elif kind == "compare":
        lines = ["• " + line(row[0], ", ".join(row[1:])) for row in card.get("rows") or [] if row]
    elif kind == "chart":
        lines = ["• " + line(a, f"{v:g}{card.get('unit') or ''}") for a, v in zip(card.get("labels") or [], card.get("values") or []) if a] or [line(card.get("title"), card.get("corner"))]
    elif kind == "text":
        lines = [card.get("big"), card.get("text")]
    elif kind == "timer":
        lines = [f"{card['name']}: {remaining(max(0, card['ends'] - time.time()))} left"]
    return "\n".join(str(x) for x in [*lines, card.get("note")] if x)
