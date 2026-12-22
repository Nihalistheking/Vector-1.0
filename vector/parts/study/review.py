"""What comes back, and when. A miss returns in about 1, 3 and 7 days, until it's right twice in a row."""
from __future__ import annotations

from datetime import date, timedelta

GAPS = (1, 3, 7)


def mark(entry: dict | None, right: bool, today: date, helped: bool = False) -> dict:
    """The new record for one question. `helped` is right, but with a hint: it moves on without counting toward “twice in a row”."""
    e = {"run": 0, "step": 0, "due": None, "right": 0, "wrong": 0, **(entry or {})}
    e["seen"] = today.isoformat()
    if not right:
        e["wrong"] += 1
        e.update(run=0, step=0, due=(today + timedelta(days=GAPS[0])).isoformat())
        return e
    e["right"] += 1
    if e["due"] is None:
        e["run"] += 0 if helped else 1
    elif today.isoformat() >= e["due"]:  # answering again the same evening isn't remembering it
        if not helped:
            e["run"] += 1
        if e["run"] >= 2:
            e["due"] = None
        else:
            e["step"] = min(e["step"] + 1, len(GAPS) - 1)
            sooner = min(max(e["wrong"] - 1, 0), 2)  # the more often it was missed, the sooner it's back
            e["due"] = (today + timedelta(days=max(1, GAPS[e["step"]] - sooner))).isoformat()
    return e


def due(progress: dict, today: date) -> list[str]:
    """Ids of what's ready to come back, the longest waiting first."""
    return sorted((i for i, e in progress.items() if e.get("due") and e["due"] <= today.isoformat()), key=lambda i: (progress[i]["due"], -progress[i].get("wrong", 0)))


def strength(entry: dict | None) -> float:
    """How well one question is known, from 0 to 1."""
    if not entry:
        return 0.0
    if entry.get("due"):
        return .2 + .3 * min(entry.get("run", 0), 1)
    return 1.0 if entry.get("run", 0) >= 2 else .7 if entry.get("right") else 0.0


def known(ids: list[str], progress: dict) -> int:
    return round(100 * sum(strength(progress.get(i)) for i in ids) / len(ids)) if ids else 0
