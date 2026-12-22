"""Takes one assignment from its instructions to a finished document, one saved step at a time.

Everything it knows is in one dictionary that's saved after every step, so it can stop anywhere and carry on later.
Nothing in here can hand anything in: it reads through library.py, and it makes files through Google's document tools.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from threading import Event, Thread
from urllib.parse import urlparse

from ...hands.mac import Trouble
from . import asks, library, paper, words

STAGES = ("read", "understand", "rubric", "plan", "research", "draft", "check", "document", "done")
DOING = {"read": "Reading the instructions", "understand": "Listing what it asks for", "rubric": "Getting the rubric ready", "plan": "Making a plan", "research": "Finding and reading sources",
         "draft": "Writing the draft", "check": "Checking it against the rubric", "document": "Making the document"}
LOW, ENOUGH = 15, 20          # percent of the Claude limit: pause below the first, carry on above the second
AWAY = timedelta(minutes=30)  # how long the plan waits for you before the writing starts anyway
SOURCES = 5
MOST_ROUNDS = 8               # the fixing nearly always stops by itself long before this
MOST_SEARCHES = 3
WORDS_A_PAGE = 275            # at double spacing
WAYS = ({"name": "Quiet and close", "how": "Small moments and exact details, told simply and close up."}, {"name": "Bold and strange", "how": "An unexpected form or point of view that breaks a rule on purpose."},
        {"name": "Funny and warm", "how": "A light voice with real feeling under it."})


class Stopped(Exception):
    """The student stopped it, or Vector is closing."""


class NoAnswer(Exception):
    """Claude couldn't answer. Nothing is wrong with the assignment, so it's tried again later."""


class Hold(Exception):
    """It can't go on right now. `status` is you, limit or trouble. With `until`, it tries again by itself then."""
    def __init__(self, status: str, line: str, until: datetime | None = None) -> None:
        super().__init__(line)
        self.status, self.line, self.until = status, line, until


def clock(at: datetime) -> str:
    return f"{at:%-I:%M %p}" if at.minute else f"{at:%-I %p}"


def new(id: str, title: str, now: datetime, course: str = "", due: str = "", posted: bool = False) -> dict:
    return {"id": id, "title": title, "course": course, "teacher": "", "due": due, "kind": "other", "today": f"{now:%Y-%m-%d}", "added": now.isoformat(timespec="seconds"), "posted": posted,
            "from": [], "text": "", "stage": "read", "status": "new", "words": "", "until": "", "fails": 0, "log": [], "needs": [], "length": {"least": 0, "most": 0, "unit": "none"}, "source_count": 0, "want": 0, "no_ai": "", "true_story": False,
            "font": "", "size": 0, "spacing": 0, "template": "", "rubric": {"by": "", "lines": []}, "new_rubric": None, "plan": None, "replan": False, "ideas": [], "asks": [], "idea_problem": "", "idea_fix": "",
            "checkin": {"asked": "", "answer": ""}, "libraries_done": [], "candidates": [], "tried": [], "searches": 0, "sources": [], "skipped": [], "left_out": [], "gaps": [], "versions": [], "chosen": -1, "drafts": [], "documents": [], "making": "", "made": ""}


def picked(a: dict) -> list[dict]:
    """The version the student chose, or all of them."""
    return [a["versions"][a["chosen"]]] if 0 <= a["chosen"] < len(a["versions"]) else a["versions"]


def late(a: dict) -> bool:
    """Did something come in after the check: an answer, a rubric, a change or more instructions?"""
    answered = {g["question"] for g in a["gaps"] if g["answer"]}
    return bool(a["new_rubric"] or a["asks"] or any(x.get("fresh") for x in a["from"]) or any(answered & set(words.gaps(v["body"])) for v in picked(a)))


class Job:
    def __init__(self, work, a: dict, report: Callable[[str], None], cancel: Event, stop: Event) -> None:
        self.work, self.host, self.a, self.report, self._cancel, self._stop = work, work.host, a, report, cancel, stop

    # Running
    def run(self) -> str | None:
        """Goes through the steps from wherever it was. Returns what to say when it's done, or when it has to wait."""
        a = self.a
        a["status"], a["words"], a["until"], a["today"] = "working", DOING.get(a["stage"], ""), "", f"{self.host.now():%Y-%m-%d}"
        self.save()
        try:
            while True:
                self.look()
                if any(x.get("fresh") for x in a["from"]):
                    a["stage"] = "read"
                    for v in a["versions"]:            # new instructions, so what's written is checked again
                        v["score"], v["trial"], v["settled"], v["tries"] = None, None, False, 0
                elif a["stage"] == "done":
                    if not late(a):
                        break
                    a["stage"] = "check"
                a["words"] = DOING[a["stage"]]
                self.save()
                self.report(a["words"])
                getattr(self, f"do_{a['stage']}")()
                a["stage"], a["fails"] = STAGES[STAGES.index(a["stage"]) + 1], 0
                self.save()
            a["status"], a["words"] = "done", "Ready for you"
            line = self.work.ready(a)
            self.save()
            return line
        except Stopped:
            closing = getattr(self.host, "closing", False)
            a["status"], a["words"] = ("working", a["words"]) if closing else ("paused", "Paused. Press Start to carry on")
            if not closing:
                self.log("Paused")
        except Hold as h:
            a["status"], a["words"], a["until"] = h.status, h.line, h.until.isoformat(timespec="seconds") if h.until else ""
            self.save()
            return h.line if h.status in ("limit", "you") else None
        except Exception as e:
            a["fails"] += 1
            again = a["fails"] < 3
            self.host.log.log(20 if isinstance(e, Trouble) else 40, "Assignment step %s: %s", a["stage"], e, exc_info=not isinstance(e, (Trouble, NoAnswer)))
            a["status"], a["until"] = "trouble", (self.host.now() + timedelta(minutes=10)).isoformat(timespec="seconds") if again else ""
            why = str(e) if isinstance(e, (Trouble, NoAnswer)) else "Something went wrong."
            a["words"] = f"{why} {'I’ll try again in ten minutes.' if again else 'Press Start to try again.'}"
            self.save()
            return None if again else f"I'm stuck on {self.work.called(a)}. {why}"
        self.save()
        return None

    def save(self) -> None:
        self.work.keep(self.a)

    def log(self, what: str) -> None:
        self.a["log"].append({"at": self.host.now().isoformat(timespec="minutes"), "what": what})
        self.save()

    def look(self) -> None:
        if self._cancel.is_set() or self._stop.is_set():
            self._stop.set()
            raise Stopped

    def _patiently(self, do: Callable):
        """Slow things run to one side, so stopping never waits for them."""
        got: dict = {}

        def go() -> None:
            try:
                got["is"] = do()
            except BaseException as e:
                got["bad"] = e
        self.look()
        side = Thread(target=go, name="assignment", daemon=True)
        side.start()
        while side.is_alive():
            side.join(.15)
            if side.is_alive():
                self.look()
        if "bad" in got:
            raise got["bad"]
        return got["is"]

    def ask(self, task: str, shape: dict, must: bool = True, **more) -> dict | None:
        """One question to Claude. Pauses the assignment instead of using up the last of the limit."""
        for turn in range(2):
            self.look()
            left = self.host.limit_left()
            if left is not None and left < LOW:
                back = getattr(self.host, "limit_back", None)
                back = back() if callable(back) else None
                when = f"at {clock(back)}" if isinstance(back, datetime) else f"at {back}" if back else "by myself as soon as it resets"
                raise Hold("limit", f"I paused {self.work.called(self.a)}, because less than {LOW}% of your Claude limit is left. I'll carry on {when}.")
            got = self._patiently(lambda: self.host.claude(task, system=asks.RULES, shape=shape, cancel=self._stop, **more))
            if isinstance(got, dict) and all(k in got for k in shape["required"]):
                return got
        self.look()
        if must:
            raise NoAnswer("Claude couldn't answer just now.")
        return None

    # 1. Taking it in
    def do_read(self) -> None:
        a = self.a
        for item in list(a["from"]):
            if not item.get("text"):
                self._take(item)
            item["fresh"] = False
            self.save()
        a["text"] = "\n\n".join(f"{'--- ' + x['name'] + ' ---' + chr(10) if len(a['from']) > 1 else ''}{x['text']}" for x in a["from"] if x.get("text"))[:120_000]
        if len(a["text"].split()) < 4:
            raise Hold("you", f"I need the instructions for {self.work.called(a)}. Paste them here, or give me a link or a file.")
        self.log(f"Read the instructions ({', '.join(x['name'] for x in a['from'] if x.get('text'))})")

    def _take(self, item: dict) -> None:
        kind, where = item["kind"], item["where"]
        try:
            if kind == "file":
                got = library.from_file(where)
                item["name"], item["text"] = got["name"], got["text"]
                if got["pictures"]:
                    item["text"] = self.ask("Write out every word in these pictures of a school assignment, in order, exactly as printed or handwritten. Describe any diagram in [square brackets]. Put [can't read] where you can't read it.",
                                            asks.READ, pictures=tuple(got["pictures"]))["text"]
            elif kind == "google":
                item["text"] = self.ask(asks.readback(where), asks.READ, google=("docs", "drive", "slides"))["text"]
            elif kind == "web":
                item["text"] = self._patiently(lambda: self.work.library.read(where))["text"]
            elif kind == "schoology":
                found = self._patiently(lambda: self.work.library.assignment(where, self.work.settings["schoology"]))
                item["text"], home = found["text"], found["url"]
                for label in found["files"]:
                    self._attached(home, label)
        except library.SignIn as e:
            raise Hold("you", str(e)) from e
        except Trouble as e:
            raise Hold("you", f"{str(e)}") from e

    def _attached(self, home: str, label: str) -> None:
        """A file on the assignment's page. If it can't be opened, that's said instead of guessed at."""
        def go() -> dict:
            with self.work.library.lock:
                self.work.library.read(home)
                return self.work.library.follow(label)
        try:
            page = self._patiently(go)
        except Trouble:
            self.log(f"Couldn't open the attached file “{label}”")
            self.a["skipped"].append({"title": label, "why": "I couldn't open this file from the assignment. Give it to me if it matters."})
            return
        google = library.GOOGLE.match(page["url"])
        self.a["from"].append({"kind": "google" if google else "web", "where": page["url"], "name": label, "text": ""} if google else {"kind": "text", "where": page["url"], "name": label, "text": page["text"][:60_000]})
        if google:
            self._take(self.a["from"][-1])

    # 2. Understanding it
    def do_understand(self) -> None:
        a = self.a
        got = self.ask(asks.understand(a), asks.UNDERSTAND)
        for n in got["needs"]:
            exact = words.find_quote(n["words"], a["text"]) if n["words"].strip() else None
            n["words"] = exact[0] if exact else ""     # shown as "couldn't find the exact words" if they aren't there
        a["needs"] = got["needs"][:40]
        a["kind"], a["length"], a["source_count"], a["true_story"] = got["kind"], got["length"], max(0, int(got["sources"])), got["true_story"]
        a["font"], a["size"], a["spacing"] = got["font"].strip()[:40], got["size"] if 8 <= got["size"] <= 24 else 0, got["spacing"] if 1 <= got["spacing"] <= 3 else 0
        if not a["title"] or a["title"] == "New assignment":
            a["title"] = got["title"].strip()[:90] or "New assignment"
        course = self.work.course(a["course"] or got["course"])
        a["course"], a["teacher"] = (course.name, course.teacher) if course else (a["course"] or got["course"].strip()[:60], "")
        a["teacher"] = a["teacher"] or got["teacher"].strip()[:60]
        if not a["due"] and re.fullmatch(r"\d{4}-\d{2}-\d{2}", got["due"].strip()):
            a["due"] = got["due"].strip()
        ban = words.find_quote(got["no_ai"], a["text"]) if got["no_ai"].strip() else None
        a["no_ai"] = ban[0] if ban else ""
        known = a["text"] + " ".join(x["where"] for x in a["from"])
        a["template"] = got["template"].strip() if library.GOOGLE.match(got["template"].strip()) and got["template"].strip() in known else ""
        a["want"] = (a["source_count"] or SOURCES) if (got["research"] or a["source_count"]) and a["kind"] not in ("creative", "math", "nothing") else a["source_count"]
        self.log(f"Found {len(a['needs'])} things it asks for")
        if a["kind"] == "nothing":
            raise Hold("nothing", "There’s nothing to write for this one, so I left it alone.")

    # 3. The rubric
    def do_rubric(self) -> None:
        self._rubric(self.a["text"])

    def _rubric(self, text: str) -> None:
        a = self.a
        got = self.ask(asks.make_rubric({**a, "text": text}), asks.RUBRIC)
        lines = [{"name": x["name"].strip()[:80], "points": max(0, float(x["points"])), "wants": x["wants"].strip(), "words": (words.find_quote(x["words"], text) or ("",))[0]} for x in got["lines"] if x["name"].strip()]
        real = got["from_teacher"] and sum(bool(x["words"]) for x in lines) * 2 >= len(lines) > 0  # it only counts as the teacher's if its words are really there
        total = sum(x["points"] for x in lines)
        if not lines or not total:
            raise Trouble("I couldn't make a rubric out of that.")
        if not real:
            for x in lines:
                x["points"], x["words"] = round(100 * x["points"] / total, 1), ""
        a["rubric"] = {"by": "teacher" if real else "Vector", "lines": lines}
        self.log("Used your teacher’s rubric" if real else "Didn’t find a rubric, so I made one from the instructions")

    # 4. The plan, and a short check-in
    def do_plan(self) -> None:
        a = self.a
        self._plan()
        if a["checkin"]["answer"]:
            return
        a["checkin"]["asked"] = self.host.now().isoformat(timespec="seconds")
        self.log("Made a plan and asked you about it")
        self.work.check_in(a)

    def _plan(self) -> None:
        a = self.a
        a["plan"] = self.ask(asks.make_plan(a), asks.PLAN)
        a["replan"] = False
        a["idea_problem"], a["idea_fix"] = a["plan"]["idea_problem"].strip(), a["plan"]["idea_fix"].strip()
        for n in a["plan"]["needs_you"][:5]:
            self._gap(n["question"], n["why"])
        if a["idea_problem"]:
            self.log("Told you about a problem with your idea")
        self.save()

    def _gap(self, question: str, why: str = "") -> None:
        question = " ".join(question.split())
        if question and all(g["question"] != question for g in self.a["gaps"]):
            self.a["gaps"].append({"id": f"g{len(self.a['gaps']) + 1}", "question": question, "why": why, "answer": ""})

    def _wait_for_you(self) -> None:
        """The long writing starts once you've seen the plan. If you're away it starts anyway, unless the instructions say no AI: then it's your decision."""
        a = self.a
        if a["checkin"]["answer"]:
            return
        if a["no_ai"]:
            raise Hold("you", f"I've stopped before the writing on {self.work.called(a)}. It's your call: tell me to go ahead when you want me to.")
        until = datetime.fromisoformat(a["checkin"]["asked"]) + AWAY if a["checkin"]["asked"] else self.host.now()
        if self.host.now() < until:
            raise Hold("plan", f"Have a look at the plan. I'll start writing at {clock(until)} if I don't hear from you.", until)
        a["checkin"]["answer"] = "away"
        self.log("Didn’t hear back about the plan, so I carried on with it")

    # 5. Research
    def do_research(self) -> None:
        a = self.a
        if not a["want"]:
            return
        for lib in self.work.settings["libraries"]:
            if lib["url"] not in a["libraries_done"] and len(a["sources"]) < a["want"]:
                self._library(lib)
                a["libraries_done"].append(lib["url"])
                self.save()
        while len(a["sources"]) < a["want"]:
            if not a["candidates"]:
                if a["searches"] >= MOST_SEARCHES:
                    break
                got = self.ask(asks.find(a, 2 * (a["want"] - len(a["sources"])) + 2), asks.FIND, web=True)
                a["searches"] += 1
                fresh = {s["url"].strip(): {"title": s["title"], "url": s["url"].strip(), "kind": s["kind"]} for s in got["sources"] if s["url"].strip() not in a["tried"] and library.worth_reading(s["url"].strip())}
                a["candidates"] = sorted(fresh.values(), key=lambda s: library.order(s["url"], s["kind"]))
                self.save()
                continue
            one = a["candidates"][0]
            self.report(f"Reading {one['title'][:60]}")
            try:
                found = self._patiently(lambda: self.work.library.read(one["url"]))
                self._use(found, one["kind"], one["title"])
            except Trouble as e:
                self._skip(one["title"], one["url"], str(e))
            a["tried"].append(one["url"])
            a["candidates"] = a["candidates"][1:]
            self.save()
        n = len(a["sources"])
        self.log(f"Read and confirmed {n} source{'' if n == 1 else 's'}" + (f". I wanted {a['want']}, but couldn’t confirm any more" if n < a["want"] else ""))

    def _library(self, lib: dict) -> None:
        """A school database, if the student has signed in to it in Vector's browser."""
        a, shelf = self.a, self.work.library
        try:
            results = self._patiently(lambda: shelf.search(lib["url"], a["plan"]["main_idea"][:120]))
            chosen = self.ask(asks.choose(a, results["text"], results["links"]), asks.CHOOSE, must=False, effort="low", model="sonnet") or {"links": []}
        except Trouble as e:
            self._skip(lib["name"], lib["url"], str(e))
            self.log(f"Skipped {lib['name']}: {e}")
            return
        for label in [x for x in chosen["links"] if x in results["links"]][:3]:
            if len(a["sources"]) >= a["want"]:
                return

            def go(label=label) -> dict:
                with shelf.lock:
                    shelf.read(results["url"])
                    return shelf.follow(label)
            try:
                self._use(self._patiently(go), "database", label)
            except Trouble as e:
                self._skip(label, lib["url"], str(e))

    def _skip(self, title: str, url: str, why: str) -> None:
        self.a["skipped"].append({"title": title[:120], "url": url, "why": why})
        self.a["skipped"] = self.a["skipped"][-30:]

    def _use(self, found: dict, kind: str, title: str) -> None:
        """Reads a source and keeps only what's really in it."""
        a, text = self.a, found["text"]
        if len(text.split()) < 80 or found["locked"]:
            raise Trouble("There wasn't enough there to read.")
        if any(s["url"] == found["url"] for s in a["sources"]):
            raise Trouble("I already have that one.")
        got = self.ask(asks.judge(a, found, self._best_bits(text)), asks.SOURCE, model="sonnet")
        if not got["useful"]:
            raise Trouble(got["why"].strip() or "It wasn't useful for this.")
        quotes = []
        for q in got["quotes"][:6]:
            exact = words.find_quote(q["words"], text)
            if exact is None or len(exact[0].split()) < 3:
                a["left_out"].append({"words": q["words"][:300], "why": f"It isn’t in {got['title'] or title} word for word"})
                continue
            page = next((p for p in found["pages"] if words.find_quote(q["words"], p["text"])), None)
            quotes.append({"words": exact[0], "supports": q["supports"], "page": page["printed"] if page else "", "file_page": page["file_page"] if page else 0})
        if not quotes:
            raise Trouble("I couldn't confirm any of its quotes.")
        n = max((s["n"] for s in a["sources"]), default=0) + 1
        self.host.save(f"texts/{a['id']}-{n}", text)
        card, unsure = self._card(got, found, title)
        a["sources"].append({"n": n, "url": found["url"], "from": kind, **card, "unsure": unsure, "quotes": quotes})
        self.save()

    def _best_bits(self, text: str, most: int = 38_000) -> str:
        """All of a short source, or the parts of a long one that talk about the topic."""
        if len(text) <= most:
            return text
        topic = {w for w in re.findall(r"[a-z]{4,}", f"{self.a['plan']['main_idea']} {' '.join(self.a['plan']['questions'])}".lower())}
        parts = [text[i:i + 3_800] for i in range(0, len(text), 3_800)]
        best = sorted(range(len(parts)), key=lambda i: (i > 0, -sum(parts[i].lower().count(w) for w in topic)))[:most // 3_800]
        return "\n[...]\n".join(parts[i] for i in sorted(best))

    @staticmethod
    def _card(got: dict, found: dict, title: str) -> tuple[dict, list[str]]:
        """The works-cited details. Anything the page doesn't show is left out, never guessed."""
        seen = f"{found['title']}\n{found['text']}\n{urlparse(found['url']).hostname or ''}"
        flat, there = words._flat(seen)[0], lambda x: bool(x.strip()) and words._flat(x.strip())[0].strip() in flat
        squashed = re.sub(r"[^a-z0-9]", "", flat[-80:])
        unsure = []
        authors = [{"first": p["first"].strip(), "last": p["last"].strip()} for p in got["authors"] if p["last"].strip()]
        if not all(there(p["last"]) and (not p["first"] or there(p["first"].split()[0])) for p in authors):
            authors = []
            unsure.append("author")
        name = got["title"].strip()
        if not there(name):
            name = re.split(r"\s[|–—-]\s", found["title"])[0].strip() or title
        date = got["date"].strip()
        if date and (not words.when(date) or date[:4] not in seen):
            date = ""
            unsure.append("date")
        out = {"title": name, "authors": authors, "date": date, "kind": got["kind"]}
        for key in ("container", "publisher", "numbers", "pages"):
            value = got[key].strip()
            fine = value and (all(d in seen for d in re.findall(r"\d+", value)) if key in ("numbers", "pages") else there(value) or re.sub(r"[^a-z0-9]", "", value.lower()) in squashed)
            if value and not fine:
                unsure.append(key)
            out[key] = value if fine else ""
        return out, unsure

    # 6. Drafting
    def do_draft(self) -> None:
        a = self.a
        self._wait_for_you()
        if a["replan"]:
            self._plan()
        ways = [*a["plan"]["versions"][:3], *WAYS][:3] if a["kind"] == "creative" else [{"name": "", "how": ""}]
        while len(a["versions"]) < len(ways):
            way = ways[len(a["versions"])]
            if way["name"]:
                self.report(f"Writing version {len(a['versions']) + 1}, {way['name']}")
            task = asks.draft(a, self.work.style(), way, a["versions"])
            got = self.ask(task, asks.DRAFT, effort="high")
            if max((words.alike(got["body"], v["body"]) for v in a["versions"]), default=0) > .3:
                got = self.ask(f"{task}\n\nYour last try was too close to a version they already have. Start from a completely different idea.", asks.DRAFT, effort="high")
            if words.count(got["body"]) < 15:
                raise Trouble("The draft came back empty.")
            version = {"name": way["name"], "body": got["body"], "score": None, "of": 0, "lines": [], "met": [], "mistakes": [], "backed": [], "problems": [], "rounds": [], "trial": None, "tries": 0, "settled": False}
            version["body"] = self._honest(version, got)
            a["versions"].append(version)
            self._collect(version["body"])
            self._keep_draft(version, "First draft")
        self.save()

    def _collect(self, body: str) -> None:
        for question in words.gaps(body):
            self._gap(question)

    def _real(self) -> list[str]:
        """Everything a draft is allowed to quote: what was really read, the instructions, and the student's own words."""
        return [*(str(self.host.load(f"texts/{self.a['id']}-{s['n']}", "")) for s in self.a["sources"]), *(s["title"] for s in self.a["sources"]), self.a["text"], asks.their_words(self.a)]

    def _honest(self, version: dict, got: dict) -> str:
        """Takes out anything that isn't real: made-up quotes, sources that don't exist, and things about the student that they never said."""
        a, body = self.a, got["body"]
        if a["kind"] != "creative" or a["sources"]:
            real = self._real()
            if fakes := words.made_up(body, real):
                problems = [f"This quote isn't in anything we read: “{q}”. Use one from the list, or say it in your own words without quote marks." for q in fakes]
                again = self.ask(asks.revise(a, self.work.style(), {**version, "body": body}, problems), asks.REVISE, must=False, effort="medium")
                if again and words.count(again["body"]) > words.count(body) * .6 and set(words.gaps(body)) <= set(words.gaps(again["body"])):
                    got, body = again, again["body"]
                for q in words.made_up(body, real):
                    body = words.cut(body, q)
                a["left_out"] += [{"words": q[:300], "why": "It was in a draft, but not in any source, so I took it out"} for q in fakes]
                self.log(f"Caught {len(fakes)} quote{'' if len(fakes) == 1 else 's'} that {'wasn’t' if len(fakes) == 1 else 'weren’t'} real, and took {'it' if len(fakes) == 1 else 'them'} out")
            body = self._right_marks(body)
        for mark in words.wrong_marks(body, a["sources"]):
            body = body.replace(mark, "")
        told = f"{a['text']}\n{asks.their_words(a)}"
        for p in got["personal"]:
            if words.find_quote(p["source"], told):
                version["backed"].append(p["sentence"])
            elif a["kind"] != "creative" or a["true_story"]:
                body = words.cut(body, p["sentence"], f"[[Needs you: {' '.join(p['question'].split()) or 'What really happened here?'}]]")
        return body

    def _right_marks(self, body: str) -> str:
        """Every real quote points to the source it's really in."""
        a, texts = self.a, {s["n"]: str(self.host.load(f"texts/{self.a['id']}-{s['n']}", "")) for s in self.a["sources"]}
        for q in words.quotes_in(body):
            homes = [n for n, t in texts.items() if words.find_quote(q, t)]
            spot = next(((x, y) for x, y in words.sentences(body) if words._flat(q)[0].strip() in words._flat(words.MARK.sub("", body[x:y]))[0]), None)
            if not homes or not spot:
                continue
            piece = body[spot[0]:spot[1]]
            marks = [int(m[1]) for m in words.MARK.finditer(piece)]
            if any(n in homes for n in marks):
                continue
            source = next(s for s in a["sources"] if s["n"] == homes[0])
            which = next((i for i, x in enumerate(source["quotes"], 1) if words.find_quote(q, x["words"])), 0)
            mark = f"[S{homes[0]}{f'.{which}' if which else ''}]"
            piece = re.sub(words.MARK, lambda m: mark, piece, count=1) if len(marks) == 1 else f"{piece} {mark}"
            body = body[:spot[0]] + piece + body[spot[1]:]
        return body

    # 7. Checking
    def picked(self) -> list[dict]:
        return picked(self.a)

    def do_check(self) -> None:
        a = self.a
        if a["new_rubric"]:
            given = a["new_rubric"]
            if not given.get("text"):
                self._take(given)
            self._rubric(given["text"])
            a["new_rubric"] = None
            for v in a["versions"]:
                v["score"], v["trial"], v["settled"], v["tries"] = None, None, False, 0
            self.save()
        asked = list(a["asks"])
        for v in self.picked():
            self._fold_in(v, asked)
        a["asks"] = a["asks"][len(asked):]
        self.save()
        for v in self.picked():
            while not v["settled"]:
                self.look()
                if v["score"] is None or v["trial"] is not None:
                    self._mark(v)
                else:
                    self._improve(v)
                self.save()
        best = self.picked()[0] if len(self.picked()) == 1 else None
        self.log(f"Finished checking. It scores {best['score']:g} of {best['of']:g}" if best else "Finished checking all three versions")

    def _fold_in(self, v: dict, asked: list[str]) -> None:
        """Works in what the student has answered or asked for since."""
        a = self.a
        answers = {g["question"]: g["answer"] for g in a["gaps"] if g["answer"] and g["question"] in words.gaps(v["body"])}
        if not answers and not asked:
            return
        self.report("Working in what you told me")
        problems = [f"The student answered [[Needs you: {q}]]. Their answer: {x}" for q, x in answers.items()] + [f"The student wants this changed: {x}" for x in asked]
        got = self.ask(asks.revise(a, self.work.style(), v, problems), asks.REVISE)
        body = got["body"] if words.count(got["body"]) >= 15 else v["body"]
        if not set(words.gaps(v["body"])) - set(answers) <= set(words.gaps(body)):
            body = v["body"]                   # it filled a gap nobody answered, so that try doesn't count
        body = self._honest(v, {**got, "body": body})
        for q, x in answers.items():
            body = words.fill(body, q, x)
        v["body"], v["score"], v["trial"], v["settled"], v["tries"] = body, None, None, False, 0
        self._collect(body)
        self._keep_draft(v, "Worked in what you told me")

    def text(self, body: str) -> tuple[str, list[str]]:
        """What the reader sees: real citations, and the works-cited list."""
        ready, used = words.finished(body, self.a["sources"])
        return ready, words.works_cited(used, self.host.now().date())

    def _mark(self, v: dict) -> None:
        a, body = self.a, v["trial"] if v["trial"] is not None else v["body"]
        first = v["score"] is None
        ready, cited = self.text(body)
        lines, got = [], None
        for _ in range(2):
            got = self.ask(asks.check(a, ready + ("\n\nWorks Cited\n" + "\n".join(cited) if cited else "")), asks.CHECK, effort="high")
            by = {x["name"].strip().lower(): x for x in got["lines"] if x["reason"].strip()}
            lines = [self._line(r, by.get(r["name"].strip().lower())) for r in a["rubric"]["lines"]]
            if all(x["marked"] for x in lines):
                break
        if a["kind"] != "creative" or a["true_story"]:
            for claim in got["personal"]:
                if not words.GAP.search(claim) and len(claim.split()) > 3 and not any(words.find_quote(claim, b) or words.find_quote(b, claim) for b in v["backed"]):
                    before, body = body, words.cut(body, claim, "[[Needs you: What’s true for you here? Say it in a sentence or two.]]")
                    if body != before:
                        self.log("Took out something about you that you never told me, and left a gap for it")
        score, of = round(sum(x["points"] for x in lines), 1), round(sum(x["of"] for x in lines), 1)
        problems = self._problems(body, got)
        better = first or (score, -len(problems)) > (v["score"], -len(v["problems"]))
        v["rounds"].append({"score": score, "of": of, "kept": better, "at": self.host.now().isoformat(timespec="minutes")})
        if better:
            v["body"], v["score"], v["of"], v["lines"], v["problems"] = body, score, of, lines, problems
            v["met"] = self._ticks(body, got["met"])
            self._collect(body)
            if not first:
                self._keep_draft(v, f"Round {len(v['rounds'])}")
        v["trial"] = None
        v["tries"] += 1
        v["settled"] = not better or (score >= of and not problems) or v["tries"] >= MOST_ROUNDS
        self.report(f"Scored {score:g} of {of:g}" + ("" if better else ", no better than before, so I kept the last one"))

    @staticmethod
    def _line(r: dict, x: dict | None) -> dict:
        if x is None:
            return {"name": r["name"], "of": r["points"], "points": 0, "reason": "The checker didn’t mark this line.", "better": "", "marked": False}
        return {"name": r["name"], "of": r["points"], "points": round(max(0, min(float(x["points"]), r["points"])), 1), "reason": x["reason"].strip(), "better": x["better"].strip(), "marked": True}

    def _size(self, body: str) -> tuple[str, bool]:
        """How long it is against what was asked, counted here and not by an AI. Empty when it's fine."""
        a, want = self.a, self.a["length"]
        if want["unit"] == "slides":
            n, unit = len(paper.slides(body)), "slides"
            least, most = want["least"], want["most"]
        elif want["unit"] in ("words", "pages"):
            each = WORDS_A_PAGE * 2 / (a["spacing"] or 2) if want["unit"] == "pages" else 1
            n, unit, least, most = words.count(body), "words", round(want["least"] * each), round(want["most"] * each)
        else:
            return "", False
        if least and n < least:
            return f"It has {n} {unit} and needs at least {least}.", True
        if most and n > most:
            return f"It has {n} {unit} and the most allowed is {most}.", True
        return "", bool(least or most)

    def _problems(self, body: str, got: dict) -> list[str]:
        a, out = self.a, [x.strip() for x in got["mistakes"] if x.strip()][:12]
        if long := self._size(body)[0]:
            out.append(long)
        cited = {m[1] for m in words.MARK.finditer(body)}
        if a["sources"] and len(cited) < min(a["want"], len(a["sources"])):
            out.append(f"It uses {len(cited)} of the {min(a['want'], len(a['sources']))} sources it should use.")
        if a["kind"] == "slides":
            out += [f"The slide “{s['title']}” has too many words. Keep it to four short points." for s in paper.slides(body) if len(s["points"]) > 5 or sum(len(p.split()) for p in s["points"]) > 45]
        met = self._ticks(body, got["met"])
        return out + [f"It doesn't do this yet: {n['what']}" for i, n in enumerate(a["needs"]) if i not in met and n["about"] not in ("due", "length", "sources")]

    def _ticks(self, body: str, met: list) -> list[int]:
        """Which requirements are met. What can be counted is counted here."""
        a, cited = self.a, {m[1] for m in words.MARK.finditer(body)}
        yes = {int(n) - 1 for n in met}
        for i, n in enumerate(a["needs"]):
            if n["about"] == "length" and a["length"]["unit"] != "none":
                (yes.discard if self._size(body)[0] else yes.add)(i)
            elif n["about"] == "sources" and a["source_count"]:
                (yes.add if len(cited) >= a["source_count"] else yes.discard)(i)
            elif n["about"] in ("due", "file"):
                yes.discard(i)       # handing it in is the student's, and the file comes later
        return sorted(i for i in yes if 0 <= i < len(a["needs"]))

    def _improve(self, v: dict) -> None:
        a = self.a
        self.report("Fixing what lost points")
        problems, waiting = list(v["problems"]), set(words.gaps(v["body"]))
        for _ in range(2):
            got = self.ask(asks.revise(a, self.work.style(), v, problems), asks.REVISE, effort="high")
            if got["idea_problem"].strip() and got["idea_problem"].strip() != a["idea_problem"]:
                a["idea_problem"], a["idea_fix"] = got["idea_problem"].strip(), got["idea_fix"].strip()
            if waiting <= set(words.gaps(got["body"])) and words.count(got["body"]) >= 15:
                body = self._honest(v, got)
                v["trial"], v["settled"] = (None, True) if body.strip() == v["body"].strip() else (body, False)
                return
            problems.append("You filled in or removed a [[Needs you: ...]] spot that only the student can answer. Keep each one exactly as it is.")
        v["settled"] = True

    def _keep_draft(self, v: dict, what: str) -> None:
        """Every draft stays on this Mac, so nothing you liked is ever lost."""
        a = self.a
        n = len(a["drafts"]) + 1
        path = self.work.folder(a) / "Earlier drafts" / f"{self.work.file_name(a)} {n}.docx"
        self._write(path, v)
        a["drafts"].append({"n": n, "what": f"{what}{', ' + v['name'] if v['name'] else ''}", "at": self.host.now().isoformat(timespec="minutes"), "file": str(path), "words": words.count(v["body"])})
        self.log(f"{what}{', ' + v['name'] if v['name'] else ''} ({words.count(v['body'])} words)")

    def _write(self, path: Path, v: dict) -> Path:
        a = self.a
        body, cited = self.text(v["body"])
        return paper.write(path, body, self.work.heading(a), self.work.last_name(), cited, a["font"] or "Times New Roman", a["size"] or 12, a["spacing"] or 2)

    # 8. The document
    def do_document(self) -> None:
        a, picked = self.a, self.picked()
        name = self.work.file_name(a) + (f" (draft {len(a['documents']) + 1})" if a["documents"] else "")
        if len(picked) == 1:
            body, cited = self.text(picked[0]["body"])
        else:
            body, cited = "\n\n---\n\n".join(f"## Version {i}: {v['name']}\n\n{self.text(v['body'])[0]}" for i, v in enumerate(picked, 1)), []
        file = paper.write(self.work.folder(a) / f"{name}.docx", body, self.work.heading(a), self.work.last_name(), cited, a["font"] or "Times New Roman", a["size"] or 12, a["spacing"] or 2)
        began, a["making"] = a["making"] == name, name
        a["made"] = a["made"] if began else ""
        self.save()
        self.report("Making it in Google Drive")
        google = ("docs", "drive", "slides")
        place = f"Vector/{self.work.safe(a['course'] or 'Other')}"
        link, same, why = "", False, ""
        for turn in range(2):
            if turn or not a["made"]:
                got = self.ask(asks.document(a, name, place, self.work.heading(a), body, cited, began or turn > 0), asks.DOCUMENT, must=False, google=google)
                link = got["link"].strip() if got else ""
                why = got["problem"].strip() if got else "I couldn't reach Google Drive"
                if not library.GOOGLE.fullmatch(link) or link == a["template"]:
                    link = ""
                    break
                a["made"] = link            # saved before it's checked, so a restart never makes a second one
                self.save()
            link = a["made"]
            back = self.ask(asks.readback(link), asks.READ, must=False, google=google, model="sonnet")
            same = bool(back) and words.kept(body, back["text"]) >= .95
            if same or not back:
                break
        a["documents"].append({"name": name, "link": link, "file": str(file), "at": self.host.now().isoformat(timespec="minutes"), "checked": same, "problem": why})
        a["making"] = a["made"] = ""
        self.log(("Made the document in your Drive" + ("" if same else ", but I couldn’t check that every word made it")) if link else f"Made a Word file on this Mac. {why.rstrip('.') or 'Google Drive didn’t give me a link'}")
        (self.work.folder(a) / f"{self.work.file_name(a)} work log.txt").write_text("\n".join(f"{datetime.fromisoformat(x['at']):%b %-d, %Y, %-I:%M %p}  {x['what']}" for x in a["log"]) + "\n")
