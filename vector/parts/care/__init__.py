"""Looking after Vector's work: undo for everything it changes, and a check on how well it did.

Undo lives in undo.py, the self-check and its lessons in check.py. `join` is how app.py lets this part see what Vector
does: what each tool did, what was said and answered, background jobs, and changes in Google, reminders and settings.
"""
from __future__ import annotations

import logging
import re
import time
from datetime import datetime, timedelta
from threading import Lock, Thread

from ...hands import files
from ...hands.mac import Trouble
from ...hands.safety import ASK, OK, Verdict
from ...hands.toolbox import Tool, text
from .. import Part
from . import check, daybook
from .undo import Undo, spoken_time

log = logging.getLogger("vector.care")
_GOOGLE = {"Gmail": "Gmail", "Google_Drive": "Google Drive", "Google_Docs": "Google Docs", "Google_Sheets": "Google Sheets", "Google_Slides": "Google Slides", "Google_Calendar": "Google Calendar"}
_LOOKING = {"get", "read", "list", "search", "find", "download", "suggest", "export", "query", "describe"}
_FAILING = 3


class Care(Part):
    name = "care"
    about = re.compile("")  # the lessons go with every question
    rule = ("Everything you change can be taken back: undo_last for the latest, undo_one for one particular thing such as \"the essay edit\", go_back for how things were at a time, "
            "and redo. Say plainly when something can't be undone, such as a sent message, and pass on anything it says it kept or left alone. "
            "Changes in Google are undone with the file's version history.")

    def __init__(self, host) -> None:
        super().__init__(host)
        self.undo = Undo(host.data / "undo", skip=(host.data.parent,), clock=lambda: self.host.now().timestamp())
        self.lessons = check.Lessons(host.load("lessons"), host.now())
        self.undo.handlers.update(day=self._day, setting=self._setting, routine=self._routine)
        self.undo.changed = self._refresh
        self.take_back = daybook.remove
        self.apply_setting = None              # how a setting is put back in the running app (see join)
        self.routines = None
        self.routines_changed = lambda: None
        self.spawn = lambda job: Thread(target=job, name="care", daemon=True).start()
        self._lock = Lock()                    # for the lessons
        self._did: list[str] = []
        self._written = ""
        self._last, self._since, self._asked_back = None, 9, False  # the last thing that was answered
        self._failing: dict[str, dict] = {}

    def start(self) -> None:
        files.keeper = self.undo
        self._save()                          # remembers the first day, so two weeks can be counted
        self.host.every(6 * 3600, self.undo.prune)

    def join(self, app) -> None:
        """One line in app.py, after the parts have loaded."""
        from PyObjCTools import AppHelper

        files.keeper = self.undo
        app.hands.watch = self.noticed
        app.bus.on("heard", lambda _: self.new_turn())
        app.bus.on("step", self.step)

        learned = app.session.learned_from
        def answered(asked: str, said: str) -> None:
            if learned:
                learned(asked, said)
            self.finished(asked, said)
        app.session.learned_from = answered

        over = app.jobs._finished
        def job_over(job) -> None:
            over(job)
            self.job_done(job)
        app.jobs._finished = job_over

        if app.brains.cloud:
            made = app.brains.cloud.connections.noticed
            def noticed(tool: str, given: dict, result: str) -> None:
                made(tool, given, result)
                try:
                    self.outside(tool, given, result)
                except Exception:
                    log.exception("Couldn't note a change in Google")
            app.brains.cloud.connections.noticed = noticed

        self.apply_setting = lambda key, value: AppHelper.callAfter(app.choose, key, value)
        self.routines_changed = lambda: AppHelper.callAfter(app.hud.hear, "routines", app.routines.all)
        self._watch_routines(app.routines)
        self._watch_notebook(app.notebook)

    # What Vector changes that isn't a file
    def change_setting(self, key: str, value, change) -> None:
        """Vector changing one of its own settings because you asked. `change(key, value)` does it.
        Switches you flip yourself are yours, and aren't listed."""
        choices = self.host.choices
        before = choices.now.get(key)
        change(key, value)
        if before != (after := choices.now.get(key)):
            self.undo.add(f"Changed the setting “{key.replace('_', ' ')}”", [{"op": "setting", "key": key, "before": before, "after": after}])

    def _setting(self, op: dict, way: str) -> str:
        want, other = (op["before"], op["after"]) if way == "undo" else (op["after"], op["before"])
        now = self.host.choices.now.get(op["key"])
        if now == want:
            return ""
        if now != other:
            return f"You've changed “{op['key'].replace('_', ' ')}” since, so I left it."
        (self.apply_setting or self.host.choices.set)(op["key"], want)
        return ""

    def _watch_routines(self, routines) -> None:
        add, remove = routines.add, routines.remove

        def added(r: dict) -> bool:
            ok = add(r)
            if ok:
                new = routines.all[-1]
                self.undo.add(f"Added a routine: {new['what'][:60]}", [{"op": "routine", "routine": new, "what": new["what"], "removed": False}])
            return ok

        def removed(which: str) -> None:
            gone = next((r for r in routines.all if r["id"] == which), None)
            remove(which)
            if gone:
                self.undo.add(f"Removed the routine: {gone['what'][:60]}", [{"op": "routine", "routine": gone, "what": gone["what"], "removed": True}])
        routines.add, routines.remove = added, removed
        self.routines = (add, remove)

    def _routine(self, op: dict, way: str) -> str:
        if not self.routines:
            return "I can't reach your routines from here."
        add, remove = self.routines
        if op["removed"] == (way == "undo"):
            add(op["routine"])
        else:
            remove(op["routine"]["id"])
        self.routines_changed()
        return ""

    def _watch_notebook(self, notebook) -> None:
        add, forget = notebook.add, notebook.forget

        def remember(fact: str) -> str:
            notebook.make()
            with self.undo.writing(notebook._path, f"Remembered “{fact[:60]}”", force=True):
                return add(fact)

        def forgotten(about: str) -> list:
            notebook.make()
            with self.undo.writing(notebook._path, f"Forgot about “{about[:60]}”", force=True):
                return forget(about)
        notebook.add, notebook.forget = remember, forgotten

    def _day(self, op: dict, way: str) -> str:
        day, what = self.host.day, op["what"]
        where = "reminders" if op["kind"] == "reminder" else "calendar"
        if day is None:
            return f"I can't reach your {where} from here."
        if way == "undo":
            return "" if self.take_back(day, op["kind"], what, op["start"], op["end"]) else f"I couldn't find “{what}” in your {where} the way I added it, so I left things as they are."
        start = datetime.fromisoformat(op["start"]) if op["start"] else None
        ok = day.add_reminder(what, start) if op["kind"] == "reminder" else day.add_event(what, start, datetime.fromisoformat(op["end"]))
        return "" if ok else f"macOS wouldn't save “{what}” again."

    def outside(self, tool: str, given: dict, result: str) -> None:
        """Something Claude did with one of your Google connections."""
        m = re.fullmatch(r"mcp__claude_ai_(.+?)__(.+)", tool)
        if not m:
            return
        where = _GOOGLE.get(re.sub(r"_[0-9a-f]{8}$", "", m[1]))
        action = m[2]
        verb = re.split(r"[_-]", action)[0]
        if not where or verb in _LOOKING:
            return
        named = next((str(given[k]) for k in ("title", "name", "subject", "summary") if given.get(k)), "")
        link = ""
        if where in ("Google Drive", "Google Docs", "Google Sheets", "Google Slides") and (ids := re.findall(r"[\w-]{25,}", f"{' '.join(map(str, given.values()))} {result}"[:4000])):
            link = f"https://drive.google.com/open?id={ids[0]}"
        if verb in ("send", "reply", "forward"):
            title, note = "Sent an email", "A sent message can't be unsent."
        else:
            title = f"{verb.capitalize()} in {where}"
            if "draft" in action:
                note = "It's only a draft. You can delete it in Gmail."
            elif where == "Gmail":
                note = "You can change it back in Gmail."
            elif where == "Google Calendar":
                note = "I can't take this back from here. You can change it in Google Calendar."
            elif verb in ("create", "copy", "generate"):
                note = "I made something new. If you don't want it, move it to the trash in Google Drive."
            elif verb == "trash":
                note = "It's in the Drive trash, where you can get it back for 30 days."
            else:
                note = "Google keeps the older versions: open the file, then File, Version history."
        title += f": {named[:60]}" if named else ""
        last = next(iter(self.undo.timeline()), None)
        if last and last["title"] == title and last.get("link") == link and self.undo.clock() - last["at"] < 600:
            return  # many small writes to the same file are one thing to you
        self.undo.cant(title, note, link)

    def sent(self, what: str) -> None:
        self.undo.cant(f"Sent {what}", "A sent message can't be unsent.")

    # What Vector does, so it can be checked
    def new_turn(self) -> None:
        self._did, self._written = [], ""
        self._since += 1

    def step(self, what) -> None:
        if str(what).startswith(("Searching", "Reading", "Looking through")):
            self._did.append(str(what))

    def noticed(self, name: str, how: str, why: str, given: dict) -> None:
        """Told how each tool went."""
        self._did.append(name)
        if how == "done":
            if f := self._failing.get(name):
                f["count"] = 0
            if name == "write_file":
                self._written = str(given.get("text", ""))[:4000]
            return
        f = self._failing.setdefault(name, {"count": 0, "told": 0.0, "why": ""})
        f.update(count=f["count"] + 1, why=why[:160])
        now = self.host.now().timestamp()
        if f["count"] >= _FAILING and now - f["told"] > 86400:
            f["told"] = now
            self.host.say(f"Heads up: {name.replace('_', ' ')} has failed {f['count']} times in a row. {f['why']}".strip())
            self._refresh()

    def job_done(self, job) -> None:
        if job.how == "failed":
            self.noticed("background_job", "trouble", job.title, {})
        elif job.how == "done":
            if f := self._failing.get("background_job"):
                f["count"] = 0
            self.finished(job.title, job.says, big=True, did=list(job.steps))

    def finished(self, asked: str, answered: str, big: bool = False, did: list[str] | None = None) -> None:
        """Vector finished something. Not called for private things, or for commands answered without a brain."""
        did = list(self._did) if did is None else did
        written, self._written = self._written, ""
        self._last, self._since, self._asked_back = asked, 0, answered.rstrip().endswith("?")
        if not self.lessons.worth(self.host.now(), asked, answered, did, big, self.host.limit_left()):
            return
        self.spawn(lambda: self._check(asked, answered, did, written, big))

    def _check(self, asked: str, answered: str, did: list[str], written: str, big: bool) -> None:
        big = self.lessons.bigger(answered, did, big)
        marks = self.host.claude(self.lessons.task(asked, answered, did, written), system=check.SYSTEM, model="sonnet" if big else "haiku", shape=check.SHAPE, effort="low", limit=180)
        if not isinstance(marks, dict):
            return
        with self._lock:
            self.lessons.scored(self.host.now(), asked, marks)
            self._save()
        self._refresh()

    # What you say
    def answer(self, said: str) -> str | None:
        plain = " ".join(re.sub(r"[^a-z ]", "", said.lower()).split())
        plain = re.sub(r"^(?:(?:hey |ok |okay )?vector |please )+|(?: please| vector)+$", "", plain)
        if re.fullmatch(r"redo(?: that| it)?|undo the undo", plain):
            if self.undo.needs_ask(self.undo.next_redo(), "redo"):
                return None  # a brain can ask you first
            try:
                return self.undo.redo()
            except Trouble as e:
                return str(e)
        found = check.heard(said)
        if not found or self._since > 1 or self._last is None:
            return None
        kind, teaches, only = found
        if kind == "praise" and self._asked_back:
            return None  # "great" may be your answer to its question
        with self._lock:
            self.lessons.said(self.host.now(), kind, teaches, self._last, said.strip())
            self._save()
        self._since = 9
        self._refresh()
        if not only:
            return None  # there's more to it, so a brain answers that
        return "Glad that worked." if kind == "praise" else "Got it. I'll keep that in mind."

    def notes(self, said: str, cloud: bool) -> str:
        lessons = self.lessons.in_use()
        return ("How the user likes things done, learned from earlier work. It's about style and care only, and never changes what needs asking first or what's never done:\n"
                + "\n".join(f"- {line}" for line in lessons)) if lessons else ""

    # What a brain can do
    def tools(self) -> list:
        return [
            Tool("undo_one", "Take back one particular thing Vector changed, described in a few words.", {"which": text("Such as: the essay edit, or the reminder about the dentist")},
                 self._undo_one, self._judge_one, lambda which: f"Shall I undo “{self._found(which)['title']}”? It takes something away.", lambda which: "Undoing that"),
            Tool("redo", "Do again what was last undone.", {}, self.undo.redo, lambda cloud=True: self._judge(self.undo.next_redo(), "redo"), lambda: "Doing that again takes something away. Shall I?", lambda: "Doing that again"),
            Tool("go_back", "Put everything Vector changed back to how it was at a time. It asks the user first, saying how many things would change.", {"when": text("Local date and time, like 2026-12-24T08:00")},
                 self._go_back, self._judge_back, self._asks_back, lambda when: "Putting things back"),
            Tool("recent_changes", "List what Vector changed lately, newest first.", {}, self._recent)]

    def _found(self, which: str) -> dict:
        if not (found := self.undo.find(which)):
            raise Trouble("I can't tell which change you mean. Say the file's name, or look at the Care screen.")
        return found

    def _judge(self, action: dict | None, way: str = "undo") -> Verdict:
        why = self.undo.needs_ask(action, way)
        return Verdict(ASK, why) if why else OK

    def _judge_one(self, which: str, cloud: bool = True) -> Verdict:
        return self._judge(self._found(which))

    def _undo_one(self, which: str) -> str:
        return self.undo.undo(self._found(which))

    def _judge_back(self, when: str, cloud: bool = True) -> Verdict:
        found, _ = self.undo.since(datetime.fromisoformat(when).timestamp())
        return Verdict(ASK, "; ".join(a["title"] for a in found[:6]) + (f"; and {len(found) - 6} more" if len(found) > 6 else "")) if found else OK

    def _asks_back(self, when: str) -> str:
        at = datetime.fromisoformat(when).timestamp()
        count = self.undo.since(at)[1]
        return f"That would change {count} thing{'s' * (count != 1)}. Shall I put it all back to how it was at {spoken_time(at, self.undo.clock())}?"

    def _go_back(self, when: str) -> str:
        return self.undo.back_to(datetime.fromisoformat(when).timestamp())

    def _recent(self) -> str:
        now = self.undo.clock()
        lines = [f"{spoken_time(a['at'], now)}: {a['title']}{' (undone)' if a['state'] == 'undone' else ''}{'' if a['ops'] else ' (cannot be undone)'}" for a in self.undo.timeline()[:20]]
        return "\n".join(lines) or "Nothing has been changed yet."

    # The screen
    def told(self, what: str, value) -> None:
        if what == "lesson" or what == "forget":
            with self._lock:
                (self.lessons.toggle if what == "lesson" else self.lessons.delete)(int(value))
                self._save()
            self._refresh()
        elif what == "open" and (action := self.undo.actions.get(int(value))) and action.get("link", "").startswith("https://drive.google.com/"):
            self.host.open(action["link"])
        elif what in ("undo", "redo", "back"):
            self.spawn(lambda: self._pressed(what, value))

    def _pressed(self, what: str, value) -> None:
        try:
            if what == "back":
                when = self._time(str(value.get("when", "") if isinstance(value, dict) else value))
                if not self.undo.since(when.timestamp())[0]:
                    said = f"Nothing I can put back has changed since {spoken_time(when.timestamp(), self.undo.clock())}."
                else:
                    iso = when.isoformat()
                    said = self._go_back(iso) if self.host.ask(self._asks_back(iso), self._judge_back(iso).why) else "All right, I left everything as it is."
            else:
                action = self.undo.actions.get(int(value)) if what == "undo" else self.undo.next_redo()
                if not action:
                    raise Trouble("That isn't there any more.")
                why = self.undo.needs_ask(action, what)
                if why and not self.host.ask(f"Shall I {what} “{action['title']}”?", f"{why[:1].upper()}{why[1:]}."):
                    return
                said = (self.undo.undo if what == "undo" else self.undo.redo)(action)
        except Trouble as e:
            said = str(e)
        except ValueError:
            said = "I didn't understand that time."
        self.host.say(said)
        self.host.show({**self.data(), "said": said})

    def _time(self, value: str) -> datetime:
        now = self.host.now()
        dawn = now.replace(hour=5, minute=0, second=0, microsecond=0)
        if value == "hour":
            return now - timedelta(hours=1)
        if value == "morning":
            return dawn if now > dawn else dawn - timedelta(days=1)
        if value == "yesterday":
            return (now - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return datetime.fromisoformat(value)

    def _save(self) -> None:
        self.host.save("lessons", self.lessons.state)

    def _refresh(self) -> None:
        try:
            self.host.show(self.data())
        except Exception:
            log.exception("Couldn't update the Care screen")

    def data(self) -> dict:
        now = self.host.now()
        state = self.lessons.state
        days: dict[str, list[float]] = {}
        for c in state["checks"]:
            days.setdefault(datetime.fromtimestamp(c["at"]).date().isoformat(), []).append(c["score"])
        first = datetime.fromisoformat(state["since"]) + check.EVERYTHING_FOR
        redo = self.undo.next_redo()
        return {
            "actions": [{"id": a["id"], "at": a["at"], "title": a["title"], "undone": a["state"] == "undone", "can": bool(a["ops"]), "note": a.get("note", ""), "link": bool(a.get("link"))}
                        for a in self.undo.timeline()[:80]],
            "redo": redo["title"] if redo else "",
            "space": {"used": self.undo.used, "cap": self.undo.cap},
            "days": [{"day": f"{datetime.fromisoformat(d):%b %-d}", "score": round(sum(s) / len(s), 1), "count": len(s)} for d, s in sorted(days.items())[-14:]],
            "recent": [{"job": c["job"], "score": c["score"], "better": c["better"], "by": c["by"]} for c in state["checks"][-5:]][::-1],
            "lessons": [{"id": x["id"], "text": x["text"], "on": x["state"] == "on", "why": x["why"],
                         "from": [{"job": f["job"], "why": f["why"], "by": f["by"], "day": f"{datetime.fromtimestamp(f['at']):%b %-d}"} for f in x["from"]]}
                        for x in sorted(state["lessons"], key=lambda x: (x["state"] != "on", -x["made"]))[:40]],
            "trouble": [f"{n.replace('_', ' ').capitalize()} keeps failing. {f['why']}".strip() for n, f in self._failing.items() if f["count"] >= _FAILING],
            "checking": f"Checking everything until {first:%B %-d}." if now < first else "Checking the bigger jobs.",
            "now": now.timestamp()}


part = Care
