"""Things Vector does on its own at set times, such as a morning briefing. Each one is just something you could have said."""
from __future__ import annotations

import re
import time as clock
from datetime import datetime, time
from pathlib import Path

from .choices import read_file, save_file
from .instant import _number

DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
BRIEFING = "Give me my daily briefing."
_EVERY = re.compile(r"\bevery (day|morning|evening|night|weekday|weekend|school ?day|(?:(?:sun|mon|tues|wednes|thurs|fri|satur)days?(?:,? and |, | )?)+)\b", re.I)
_AT = re.compile(r"\bat (?:(\d{1,2})(?::(\d{2}))?|(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)(?: (thirty|fifteen|forty[ -]five))?|(noon|midnight))\s*(am|pm|a\.m\.|p\.m\.)?", re.I)


def understand(text: str) -> dict | None:
    """"Every Friday at 4, clean up my Downloads" -> what, when and which days. None if it isn't that."""
    said = " ".join(text.replace("’", "'").split()).rstrip(".!")
    every = _EVERY.search(said)
    if not every:
        return None
    which = every[1].lower()
    days = (list(range(7)) if which in ("day", "morning", "evening", "night") else [1, 2, 3, 4, 5] if which.startswith(("weekday", "school")) else [0, 6] if which == "weekend"
            else [i for i, d in enumerate(DAYS) if d.lower() in which])
    at = _AT.search(said)
    if at:
        hour = 12 if at[5] and at[5].lower() == "noon" else 0 if at[5] else int(at[1]) if at[1] else int(_number([at[3].lower()]))
        minute = int(at[2] or 0) if at[1] else {"thirty": 30, "fifteen": 15}.get((at[4] or "").lower(), 45 if at[4] else 0)
        half = (at[6] or "").lower()[:1]
        if not at[5] and hour <= 12:
            pm = half == "p" or (not half and (which in ("evening", "night") or (hour < 6 or hour == 12) and which != "morning"))
            hour = hour % 12 + 12 * pm
    else:
        hour, minute = {"morning": (7, 30), "evening": (18, 0), "night": (21, 0)}.get(which, (None, 0))
    if hour is None or hour > 23 or minute > 59:
        return None
    rest = said
    for m in sorted(filter(None, (every, at)), key=lambda m: -m.start()):
        rest = rest[:m.start()] + " " + rest[m.end():]
    rest = re.sub(r"^\W*(?:(?:hey )?vector\b\W*)?(?:please |can you |could you |i want you to |i'd like you to )*", "", " ".join(rest.split()), flags=re.I).strip(" ,.")
    if len(rest) < 4:
        return None
    if re.fullmatch(r"(?:give me |read me |do )?(?:my |a |the )?(?:daily |morning )?briefing|brief me", rest, re.I):
        rest = BRIEFING.rstrip(".")
    return {"id": f"r{int(clock.time() * 1000)}", "what": rest[:1].upper() + rest[1:], "at": f"{hour:02}:{minute:02}", "days": days}


def in_words(r: dict) -> str:
    days = r["days"]
    name = "every day" if len(days) == 7 else "every weekday" if days == [1, 2, 3, 4, 5] else "every weekend" if days == [0, 6] else "every " + " and ".join(DAYS[d] for d in days)
    return f"{name} at {time.fromisoformat(r['at']):%-I:%M %p}".replace(":00", "")


class Routines:
    def __init__(self, path: Path) -> None:
        self._path = path
        self.all: list[dict] = [r for r in read_file(path, []) if self._fits(r)]
        self._done: set[tuple[str, str]] = set()

    @staticmethod
    def _fits(r) -> bool:
        try:
            time.fromisoformat(r["at"])
            return bool(r["what"].strip()) and len(r["what"]) <= 300 and bool(r["days"]) and all(0 <= int(d) <= 6 for d in r["days"]) and bool(r["id"])
        except (KeyError, TypeError, ValueError, AttributeError):
            return False

    def add(self, r: dict) -> bool:
        if not self._fits(r) or len(self.all) >= 40:
            return False
        self.all.append({"id": str(r["id"]), "what": r["what"].strip(), "at": r["at"], "days": sorted({int(d) for d in r["days"]})})
        save_file(self._path, self.all)
        return True

    def remove(self, which: str) -> None:
        self.all = [r for r in self.all if r["id"] != which]
        save_file(self._path, self.all)

    def due(self, now: datetime) -> list[dict]:
        """What should happen now. Each one runs once, and never more than ten minutes late, such as after a sleep."""
        out = []
        for r in self.all:
            start = datetime.combine(now.date(), time.fromisoformat(r["at"]))
            mark = (r["id"], str(now.date()))
            if int(now.strftime("%w")) in r["days"] and 0 <= (now - start).total_seconds() < 600 and mark not in self._done:
                self._done.add(mark)
                out.append(r)
        return out
