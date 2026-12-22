"""Assignments: from the instructions to a checked document the student can use.

    words.py    checks quotes, citations and counts, with no AI
    paper.py    makes the Word file
    library.py  reads pages, files and Schoology. It can't press buttons or send forms
    asks.py     what Claude is asked, and the shape of its answers
    job.py      the eight steps, saved after each one
    __init__.py what the rest of Vector sees: the tools, the screen, and when things start

The student always turns things in themself. There is no code here that can.
"""
from __future__ import annotations

import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from threading import Event, RLock

from ...core.choices import read_file
from ...hands import safety
from ...hands.mac import Trouble
from ...hands.toolbox import Tool, text
from .. import Part
from . import asks, job, library, words
from .job import STAGES, Job

NOT_WORK = re.compile(r"\b(?:test|quiz|exam|midterm|final exam|no school|holiday|break|field trip|picture day|reminder|office hours)\b", re.I)
KIND = r"(?:essay|paper|assignment|homework|project|report|lab|worksheet|presentation|slideshow|slides|story|poem|speech|draft)"
_HOW = re.compile(rf"\b(?:how(?: is|s|'s|’s) (?:my|the) (?P<a>.*?\b{KIND}) (?:coming|going|doing|looking)|(?:is|are) (?:my|the) (?P<b>.*?\b{KIND}) (?:done|ready|finished)|how far along is (?:my|the) (?P<c>.*?\b{KIND}))\b", re.I)
_DO = re.compile(rf"^(?:please |vector,? |hey vector,? |can you |could you )*(?P<do>start(?: on| working on)?|begin|work on|continue|carry on with|resume|keep working on|pause|stop working on|open|show me|pull up) (?:my |the |that )?(?P<what>.*?\b{KIND})(?: please)?[.!?]*$", re.I)
_YES = re.compile(r"^(?:yes|yeah|yep|yup|sure|ok(?:ay)?|go ahead|go for it|do it|sounds good|looks good|perfect|great|that works|that's fine|start writing|let's do it)(?:[ ,.!]+(?:please|vector|go ahead|sounds good|looks good|do it|that works|thanks))*[.! ]*$", re.I)
_CHANGE = re.compile(r"^(?:no\b|not quite|actually|change|instead|make it|can (?:you|we|it)|i(?:'d| would) rather|i want|focus on|use )", re.I)
LOOK_EVERY = 20 * 60
FIRST = {"name": "", "schoology": library.SCHOOLOGY, "libraries": [], "seen": None}


class Work(Part):
    name = "work"
    about = re.compile(rf"\b(?:assignments?|homework|{KIND}s?|rubric|draft|works cited|sources?|due|turn in|schoology)\b", re.I)
    rule = ("Assignments: you can take a school assignment from its instructions to a checked document, in the background. Use assignment_start when the user gives you one (words, a link, a file, or its name on Schoology), "
            "assignment_list to see how each is going, assignment_answer when they answer something only they know, and assignment_change for an idea or a change. Say back the check-in in a sentence or two. "
            "You never submit, turn in or mark schoolwork as done: they always do that themself. If the instructions say no AI, tell them once and let them decide. Never offer to make writing pass an AI detector.")

    def __init__(self, host) -> None:
        super().__init__(host)
        self.lock = RLock()
        self.settings = {**FIRST, **(host.load("settings", {}) or {})}
        self.library = library.Library(host.browser)
        self.all: dict[str, dict] = {}
        for path in sorted((host.data / "assignments").glob("*.json")) if (host.data / "assignments").is_dir() else []:
            a = host.load(f"assignments/{path.stem}")
            if isinstance(a, dict) and a.get("stage") in STAGES:
                self.all[path.stem] = a
        self._running: dict[str, Event] = {}
        self._asked_at = 0.0       # when the last check-in was said, so a quick "yes" goes to it
        self._asked = ""
        self._looked = float("-inf")
        self._see = ""             # the one to show on screen, after pressing "Look at it" on a pop-up

    # Starting
    def start(self) -> None:
        self.host.every(60, self.tick)

    def tick(self) -> None:
        """Looks for new assignments now and then, and carries on with whatever can carry on. One at a time, soonest due first."""
        if time.monotonic() - self._looked > LOOK_EVERY:
            self._looked = time.monotonic()
            self.look_for_new()
        if self._running:
            return
        now, left = self.host.now(), self.host.limit_left()
        if left is not None and left < job.ENOUGH:
            return
        ready = [a for a in self.all.values() if (a["status"] == "done" and job.late(a)) or a["stage"] != "done" and (a["status"] in ("working", "limit", "go") or (a["status"] in ("plan", "trouble") and a["until"] and datetime.fromisoformat(a["until"]) <= now))]
        if ready:
            self.go(min(ready, key=lambda a: (a["due"] or "9999", a["added"]))["id"])

    def look_for_new(self) -> None:
        """What's on Schoology's calendar. The first time, it only lists what's there. After that, anything new is started right away."""
        found = self.host.assignments
        if not found:
            return
        key = lambda w: f"{re.sub(r'[^a-z0-9]', '', w.name.lower())}|{w.due or ''}"
        first, seen = self.settings["seen"] is None, set(self.settings["seen"] or [])
        for w in found:
            if key(w) in seen:
                continue
            seen.add(key(w))
            if NOT_WORK.search(w.name) and not re.search(rf"\b{KIND}\b", w.name, re.I):
                continue
            a = self._new(w.name, due=f"{w.due}" if w.due else "", posted=True)
            a["from"] = [{"kind": "schoology", "where": w.name, "name": "Schoology", "text": ""}]
            a["status"], a["words"] = ("new", "Press Start when you want me to begin") if first else ("go", "Next in line")
            self.keep(a)
            if not first:
                self.host.say(f"“{w.name}” was just posted. I'm starting on it.")
        self._set("seen", sorted(seen)[-400:])

    def _new(self, title: str, course: str = "", due: str = "", posted: bool = False) -> dict:
        with self.lock:
            base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or "assignment"
            id = next(x for x in (base, *(f"{base}-{n}" for n in range(2, 999))) if x not in self.all)
            self.all[id] = job.new(id, title, self.host.now(), course, due, posted)
            return self.all[id]

    def take(self, what: str, title: str = "", course: str = "", id: str = "", go: bool = True) -> dict:
        """Instructions as words, a link or a file. `id` adds them to one that's already listed."""
        what = what.strip().strip("'\"") if "\n" not in what else what.strip()
        a = self.all.get(id) or self._new(title.strip()[:90] or "New assignment", course)
        with self.lock:
            a["from"] = [x for x in a["from"] if x.get("text")] + [{**self._item(what), "fresh": True}]  # later on, "fresh" makes it read and plan again. Sources and drafts are kept
            a["log"].append({"at": self.host.now().isoformat(timespec="minutes"), "what": "You gave me the instructions"})
        self.keep(a)
        if go:
            self.go(a["id"])
        return a

    @staticmethod
    def _item(what: str) -> dict:
        if re.fullmatch(r"https?://\S+", what):
            google = library.GOOGLE.match(what)
            return {"kind": "google" if google else "web", "where": what, "name": "Google file" if google else "Web page", "text": ""}
        if len(what) < 400 and "\n" not in what and re.match(r"(?:/|~/)", what) or re.fullmatch(r"[\w ./()'-]{1,200}\.(?:pdf|docx?|pptx?|txt|rtf|pages|jpe?g|png|heic|md)", what, re.I):
            return {"kind": "file", "where": what, "name": Path(what).name, "text": ""}
        return {"kind": "text", "where": "", "name": "What you gave me", "text": what[:120_000]}

    def go(self, id: str) -> bool:
        a = self.all.get(id)
        with self.lock:
            if a is None or id in self._running:
                return False
            stop = self._running[id] = Event()

        def work(report, cancel) -> str | None:
            try:
                return Job(self, a, report, cancel, stop).run()
            finally:
                with self.lock:
                    self._running.pop(id, None)
                self._show()
        self.host.background(self.called(a).capitalize(), work)
        return True

    def pause(self, id: str) -> None:
        if stop := self._running.get(id):
            stop.set()
        elif a := self.all.get(id):
            a["status"], a["words"] = "paused", "Paused. Press Start to carry on"
            self.keep(a)

    # Saving
    def keep(self, a: dict) -> None:
        with self.lock:
            self.host.save(f"assignments/{a['id']}", a)
        self._show()

    def _show(self) -> None:
        self.host.show(self.data())

    def _set(self, key: str, value) -> None:
        with self.lock:
            self.settings[key] = value
            self.host.save("settings", self.settings)

    # Names and places
    def called(self, a: dict) -> str:
        title = a["title"].strip()
        return f"your {asks.NAMES.get(a['kind'], 'assignment')}" if title in ("", "New assignment") else f"“{title}”"

    def course(self, name: str):
        """The student's own class that this name means, from StudentVUE."""
        want = {w for w in re.findall(r"[a-z0-9]+", name.lower()) if w not in ("ap", "honors", "the", "of", "and", "class")}
        fits = lambda c: len(want & set(re.findall(r"[a-z0-9]+", c.name.lower())))
        best = max(self.host.courses, key=fits, default=None)
        return best if best is not None and want and fits(best) else None

    def last_name(self) -> str:
        return self.settings["name"].split()[-1] if self.settings["name"].split() else ""

    @staticmethod
    def safe(name: str) -> str:
        return " ".join(re.sub(r"[/\\:*?\"<>|\x00-\x1f]", " ", name).split()).strip(". ")[:80] or "Untitled"

    def file_name(self, a: dict) -> str:
        """name-class-assignment"""
        return "-".join(self.safe(x).replace("-", " ") for x in (self.settings["name"] or "My", a["course"] or "Class", a["title"]))

    def folder(self, a: dict) -> Path:
        return self.host.data / "papers" / self.safe(a["course"] or "Other")

    def heading(self, a: dict) -> list[str]:
        return [self.settings["name"] or "[Your name]", a["teacher"] or "[Your teacher's name]", a["course"] or "[Class]", words.mla_day(self.host.now().date())]

    def style(self) -> str:
        """How the student writes for school, if the people part has worked it out. Nothing about their emails or texts is ever taken from there."""
        got = read_file(self.host.data.parent / "people" / "style.json", None)
        one = (got.get("kinds") or {}).get("school") if isinstance(got, dict) else None
        if not isinstance(one, dict):
            return ""
        out = [str(x) for x in one.get("about") or []]
        if one.get("fixes"):
            out.append("They corrected this themselves, so it comes first: " + " ".join(map(str, one["fixes"])))
        examples = [str(x.get("text", ""))[:1_800] for x in one.get("examples") or [] if isinstance(x, dict)][:3]
        if examples:
            out.append("Real examples of their writing. Copy how they sound, never what they say:\n" + "\n---\n".join(examples))
        return "\n".join(out)[:9_000]

    # Talking to the student
    def check_in(self, a: dict) -> None:
        open_ = [g["question"] for g in a["gaps"] if not g["answer"]]
        lines = [f"I've planned {self.called(a)}. {a['plan']['summary']}"]
        if a["no_ai"]:
            lines.append(f"One thing: the instructions say “{a['no_ai'].rstrip('.')}.” That's between you and your teacher, so I won't start writing until you say so.")
        if a["idea_problem"]:
            lines.append(f"Your idea could lose points. {a['idea_problem']} {a['idea_fix']}")
        if a["rubric"]["by"] == "Vector":
            lines.append("I didn't find a rubric, so I made one. Did your teacher give you one somewhere else?")
        if open_:
            lines.append(f"I also need to know: {open_[0]}")
        lines.append("Does that sound good?")
        self._asked, self._asked_at = a["id"], self.host.now().timestamp()
        self.host.say(" ".join(lines))
        self.host.pop({"id": f"work-{a['id']}", "kind": "text", "title": "Your plan", "corner": a["course"], "big": a["title"], "text": " ".join(lines[1:-1]) or a["plan"]["summary"],
                       "buttons": [{"text": "Go ahead", "do": "plan_ok", "value": a["id"], "main": True}, {"text": "Look at it", "do": "look", "value": a["id"]}]})

    def ready(self, a: dict) -> str:
        """The last check-in: the score, what's left for the student, and a link."""
        doc, picked = a["documents"][-1], job.picked(a)
        waiting = self.waiting(a)
        whose = "your teacher's rubric" if a["rubric"]["by"] == "teacher" else "the rubric I made"
        lines = [f"{self.called(a)[:1].upper()}{self.called(a)[1:]} is ready."]
        lines.append(f"It scores {picked[0]['score']:g} out of {picked[0]['of']:g} on {whose}." if len(picked) == 1 else f"There are three versions, and they score {', '.join(f'{v["score"]:g}' for v in picked)} on {whose}. Pick the one you like.")
        if waiting:
            lines.append(f"{len(waiting)} spot{'' if len(waiting) == 1 else 's'} need{'s' if len(waiting) == 1 else ''} you: {waiting[0]['question']}")
        if a["idea_problem"]:
            lines.append(f"Your idea could still lose points. {a['idea_problem']} {a['idea_fix']}")
        if a["want"] > len(a["sources"]):
            lines.append(f"I could only confirm {len(a['sources'])} of {a['want']} sources.")
        if a["left_out"]:
            lines.append("I left out some quotes I couldn't confirm.")
        if not doc["link"]:
            lines.append("I couldn't make it in Google Drive, so it's a Word file on this Mac.")
        lines.append("Read it, make it yours, and turn it in when you're happy with it.")
        self.host.pop({"id": f"work-{a['id']}", "kind": "text", "title": "Ready for you", "corner": a["course"], "big": a["title"], "text": " ".join(lines[1:-1]),
                       "buttons": [{"text": "Open it", "do": "open", "value": a["id"], "main": True}, {"text": "See the scores", "do": "look", "value": a["id"]}]})
        return " ".join(lines)

    def waiting(self, a: dict) -> list[dict]:
        """Questions only the student can answer. Once there's a draft, only the ones that are really in it."""
        used = {q for v in job.picked(a) for q in words.gaps(v["body"])}
        return [g for g in a["gaps"] if not g["answer"] and (not a["versions"] or g["question"] in used)]

    # What the student decides
    def plan_ok(self, id: str) -> None:
        a = self.all[id]
        a["checkin"]["answer"] = a["checkin"]["answer"] or "yes"
        self._note(a, "You said the plan is good")
        self.host.drop(f"work-{id}")
        self._on(a)

    def change(self, id: str, what: str) -> None:
        """An idea or a change. Before the draft it changes the plan, and after it the draft."""
        a = self.all[id]
        with self.lock:
            if a["versions"]:
                a["asks"].append(what.strip()[:2_000])
            else:
                a["ideas"].append(what.strip()[:2_000])
                a["replan"], a["checkin"]["answer"] = bool(a["plan"]), "change" if a["plan"] else a["checkin"]["answer"]
        self._note(a, f"You asked: {what.strip()[:160]}")
        self.host.drop(f"work-{id}")
        self._on(a)

    def answered(self, id: str, gap: str, answer: str) -> bool:
        a, answer = self.all[id], answer.strip()
        g = next((g for g in a["gaps"] if g["id"] == gap), None)
        if g is None or not answer:
            return False
        g["answer"] = answer[:4_000].replace("[[", "(").replace("]]", ")")
        self._note(a, f"You answered: {g['question']}")
        self._on(a)
        return True

    def give_rubric(self, id: str, what: str) -> None:
        a = self.all[id]
        item = self._item(what.strip())
        if a["plan"] is None:
            a["from"].append({**item, "name": "Rubric", "fresh": True})
        else:
            a["new_rubric"] = item
        self._note(a, "You gave me the rubric")
        self._on(a)

    def choose(self, id: str, n: int) -> None:
        a = self.all[id]
        if 0 <= n < len(a["versions"]) and a["chosen"] != n:
            a["chosen"] = n
            if a["stage"] == "done":
                a["stage"] = "document"     # a clean document with only that one
            self._note(a, f"You picked version {n + 1}, {a['versions'][n]['name']}")
            self._on(a)

    def _note(self, a: dict, what: str) -> None:
        a["log"].append({"at": self.host.now().isoformat(timespec="minutes"), "what": what})
        self.keep(a)

    def _on(self, a: dict) -> None:
        """Carries on after something came in, unless the student paused it or never started it."""
        if a["status"] not in ("paused", "new", "nothing") and a["from"] and not (a["status"] == "you" and a["stage"] == "read"):
            self.go(a["id"])

    def open_document(self, a: dict) -> str:
        if not a["documents"]:
            return f"There's no document for {self.called(a)} yet. {self.state(a)}"
        doc = a["documents"][-1]
        self.host.open(doc["link"] or doc["file"])
        return f"Here's {self.called(a)}."

    # Pressed on the screen or on a pop-up
    def told(self, what: str, value) -> None:
        given = value if isinstance(value, dict) else {"id": value}
        id, said = str(given.get("id") or ""), str(given.get("text") or "").strip()
        a = self.all.get(id)
        if what == "add":
            if said:
                self.take(said, str(given.get("title") or ""), str(given.get("course") or ""), id if a else "")
        elif what == "name":
            self._set("name", " ".join(said.split())[:60])
            self._show()
        elif what == "schoology" and safety.web(said) and said.startswith("https://"):
            self._set("schoology", said)
        elif what == "library":
            self.add_library(str(given.get("title") or ""), said)
        elif what == "drop_library":
            self._set("libraries", [x for x in self.settings["libraries"] if x["url"] != str(value)])
            self._show()
        elif what == "sign_in" and self.host.browser is not None:
            self.host.browser.show()
        elif a is None:
            return
        elif what == "look":
            self._see = id
            self._show()
            self._see = ""
        elif what == "start":
            a["fails"] = 0
            if a["status"] == "nothing":
                a["kind"], a["stage"] = "other", "rubric"
            self.go(id)
        elif what == "pause":
            self.pause(id)
        elif what == "open":
            self.open_document(a)
        elif what == "plan_ok":
            self.plan_ok(id)
        elif what == "change" and said:
            self.change(id, said)
        elif what == "answer":
            self.answered(id, str(given.get("gap") or ""), said)
        elif what == "rubric" and said:
            self.give_rubric(id, said)
        elif what == "choose" and str(given.get("n", "")).isdigit():
            self.choose(id, int(given["n"]))
        elif what == "open_draft":
            if d := next((d for d in a["drafts"] if str(d["n"]) == str(given.get("n"))), None):
                self.host.open(d["file"])
        elif what == "open_source":
            if s := next((s for s in a["sources"] if str(s["n"]) == str(given.get("n"))), None):
                self.host.open(s["url"])

    def add_library(self, name: str, url: str) -> str:
        if not url.startswith("https://") or not safety.web(url):
            return "I need the database's full web address, starting with https."
        self._set("libraries", [*(x for x in self.settings["libraries"] if x["url"] != url), {"name": name.strip()[:40] or "School database", "url": url}][:8])
        self._show()
        return f"I'll look in {name or 'it'} first from now on, as long as you're signed in to it in my browser window."

    # Out loud
    def find(self, said: str) -> list[dict]:
        """The assignments someone means. More than one if it isn't clear."""
        want = {w for w in re.findall(r"[a-z0-9]+", said.lower()) if len(w) > 2 or w in ("us", "pe")} - {"the", "and", "for", "that", "this", "new", "assignment", "homework", "draft", "class"}
        live = [a for a in self.all.values() if self.fresh(a)]
        fits = lambda a: sum(1 for w in want if any(x == w or (len(w) > 3 and x.startswith(w[:5])) for x in re.findall(r"[a-z0-9]+", f"{a['title']} {a['course']} {a['kind']}".lower())))
        if not want:
            busy = [a for a in live if a["status"] != "new"] or live
            return busy if len(busy) < 2 else sorted(busy, key=lambda a: a["due"] or "9999")
        best = max(map(fits, live), default=0)
        return [a for a in live if best and fits(a) == best]

    def fresh(self, a: dict) -> bool:
        try:
            old = date.fromisoformat(a["due"]) if a["due"] else datetime.fromisoformat(a["added"]).date()
        except ValueError:
            return True
        return self.host.now().date() - old <= timedelta(days=14)

    def state(self, a: dict) -> str:
        """One or two short sentences about how it's going."""
        waiting = self.waiting(a)
        need = f" It needs you for {len(waiting)} thing{'' if len(waiting) == 1 else 's'}: {waiting[0]['question']}" if waiting else ""
        v = job.picked(a)
        score = f" It scores {v[0]['score']:g} out of {v[0]['of']:g}." if len(v) == 1 and v[0]["score"] is not None else ""
        if a["stage"] == "done" and a["id"] not in self._running:
            return f"It's ready.{score}{need}"
        if a["status"] == "new":
            return "I haven't started it yet. Say start, and I will."
        if a["status"] in ("working", "go"):
            return f"I'm on step {STAGES.index(a['stage']) + 1} of 8: {job.DOING.get(a['stage'], 'finishing')[:1].lower()}{job.DOING.get(a['stage'], 'finishing')[1:]}.{score}{need}"
        return f"{a['words'].rstrip('.')}.{score}{need}"

    def answer(self, text: str) -> str | None:
        said = " ".join(text.replace("’", "'").split())
        if m := _HOW.search(said):
            found = self.find(next(x for x in m.groupdict().values() if x))
            return self._one_of(found, lambda a: f"{self.called(a)[:1].upper()}{self.called(a)[1:]}: {self.state(a)}")
        if (m := _DO.match(said)) and (found := self.find(m["what"])):
            do = m["do"].lower()
            if do in ("open", "show me", "pull up"):
                return self._one_of(found, self.open_document) if len(found) > 1 or found[0]["documents"] else None
            if do in ("pause", "stop working on"):
                return self._one_of(found, lambda a: (self.pause(a["id"]), f"Paused {self.called(a)}. It's saved right where it was.")[1])
            return self._one_of(found, self._begin)
        return None

    def _begin(self, a: dict) -> str:
        if a["id"] in self._running:
            return f"I'm already on {self.called(a)}. {self.state(a)}"
        if a["stage"] == "done":
            return f"{self.called(a)[:1].upper()}{self.called(a)[1:]} is already done. {self.state(a)}"
        before = a["stage"]
        a["fails"] = 0
        self.go(a["id"])
        return f"{'Starting' if before == 'read' else 'Carrying on with'} {self.called(a)}. I'll check in with you once I have a plan." if before in STAGES[:4] else f"Carrying on with {self.called(a)}."

    def _one_of(self, found: list[dict], do) -> str | None:
        if not found:
            return None
        return do(found[0]) if len(found) == 1 else f"Which one: {', '.join(self.called(a) for a in found[:-1][:3])} or {self.called(found[-1])}?"

    def wants(self, text: str) -> bool:
        a = self.all.get(self._asked)
        soon = self.host.now().timestamp() - self._asked_at < 150
        return bool(a and soon and not a["checkin"]["answer"] and len(text.split()) < 60 and (_YES.match(text.strip()) or _CHANGE.match(text.strip())))

    def reply(self, text: str) -> str:
        id, self._asked = self._asked, ""
        if _YES.match(text.strip()):
            self.plan_ok(id)
            return "Great, I'll write it. I'll tell you when it's ready."
        self.change(id, text)
        return "Okay, I'll change the plan and carry on with that."

    def notes(self, text: str, cloud: bool) -> str:
        found = [a for a in self.all.values() if self.fresh(a)]
        named = self.find(text)
        if not found:
            return ""
        lines = ["Assignments Vector is working on (the student always turns them in themself):"]
        for a in sorted(found, key=lambda a: a["due"] or "9999")[:10]:
            lines.append(f"- {a['title']} ({a['course'] or 'class not known'}, {'due ' + a['due'] if a['due'] else 'no due date'}): {self.state(a)}")
        if len(named) == 1 and named[0]["versions"]:
            a = named[0]
            v = a["versions"][max(0, a["chosen"])]
            lines += [f"Scores for {a['title']}, by {'the teacher’s rubric' if a['rubric']['by'] == 'teacher' else 'a rubric Vector made'}:"] + [f"- {x['name']}: {x['points']:g} of {x['of']:g}. {x['reason']}" for x in v["lines"]]
        return "\n".join(lines)

    # For Claude
    def tools(self) -> list:
        which = text("The assignment's title or class, as the user says it")

        def one(name: str) -> dict:
            found = self.find(name)
            if len(found) != 1:
                raise Trouble(f"I can't tell which one that is. There's: {', '.join(a['title'] for a in found or self.all.values()) or 'nothing yet'}.")
            return found[0]

        def start(what: str = "", title: str = "", course: str = "") -> str:
            if not what.strip():
                return self._begin(one(title or course))
            named = self.find(title) if title else []
            a = self.take(what, title, course, named[0]["id"] if len(named) == 1 and not named[0]["text"] else "")
            return f"Started on {a['title']}. It runs in the background and checks in with the user after the plan."

        def answer(which: str, answer: str, question: str = "") -> str:
            a = one(which)
            open_ = self.waiting(a)
            if not open_:
                return "It isn't waiting for an answer."
            g = max(open_, key=lambda g: len(set(re.findall(r"\w+", g["question"].lower())) & set(re.findall(r"\w+", question.lower()))))
            self.answered(a["id"], g["id"], answer)
            return f"Saved as the answer to: {g['question']}"

        def change(which: str, change: str) -> str:
            self.change(one(which)["id"], change)
            return "Saved, and it's being worked in."

        def rubric(which: str, rubric: str) -> str:
            self.give_rubric(one(which)["id"], rubric)
            return "Got it. The work is checked again with that rubric."

        def go_ahead(which: str) -> str:
            self.plan_ok(one(which)["id"])
            return "The plan is agreed, and the writing goes ahead."

        def pause(which: str) -> str:
            a = one(which)
            self.pause(a["id"])
            return f"Paused {a['title']}."

        def can_read(what: str = "", rubric: str = "", **_) -> safety.Verdict:
            item = self._item((what or rubric).strip())
            return safety.file("read", library.files.full(item["where"])) if item["kind"] == "file" else safety.web(item["where"]) if item["kind"] in ("web", "google") else safety.OK
        return [
            Tool("assignment_list", "Every school assignment Vector knows about, how far along each one is, its score, and what it needs from the user.", {}, lambda: self.notes("", True) or "There aren't any yet."),
            Tool("assignment_start", "Starts or carries on with a school assignment. `what` is the instructions themselves, a web or Google link, or a file's path. Leave it out for one that's already on the list.",
                 {"what": text("The instructions, a link, or a file's path"), "title": text("What it's called"), "course": text("Which class")}, start, judge=can_read, optional=("what", "title", "course"), steps=lambda **_: "Starting on your assignment"),
            Tool("assignment_answer", "Saves the user's own answer to something only they know, in their words. Never make one up.", {"which": which, "answer": text("What the user said, word for word"), "question": text("The question it answers")}, answer, optional=("question",)),
            Tool("assignment_change", "The user's own idea for an assignment, or something they want changed in it.", {"which": which, "change": text("What they want, in their words")}, change),
            Tool("assignment_rubric", "Gives an assignment the teacher's rubric: its words, a link, or a file's path.", {"which": which, "rubric": text("The rubric, a link, or a file's path")}, rubric, judge=can_read),
            Tool("assignment_go_ahead", "Only when the user says the plan is fine and the writing can start.", {"which": which}, go_ahead),
            Tool("assignment_pause", "Pauses an assignment. Everything is kept.", {"which": which}, pause),
            Tool("assignment_open", "Opens an assignment's document on the user's screen.", {"which": which}, lambda which: self.open_document(one(which))),
            Tool("assignment_library", "Adds a school research database to look in first.", {"name": text("What it's called"), "url": text("Its full web address")}, lambda name, url: self.add_library(name, url)),
        ]

    # The screen
    def data(self) -> dict | None:
        with self.lock:
            live = [a for a in self.all.values() if self.fresh(a)]
            live.sort(key=lambda a: (a["stage"] == "done", a["due"] or "9999", a["added"]))
            return {"see": self._see, "name": self.settings["name"], "libraries": self.settings["libraries"], "schoology": self.settings["schoology"], "steps": [s for s in job.DOING.values()], "list": [self._screen(a) for a in live[:14]]}

    def _screen(self, a: dict) -> dict:
        today = self.host.now().date()
        due = date.fromisoformat(a["due"]) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", a["due"]) else None
        gap = (due - today).days if due else None
        label = "" if due is None else "Late" if gap < 0 else "Due today" if gap == 0 else "Due tomorrow" if gap == 1 else f"Due {due:%A}" if gap < 7 else f"Due {due:%b %-d}"
        stamp = lambda at: f"{datetime.fromisoformat(at):%b %-d, %-I:%M %p}"
        shown = max(0, a["chosen"])
        met = set(a["versions"][shown]["met"]) if a["versions"] else set()
        checked = bool(a["versions"] and a["versions"][shown]["score"] is not None)
        cited = {m[1] for v in a["versions"] for m in words.MARK.finditer(v["body"])}
        return {"id": a["id"], "title": a["title"], "course": a["course"], "due": label, "soon": gap is not None and gap <= 1 and a["stage"] != "done", "step": STAGES.index(a["stage"]), "status": "working" if a["id"] in self._running else "waiting" if a["status"] == "plan" else a["status"], "words": a["words"],
                "needs": [{"what": n["what"], "words": n["words"], "yours": n["about"] == "due", "done": (i in met if checked else None) if n["about"] != "file" else bool(a["documents"]) or None} for i, n in enumerate(a["needs"])],
                "no_ai": a["no_ai"], "rubric": {"by": a["rubric"]["by"], "lines": [{"name": x["name"], "of": x["points"], "wants": x["wants"]} for x in a["rubric"]["lines"]]},
                "plan": {"summary": a["plan"]["summary"], "idea": a["plan"]["main_idea"], "parts": a["plan"]["parts"], "waiting": bool(a["checkin"]["asked"] and not a["checkin"]["answer"])} if a["plan"] else None,
                "idea_problem": a["idea_problem"], "idea_fix": a["idea_fix"], "gaps": [{"id": g["id"], "question": g["question"], "why": g["why"]} for g in self.waiting(a)],
                "versions": [{"name": v["name"], "body": words.finished(v["body"], a["sources"])[0], "score": v["score"], "of": v["of"], "lines": v["lines"], "words": words.count(v["body"]), "rounds": [r["score"] for r in v["rounds"]]} for v in a["versions"]], "chosen": a["chosen"],
                "sources": [{"n": s["n"], "title": s["title"], "who": " and ".join(" ".join(x for x in (p["first"], p["last"]) if x) for p in s["authors"][:3]), "where": s["container"] or s["publisher"] or re.sub(r"^https?://(?:www\.)?([^/]+).*", r"\1", s["url"]), "date": words.when(s["date"]), "url": s["url"], "used": str(s["n"]) in cited, "unsure": s["unsure"],
                             "quotes": [{"words": q["words"], "page": f"p. {q['page']}" if q["page"] else f"page {q['file_page']} of the file" if q["file_page"] else ""} for q in s["quotes"]]} for s in a["sources"]], "want": a["want"],
                "left_out": a["left_out"][-8:], "skipped": [{"title": s["title"], "why": s["why"]} for s in a["skipped"][-8:]],
                "drafts": [{"n": d["n"], "what": d["what"], "at": stamp(d["at"]), "words": d["words"]} for d in reversed(a["drafts"][-12:])], "document": {"drive": bool(a["documents"][-1]["link"]), "checked": a["documents"][-1]["checked"], "name": a["documents"][-1]["name"]} if a["documents"] else None,
                "log": [{"at": stamp(x["at"]), "what": x["what"]} for x in reversed(a["log"][-40:])]}


part = Work
