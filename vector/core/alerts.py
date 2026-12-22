"""Your list of who matters, and what Vector does when they get in touch. It never leaves this Mac.

Whatever brings in messages (a later phase) only has to call `decide` and `words`.
"""
from __future__ import annotations

from datetime import datetime, time, timedelta
from pathlib import Path

from .choices import read_file, save_file

ACTIONS = ("read", "name", "card", "ignore")   # out loud, say who it's from, a silent card, nothing
APPS = ("any", "texts", "gmail")
STARTING_LIST = {
    "groups": [
        {"id": "family", "name": "Family", "people": [], "apps": "any", "do": {"any": "read"}},
        {"id": "friends", "name": "Close friends", "people": [], "apps": "any", "do": {"any": "name"}},
        {"id": "teachers", "name": "Teachers", "people": [], "apps": "gmail", "do": {"any": "read"}},
        {"id": "reminders", "name": "Reminders", "fixed": True, "do": {"any": "read"}},
        {"id": "others", "name": "Everyone else", "fixed": True, "do": {"any": "card"}}],
    "situations": [{"id": "any", "name": "Any time"}],
}


def _text(value, most: int = 60) -> str:
    return str(value).strip()[:most]


def tidy(rules: dict) -> dict:
    """Checks a list from the screen or the file, and keeps only what makes sense."""
    situations = [{"id": "any", "name": "Any time"}]
    for s in rules["situations"]:
        if s["id"] != "any":
            for clock in (s["from"], s["to"]):
                time.fromisoformat(clock)
            days = sorted({int(d) for d in s["days"] if 0 <= int(d) <= 6})
            situations.append({"id": _text(s["id"]), "name": _text(s["name"]), "from": s["from"], "to": s["to"], "days": days})
    known = {s["id"] for s in situations}
    groups = []
    for g in rules["groups"]:
        do = {k: v for k, v in g["do"].items() if k in known and v in ACTIONS}
        do.setdefault("any", "card")
        group = {"id": _text(g["id"]), "name": _text(g["name"]), "do": do}
        if g.get("fixed"):
            group["fixed"] = True
        else:
            group["people"] = list(dict.fromkeys(filter(None, (_text(p) for p in g["people"]))))
            group["apps"] = g["apps"] if g["apps"] in APPS else "any"
        groups.append(group)
    if [g["id"] for g in groups[-2:]] != ["reminders", "others"]:
        raise ValueError("Reminders and Everyone else must stay at the end of the list")
    return {"groups": groups, "situations": situations}


class Alerts:
    def __init__(self, path: Path) -> None:
        self._path = path
        try:
            self.rules = tidy(read_file(path, STARTING_LIST))
        except (KeyError, TypeError, ValueError, AttributeError):
            self.rules = tidy(STARTING_LIST)

    def save(self, rules: dict) -> None:
        self.rules = tidy(rules)
        save_file(self._path, self.rules)

    def decide(self, who: str, app: str, now: datetime | None = None) -> str:
        """What to do about this person getting in touch through this app right now."""
        group = next((g for g in self.rules["groups"] if self._fits(g, who, app)), self.rules["groups"][-1])
        situation = next((s for s in self.rules["situations"] if "from" in s and _inside(s, now or datetime.now())), None)
        return group["do"].get(situation["id"] if situation else "any", group["do"]["any"])

    @staticmethod
    def _fits(group: dict, who: str, app: str) -> bool:
        if group["id"] == "reminders":
            return app == "Reminders"
        if app == "Reminders" or who.strip().lower() not in (p.lower() for p in group.get("people", [])):
            return False
        return group["apps"] == "any" or (group["apps"] == "gmail") == (app == "Gmail")


def _inside(situation: dict, now: datetime) -> bool:
    start, end = time.fromisoformat(situation["from"]), time.fromisoformat(situation["to"])
    today, yesterday = (int(day.strftime("%w")) for day in (now, now - timedelta(days=1)))
    clock = now.time()
    if start < end:
        return today in situation["days"] and start <= clock < end
    # Past midnight, such as 10 PM to 7 AM: the morning belongs to the night before.
    return (today in situation["days"] and clock >= start) or (yesterday in situation["days"] and clock < end)


def words(who: str, app: str, text: str, how: str) -> str:
    """What Vector says out loud, if anything."""
    if how == "read":
        return f"Reminder. {text}" if app == "Reminders" else f"{who} says, {text}"
    if how == "name":
        return "You have a reminder." if app == "Reminders" else f"{'Email' if app == 'Gmail' else 'Message'} from {who}."
    return ""
