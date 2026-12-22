"""Grades: exact grade maths, what-ifs, GPA, news of new scores, missing-work reminders, and the other StudentVUE pages.

The school login lives outside. Vector makes the calls and hands each reply to `took`. Until it does, the classes Vector
already has (host.courses) are used, which show grades but not missing work, grading periods and the rest.
What's kept in data/grades: the latest replies, the scores already seen, your GPA choices and the reminder counts.
"""
from __future__ import annotations

import re
import threading
import xml.etree.ElementTree as ET
from datetime import time
from fractions import Fraction

from ...hud.cards import named
from .. import Part
from . import gpa, maths, pxp
from .maths import Klass, Work, exact

GOALS = (Fraction("92.5"), Fraction("89.5"))             # an A, then an A-
AFTER_SCHOOL, EVENING, NIGHT = time(15, 30), time(19, 0), time(22, 0)
LAST_REMINDER = 4
READERS = {"Gradebook": pxp.gradebook, "Attendance": pxp.attendance, "StudentClassList": pxp.schedule, "GetStudentDocumentInitialData": pxp.documents}
NEED = re.compile(r"\bwhat (?:do|would|will|should) i (?:need|have to (?:get|score))\b", re.I)
ON_WORK = re.compile(r"\b(?:next|test|quiz|exam|final|lab|project|essay|homework|assignment)\b", re.I)
WANTED = re.compile(r"\b(?:for|get|keep|have|reach|stay at)\s+(?:(?:an?\s+)?(\d{2}(?:\.\d+)?|100)(?![\d.]| ?(?:points?|pts?)\b)|an?\s+([abcd])(?:\s*(\+|-)|\s+(plus|minus)\b)?(?![a-z0-9]))", re.I)
MY_GPA = re.compile(r"^(?:hey |ok |so )?(?:what(?: is| ?'?s)|tell me|show me|how(?: is| ?'?s))?\s*(?:my )?(?:current )?(?:weighted |unweighted )?gpa(?: right now| now| looking)?\s*[?.!]*$", re.I)


def _n(x) -> str:
    """"93", "92.5": a number as you'd write it."""
    return f"{round(float(x), 2):g}"


def _short(name: str) -> str:
    return name if len(name) <= 40 else name[:39].rstrip() + "…"


def _scored(w: Work) -> str:
    return f"{_n(w.score)} out of {_n(w.out_of)}"


class Grades(Part):
    name = "grades"
    about = re.compile(r"\b(?:grades?|gpa|report card|attendance|tard(?:y|ies)|absen(?:t|ces?)|missing (?:work|assignments?)|class schedule|what do i need)\b", re.I)
    rule = ("Grades: use grades_class to look at a class, grades_gpa for their GPA, and grades_what_if for any what-if or \"what do I need\" "
            "question, so you never work those sums out yourself. Their scale: A is 92.5 and up, A- 89.5, B+ 86.5, B 82.5, B- 79.5 and so on in "
            "three-point steps. AP adds 1 to the GPA and Honors 0.5. Their goal is an A in everything. Give attendance only if asked, without comment.")

    def __init__(self, host) -> None:
        super().__init__(host)
        self._lock = threading.RLock()
        self.replies: dict = host.load("replies", {})    # "Gradebook", "Gradebook:0", "Attendance"... -> the XML as text
        self.seen: dict = host.load("seen", {})
        self.choices: dict = host.load("choices", {})    # class -> {"level", "count"}
        self.missing: dict = host.load("missing", {"slot": "", "records": {}})
        self._read: dict[str, tuple[str, object]] = {}
        self._drawn = ""   # the classes Vector already had, as they were last time

    def start(self) -> None:
        self.host.every(60, self.tick)

    # What StudentVUE sent
    def took(self, method: str, root: ET.Element, period: int | None = None) -> None:
        """One reply from StudentVUE's web service. `period` is the grading period you asked for, or None if you didn't ask."""
        if method not in READERS or root.tag == "RT_ERROR" or (method == "Gradebook" and root.tag != "Gradebook"):
            return
        news: list = []
        with self._lock:
            try:
                page = READERS[method](root)
            except Exception:
                self.host.log.warning("Couldn't read StudentVUE's %s page", method, exc_info=True)
                return
            self.replies[method if period is None else f"{method}:{period}"] = ET.tostring(root, encoding="unicode")
            self.replies["checked"] = self.host.now().isoformat(timespec="minutes")
            self.host.save("replies", self.replies)
            if method == "Gradebook" and period is None:
                news = self._check(page["classes"], page["period"])
        self._tell(news)
        self.host.show(self.data())

    def other_periods(self) -> list[int]:
        """The grading periods besides this one, to ask for by number."""
        book = self._page("Gradebook")
        return [p["index"] for p in book["periods"] if p["name"] != book["period"]] if book else []

    def forget(self) -> None:
        """For when StudentVUE is disconnected or the login changes. Your GPA choices stay."""
        with self._lock:
            self.replies, self.seen, self.missing, self._read = {}, {}, {"slot": "", "records": {}}, {}
            for name, what in (("replies", self.replies), ("seen", self.seen), ("missing", self.missing)):
                self.host.save(name, what)
        self.host.show(self.data())

    def _page(self, key: str):
        text = self.replies.get(key)
        if not text:
            return None
        if self._read.get(key, ("",))[0] != text:
            try:
                self._read[key] = (text, READERS[key.split(":")[0]](ET.fromstring(text)))
            except Exception:
                self.host.log.warning("A saved %s page couldn't be read", key, exc_info=True)
                return None
        return self._read[key][1]

    def classes(self) -> list[Klass]:
        book = self._page("Gradebook")
        return book["classes"] if book else pxp.from_courses(self.host.courses or [])

    # News of new scores
    def tick(self) -> None:
        news: list = []
        moved = False
        with self._lock:
            if not self.replies.get("Gradebook") and (classes := self.classes()):
                drawn = repr(classes)
                moved, self._drawn = drawn != self._drawn, drawn
                if moved:
                    news += self._check(classes, "")
            news += self._remind()
        self._tell(news)
        if moved:
            self.host.show(self.data())

    def _tell(self, news: list) -> None:
        for line, card in news:
            self.host.say(line)
            self.host.pop(card)

    def _check(self, classes: list[Klass], period: str) -> list:
        """Compares with what was last seen. The first read is never news. Returns [(what to say, pop-up)]."""
        if not classes:
            return []
        known, news = self.seen.get("classes") or {}, []
        first = not known
        new_period = bool(period and self.seen.get("period") and period != self.seen["period"])
        for c in classes:
            old = known.get(c.name)
            grade = exact(c.grade)
            quiet = first or old is None
            old = old or {"grade": None, "warned": [], "work": []}
            before, warned = (None, []) if new_period else (old["grade"], old["warned"])
            entries, fresh = self._compare(old["work"], c.work)
            if not quiet:
                for i, (w, key, was) in enumerate(fresh):
                    news.append(self._score_news(c, w, key, was, exact(before), grade, last=i == len(fresh) - 1))
            if grade is not None:
                crossed = [g for g in GOALS if grade < g and str(g) not in warned]
                if crossed and not quiet:
                    news.append(self._drop_news(c, grade, max(crossed)))
                warned = [str(g) for g in GOALS if grade < g]
            known[c.name] = {"grade": c.grade if c.grade is not None else before, "warned": warned, "work": entries}
        self.seen = {"period": period or self.seen.get("period", ""), "classes": known}
        self.host.save("seen", self.seen)
        return news

    @staticmethod
    def _compare(old: list[dict], work: list[Work]) -> tuple[list[dict], list]:
        """What to remember now, and [(work, key, its old score or None)] for each score that's new or changed."""
        by_id = {e["id"]: e for e in old if e["id"]}
        by_key = {e["key"]: e for e in old}
        entries, fresh, times, used = [], [], {}, set()
        for w in work:
            times[name := f"{w.name}|{w.date}"] = times.get(f"{w.name}|{w.date}", 0) + 1
            key = f"{name}|{times[name]}"
            real = "" if re.fullmatch(r"w\d+", w.id) else w.id
            was = by_id.get(real)
            if was is None and (match := by_key.get(key)) and not (real and match["id"]):
                was = match
            if was is not None:
                used.add(id(was))
            graded = w.score is not None and not w.dropped
            entry = {"id": real or (was or {}).get("id", ""), "key": key, "s": str(w.score) if graded else (was or {}).get("s"), "o": str(w.out_of) if graded else (was or {}).get("o")}
            entries.append(entry)
            if graded and (was is None or was["s"] is None):
                fresh.append((w, key, None))
            elif graded and (was["s"], was["o"]) != (entry["s"], entry["o"]):
                fresh.append((w, key, Fraction(was["s"])))
        entries += [e for e in old if id(e) not in used and all(e["key"] != n["key"] for n in entries)]  # a score that vanishes and comes back isn't news
        return entries[:600], fresh

    def _score_news(self, c: Klass, w: Work, key: str, was: Fraction | None, before: Fraction | None, after: Fraction | None, last: bool) -> tuple[str, dict]:
        name, pct = _short(w.name), w.percent
        low = pct is not None and pct < Fraction("79.5")
        bad = low or (before is not None and after is not None and after < before - 1)
        if was is not None:
            line = f"{name} in {c.name} changed from {_n(was)} to {_scored(w)}."
        elif w.missing:
            line = f"{name} in {c.name} is marked missing and counts as {_scored(w)} for now."
        elif pct is None:
            line = f"You got {_n(w.score)} points of extra credit on {name} in {c.name}."
        elif low:
            line = f"{name} in {c.name} came back {_scored(w)}. That's a rough one, but one score isn't the whole story."
        elif pct >= GOALS[0]:
            line = f"Nice one: {_scored(w)} on {name} in {c.name}."
        else:
            line = f"New score: {_scored(w)} on {name} in {c.name}."
        note = ""
        if after is not None:
            moved = before is not None and abs(after - before) >= Fraction("0.05")
            note = f"{'Up' if after > before else 'Down'} from {gpa.shown(before)} to {gpa.shown(after)} ({gpa.letter(after)})" if moved else f"Your grade is {gpa.shown(after)} ({gpa.letter(after)})"
            if last:
                line += f" You're at {gpa.shown(after)}, {'up' if after > before else 'down'} from {gpa.shown(before)}." if moved else f" Your grade is {gpa.shown(after)}."
        return line, {"id": f"score:{c.name}:{key}", "kind": "number", "title": c.name, "value": f"{_n(w.score)}/{_n(w.out_of)}", "label": name, "note": note, "warn": bad, "stay": 20}

    def _drop_news(self, c: Klass, grade: Fraction, goal: Fraction) -> tuple[str, dict]:
        under, fix = "an A" if goal == GOALS[0] else "an A-", self._fix(c, goal)
        return (f"Heads up, {c.name} is at {gpa.shown(grade)}, under {under}. {fix}".strip(),
                {"id": f"drop:{c.name}", "kind": "number", "title": c.name, "value": gpa.shown(grade), "label": f"Under {under}", "note": fix, "warn": True, "stay": 25})

    @staticmethod
    def _perfect(c: Klass, goal, worth, kind: str, changes: list = []) -> int | None:
        """How many full-mark scores in a row would reach the goal."""
        for count in range(2, 13):
            more = [{"op": "add", "id": f"perfect{i}", "kind": kind, "score": worth, "out_of": worth} for i in range(count)]
            got = maths.changed(c, [*changes, *more])
            if got is not None and got >= goal:
                return count
        return None

    def _fix(self, c: Klass, goal: Fraction) -> str:
        """What gets it back."""
        need = maths.need(c, goal, 100)
        if need is None:
            return ""
        what = "test" if not need["kind"] or maths.TEST_WORDS.search(need["kind"]) else f"score in {need['kind']}"
        if need["percent"] <= 0:
            return "Your next score should bring it back."
        if need["percent"] <= 100:
            return f"You'd need {need['points']} on your next 100 point {what} to get back."
        count = self._perfect(c, goal, 100, need["kind"])
        return f"One 100 point {what} can't get it back, but {count} perfect ones would." if count else f"One 100 point {what} can't get it back. It'll take a run of strong scores."

    # Missing work
    def _remind(self) -> list:
        now, classes = self.host.now(), self.classes()
        if not classes:
            return []
        records = self.missing["records"]
        items = {f"{c.name}|{w.id}": (c, w) for c in classes for w in c.work if w.missing}
        here = {c.name for c in classes}
        gone = [k for k, r in records.items() if k not in items and not r.get("done") and k.split("|")[0] in here]
        for key in gone:
            del records[key]
        slot = "a" if AFTER_SCHOOL <= now.time() < EVENING else "b" if EVENING <= now.time() < NIGHT else ""
        slot = slot and f"{now:%Y-%m-%d} {slot}"
        due = []
        if slot and slot != self.missing["slot"]:
            for key, (c, w) in items.items():
                mark = [str(w.score), str(w.out_of), w.note, w.date]
                record = records.get(key)
                if record and record.get("done"):
                    continue
                if not record or record["sig"] != mark:
                    record = records[key] = {"sig": mark, "count": 0}
                record["count"] += 1
                due.append((c, w, record))
        if gone or due:
            if due:
                self.missing["slot"] = slot
            self.host.save("missing", self.missing)
        if not due:
            return []
        named_ = [f"{_short(w.name)} in {c.name}" for c, w, _ in due]
        if len(due) == 1:
            line = f"Reminder: StudentVUE still shows {named_[0]} as missing."
        else:
            listed = [*named_[:3], f"{len(named_) - 3} more"] if len(named_) > 3 else named_
            line = f"Reminder: StudentVUE still shows {len(due)} things as missing: {', '.join(listed[:-1])} and {listed[-1]}."
        finished = [(c, w, r) for c, w, r in due if r["count"] >= LAST_REMINDER]
        if finished:
            for _, _, record in finished:
                record["done"] = True
            self.host.save("missing", self.missing)
            self._remember(finished)
            line += " That's my last reminder about " + ("it" if len(due) == 1 else "the old ones" if len(finished) < len(due) else "them") + ". I saved it in memory."
        card = {"id": "grades:missing", "kind": "list", "title": "Missing work", "items": [{"text": w.name[:70], "side": c.name[:24]} for c, w, _ in due[:8]], "warn": True, "stay": 20}
        return [(line, card)]

    def _remember(self, finished: list) -> None:
        if self.host.mind is None:
            return
        today = self.host.now()
        facts = [f"“{_short(w.name)}” in {c.name} was still marked missing on {today:%b} {today.day}. I reminded you {LAST_REMINDER} times, then stopped." for c, w, _ in finished]
        self.host.mind.learn([{"name": "Missing work", "kind": "note", "branch": "School", "about": "Work StudentVUE still marked as missing after my reminders.", "facts": facts}], source="school")

    # The screen
    def data(self) -> dict | None:
        with self._lock:
            classes = self.classes()
            attendance, schedule, documents = self._page("Attendance"), self._page("StudentClassList"), self._page("GetStudentDocumentInitialData")
            if not (classes or attendance or schedule or documents):
                return None
            rows = [self._class_data(c) for c in classes]
            return {"classes": rows, "gpa": gpa.gpa([(c.name, c.grade) for c in classes], self.choices), "periods": self._periods(classes),
                    "attendance": attendance, "schedule": schedule or [], "documents": documents or [], "checked": self.replies.get("checked", "")}

    def _class_data(self, c: Klass) -> dict:
        level, counted = gpa.setting(c.name, self.choices)
        number = lambda x: None if x is None else float(x)
        newest = sorted(c.work, key=lambda w: w.date, reverse=True)
        return {"name": c.name, "teacher": c.teacher, "period": c.period, "room": c.room, "grade": c.grade, "level": level, "count": counted,
                "weighted": maths.weighted(c.kinds), "trend": self._trend(c),
                "kinds": [{"name": k.name, "weight": float(k.weight), "got": float(k.got), "possible": float(k.possible)} for k in c.kinds],
                "work": [{"id": w.id, "name": w.name, "kind": w.kind, "date": w.date, "score": number(w.score), "out_of": number(w.out_of),
                          "dropped": w.dropped, "missing": w.missing, "note": w.note} for w in newest]}

    @staticmethod
    def _trend(c: Klass, most: int = 10) -> list[float]:
        """The grade after each dated score, ending on what StudentVUE says now."""
        kinds = [maths.replace(k, got=Fraction(0), possible=Fraction(0)) for k in c.kinds]
        by_weight, out = maths.weighted(c.kinds), []
        for w in sorted((w for w in c.work if w.counts and w.date), key=lambda w: w.date):
            maths._count(kinds, w, 1)
            if (grade := maths.grade(kinds, by_weight)) is not None:
                out.append(round(float(grade), 2))
        if c.grade is not None:
            out = [*out[:-1], c.grade]
        return out[-most:]

    def _periods(self, current: list[Klass]) -> list[dict]:
        book = self._page("Gradebook")
        out = []
        for p in book["periods"] if book else []:
            here = p["name"] == book["period"]
            page = None if here else self._page(f"Gradebook:{p['index']}")
            classes = current if here else page["classes"] if page else None
            out.append({"name": p["name"], "start": p["start"], "end": p["end"], "current": here,
                        "gpa": None if classes is None else gpa.gpa([(c.name, c.grade) for c in classes], self.choices),
                        "classes": None if classes is None else [{"name": c.name, "grade": c.grade} for c in classes if c.grade is not None]})
        return out

    def told(self, what: str, value) -> None:
        if what not in ("level", "count") or not isinstance(value, dict) or not value.get("name"):
            return
        with self._lock:
            mine = self.choices.setdefault(str(value["name"]), {})
            if what == "level" and value.get("level") in gpa.BONUS:
                mine["level"] = value["level"]
            elif what == "count":
                mine["count"] = bool(value.get("count"))
            self.host.save("choices", self.choices)
        self.host.show(self.data())

    # Out loud, and for Claude
    def _find(self, classes: list[Klass], said: str) -> Klass | None:
        return next((c for c in classes if c.name.lower() == said.strip().lower()), None) or named(classes, said)

    def _lost(self, classes: list[Klass]) -> str:
        return f"I can't tell which class that is. They have: {', '.join(c.name for c in classes) or 'none connected yet'}."

    def _gpa(self) -> dict | None:
        return gpa.gpa([(c.name, c.grade) for c in self.classes()], self.choices)

    def answer(self, text: str) -> str | None:
        said = text.strip().replace("’", "'")
        if MY_GPA.match(said):
            mine = self._gpa()
            return f"Your weighted GPA is {mine['weighted']}. Unweighted, it's {mine['unweighted']}." if mine else None
        goal = WANTED.search(said)
        if not (NEED.search(said) and goal and ON_WORK.search(said)):
            return None
        c = self._find(self.classes(), said)
        if c is None:
            return None
        if goal[1]:
            target, called = exact(goal[1]), f"{_n(goal[1])}%"
        else:
            letter = goal[2].upper() + (goal[3] or {"plus": "+", "minus": "-"}.get((goal[4] or "").lower(), ""))
            target = next((low for low, name, _ in gpa.SCALE if name == letter), None)
            called = f"{'an' if letter[0] == 'A' else 'a'} {letter}"
        if target is None:
            return None
        worth = int(found[1]) if (found := re.search(r"\b(\d{1,4})[ -]?(?:points?|pts?)\b", said, re.I)) else 100
        kind = next((k.name for k in c.kinds if k.name and re.search(rf"\b{re.escape(k.name.lower().rstrip('s')[:4])}", said, re.I)), "")
        return self._needed(c, target, called, worth, kind)

    def _needed(self, c: Klass, target, called: str, worth, kind: str, changes: list = []) -> str | None:
        need = maths.need(c, target, worth, kind, changes)
        if need is None:
            return f"{c.name} has no scores that would move it that way yet."
        what = f"{_n(worth)} point " + ("test" if not need["kind"] or maths.TEST_WORDS.search(need["kind"]) else f"score in {need['kind']}")
        if need["percent"] <= 0:
            return f"Any score on the next {what} leaves {c.name} at {called} or better."
        if need["percent"] <= 100:
            return f"You need {need['points']} out of {_n(worth)} ({need['percent']}%) on the next {what} in {c.name} for {called}."
        count = self._perfect(c, target, worth, need["kind"], changes)
        return f"For {called} in {c.name} you'd need {need['percent']}% on the next {what}, so one score can't do it." + (f" {count} perfect ones would." if count else "")

    def _summary(self, c: Klass) -> str:
        level, counted = gpa.setting(c.name, self.choices)
        now = f"{gpa.shown(exact(c.grade))} ({gpa.letter(exact(c.grade))})" if c.grade is not None else "no grade yet"
        return f"{c.name}: {now}, {({'ap': 'AP', 'honors': 'Honors', 'regular': 'regular'})[level]}{'' if counted else ', left out of GPA'}"

    def tool_class(self, class_name: str) -> str:
        classes = self.classes()
        c = self._find(classes, class_name)
        if c is None:
            return self._lost(classes)
        by_weight = maths.weighted(c.kinds)
        lines = [self._summary(c) + (f", with {c.teacher}" if c.teacher else "")]
        kinds = [f"{k.name}{f' {_n(k.weight)}%' if by_weight else ''} ({_n(k.got)}/{_n(k.possible)})" for k in c.kinds if k.name]
        lines.append(("Weighted by kind of work: " if by_weight else "Every point counts the same. ") + ", ".join(kinds))
        for w in sorted(c.work, key=lambda w: w.date, reverse=True)[:40]:
            score = _scored(w) if w.score is not None else f"not graded yet, out of {_n(w.out_of)}" if w.out_of is not None else "not graded yet"
            flags = (", dropped" if w.dropped else "") + (", MISSING" if w.missing else "") + (f", note: {w.note[:80]}" if w.note else "")
            lines.append(f"- {w.name} [{', '.join(x for x in (w.kind, w.date) if x)}]: {score}{flags}")
        return "\n".join(lines)

    def tool_gpa(self) -> str:
        classes, mine = self.classes(), self._gpa()
        if not mine:
            return "No class grades are in yet."
        return (f"GPA: weighted {mine['weighted']}, unweighted {mine['unweighted']}, from {mine['counted']} classes.\n"
                + "\n".join(self._summary(c) for c in classes if c.grade is not None))

    def tool_what_if(self, class_name: str, changes: list | None = None, goal: float | None = None, worth: float = 100, kind: str = "") -> str:
        classes = self.classes()
        c = self._find(classes, class_name)
        if c is None:
            return self._lost(classes)
        real, todo = maths.grade(c.kinds), []
        kinds = [k.name for k in c.kinds]
        match = lambda said: next((k for k in kinds if k.lower() == said.lower()), None) or next((k for k in kinds if said and said.lower()[:4] in k.lower()), None)
        for i, change in enumerate(changes or []):
            change = dict(change)
            if change.get("kind"):
                found = match(str(change["kind"]))
                if found is None:
                    return f"{c.name} counts these kinds of work: {', '.join(kinds)}. Ask which one."
                change["kind"] = found
            if change.get("op") == "add":
                change["id"] = f"new{i}"
            elif change.get("op") in ("edit", "delete") and not any(w.id == str(change.get("id")) for w in c.work):
                hit = [w for w in c.work if w.name.lower() == str(change.get("name", "")).lower()]
                if len(hit) != 1:
                    return f"I can't find one score in {c.name} called {change.get('name', '')!r}. Look at the class to get its exact name."
                change["id"] = hit[0].id
            todo.append(change)
        if real is None and c.grade is None and not todo:
            return f"{c.name} has no scores to work from yet."
        reported = exact(c.grade)
        now = reported if reported is not None else real
        out = [f"{c.name} is {gpa.shown(now)} ({gpa.letter(now)}) now." if now is not None else f"{c.name} has no grade yet."]
        if reported is not None and real is not None and abs(real - reported) > Fraction("0.05"):
            out.append(f"From the points alone it works out to {gpa.shown(real)}.")
        if todo:
            then = maths.changed(c, todo)
            out.append(f"With those changes it would be {gpa.shown(then)} ({gpa.letter(then)})." if then is not None else "With those changes nothing would be left to grade.")
        if kind:
            kind = match(kind) or kind
        for target in [exact(goal)] if goal else [] if todo else GOALS:
            out.append(self._needed(c, target, f"{_n(target)}%", worth or 100, kind, todo))
        return " ".join(out)

    def tools(self) -> list:
        from ...hands.toolbox import Tool, text
        which = text("The class, as they call it")
        change = {"type": "object", "properties": {"op": {"type": "string", "enum": ["add", "edit", "delete", "weight"]}, "name": text("The score's name, for edit and delete"),
                  "kind": text("Kind of work, such as Tests"), "score": {"type": "number"}, "out_of": {"type": "number"}, "weight": {"type": "number", "description": "New percent weight"}}, "required": ["op"]}
        return [Tool("grades_class", "One class in detail: its grade, weights and every score.", {"class_name": which}, self.tool_class, steps=lambda **_: "Looking at your grades"),
                Tool("grades_gpa", "Their weighted and unweighted GPA, and every class grade.", {}, self.tool_gpa, steps=lambda **_: "Working out your GPA"),
                Tool("grades_what_if", "Exactly how a class grade would change, and the score needed to reach a goal. Changes stack in order; none of them are real.",
                     {"class_name": which, "changes": {"type": "array", "items": change}, "goal": {"type": "number", "description": "A percent to reach"},
                      "worth": {"type": "number", "description": "Points the next piece of work is worth, normally 100"}, "kind": text("Kind of the next piece of work")},
                     self.tool_what_if, steps=lambda **_: "Working out your grade", optional=("changes", "goal", "worth", "kind"))]

    def notes(self, text: str, cloud: bool) -> str:
        out = []
        if mine := self._gpa():
            out.append(f"GPA on their scale: weighted {mine['weighted']}, unweighted {mine['unweighted']}.")
            out += [self._summary(c) for c in self.classes() if c.grade is not None]
        if missing := [f"{w.name} ({c.name})" for c in self.classes() for w in c.work if w.missing]:
            out.append("StudentVUE marks as missing: " + "; ".join(missing[:12]))
        if re.search(r"attendance|tard|absen", text, re.I) and (went := self._page("Attendance")):
            out.append("Attendance: " + ", ".join(f"{n} {k}" for k, n in went["totals"].items()) + ". "
                       + "; ".join(f"{d['date']}: " + ", ".join(f"period {m['period']} {m['status']}" for m in d["marks"]) for d in went["days"][:8]))
        if "schedule" in text.lower() and (rows := self._page("StudentClassList")):
            out.append("Class schedule: " + "; ".join(f"period {r['period']} {r['course']}, room {r['room']}, {r['teacher']}" for r in rows))
        return "\n".join(out)

    def cards(self, text: str) -> list[dict]:
        if "gpa" not in text.lower() or not (mine := self._gpa()):
            return []
        return [{"id": "gpa", "kind": "number", "title": "GPA", "value": mine["weighted"], "label": "Weighted", "note": f"Unweighted {mine['unweighted']}", "stay": 14}]


part = Grades
