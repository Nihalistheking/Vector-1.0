"""Studying: flashcards, a spoken quiz that keeps going, practice tests, what you missed coming back, study times, and notes on videos.

The same quiz is on screen and out loud. Everything is kept with host.save, in one file.
"""
from __future__ import annotations

import random
import re
from datetime import date, datetime, timedelta
from threading import Event, RLock, Thread
from uuid import uuid4

from ...hands.toolbox import Tool, text as said_as
from .. import Host, Part
from . import make, review, times, youtube
from .marking import choice, ended, normal, same, spoken

IDLE = timedelta(minutes=10)     # a quiz left alone this long is over, so it stops taking what you say
OFFER = timedelta(seconds=90)    # how long “yes” still means “yes, quiz me”
TEST_MOST = 20

_LEAD = r"(?:(?:ok|okay|alright|all right|hey|vector|so|um|please|thanks|thank you)\s+)*"
_TRAIL = r"(?:\s+(?:please|thanks|thank you|vector|now))*"


def _says(pattern: str) -> re.Pattern:
    return re.compile(rf"^{_LEAD}(?:{pattern}){_TRAIL}$", re.I)


COMMANDS = {
    "stop": _says(r"stop|stop (?:the |this )?(?:quiz|test|flash ?cards|quizzing(?: me)?)|(?:end|quit|exit|finish) (?:the |this )?(?:quiz|flash ?cards)|quit|enough|done|"
                  r"(?:im|i am|were|we are) (?:done|finished|good)(?: (?:for now|for today|studying|with (?:this|the quiz)))?|thats (?:enough|all|it)(?: for (?:now|today))?|no more(?: questions)?|(?:can we |lets |i want to )stop"),
    "skip": _says(r"skip(?: (?:it|this|that)(?: one| question)?)?|pass|next(?: one| question| card)?"),
    "repeat": _says(r"(?:(?:can|could) you )?(?:repeat(?: (?:that|it|the question))?|say (?:that|it)(?: one more time| again)|read (?:that|it) again)|what was (?:that|the question)(?: again)?|one more time|come again"),
    "hint": _says(r"(?:(?:can|could) (?:i|you) (?:have |get |give me )?)?(?:give me )?(?:a )?hint|any hints?|help me out"),
    "idk": _says(r"i (?:dont|do not) know|i (?:have )?no idea|no clue|idk|i dunno|dunno|(?:im )?not sure|i give up|i forgot|i forget|what(?:s| is) the answer|tell me(?: the answer)?"),
}
_YES = _says(r"yes|yeah|yep|sure|ok|okay|go ahead|do it|quiz me(?: on (?:them|it))?|lets do it|yes quiz me")
_NO = _says(r"no|nope|no thanks|not now|not right now|later|maybe later")

_ASKING = r"(?:(?:can|could|will) you |i want you to |i want to |id like to |lets |let us )?"
_QUIZ = _says(_ASKING + r"(?P<verb>(?:quiz|test) me|(?:(?:start|do|run|give me|make me|make|create) )?(?:a |some |my )?(?:quick |pop )?(?:quiz|flash ?cards?))(?: (?:on|about|for|over|with|from|in) (?P<topic>.+?))?")
_PRACTICE = _says(_ASKING + r"(?:(?:give me|make me|make|create|write|start|do|i want|i need) )?(?:a |another )?(?:(?P<minutes>\d+) minute )?(?:full |timed )?practice (?:test|exam)(?: (?:on|about|for|over) (?P<topic>.+?))?")
_REVIEW = _says(_ASKING + r"(?:review|go over|practice|quiz me on|test me on) (?:whats due|what is due|what i (?:missed|got wrong)|my (?:misses|mistakes|review))(?: (?:today|for review))?")
_WHATS_DUE = _says(r"(?:what|whats) (?:is )?due (?:for|to) review(?: today)?|what (?:should|do) i (?:need to )?review(?: today)?|(?:is )?(?:there )?anything (?:due )?to review(?: today)?")
_WHEN = _says(r"when (?:should|can) i study(?: (?:for .+|this week|today))?|(?:find|suggest|give) (?:me )?(?:some )?(?:study times?|time to study)(?: (?:for .+|this week))?")
_OTHER = re.compile(rf"^{_LEAD}(?:what|whats|how|when|who|where|why|is|are|can|could|do|does|set|open|play|remind|send|text|call|turn|close|show)\b", re.I)
_VIDEO = re.compile(r"\b(?:notes?|summar(?:y|ise|ize))\b", re.I)
_VAGUE = re.compile(r"^(?:this|that|these|those|it|them)\b|^(?:the|this) (?:video|page|document|doc|file|window)\b", re.I)
_BARE = re.compile(r"^(?:the |my )?(?:chapter|unit|section|lesson|module)s? ?[\w.]{1,6}$", re.I)  # “chapter 9” of what?
_STOPWORDS = {"a", "an", "the", "my", "our", "of", "on", "for", "about", "some", "set", "words", "vocab", "vocabulary", "test", "quiz", "class", "unit"}


class NeedMaterial(Exception):
    """There's nothing to write questions from."""


def _plain(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s:/.?=&+^-]", "", re.sub(r"[,!]", " ", text)).split()).rstrip(".?")


def _reason(why: str) -> str:
    """The explanation as a sentence of its own, without a second "wrong, because" in front of it."""
    why = re.sub(r"^(?:that's |it's |this is )?(?:wrong|incorrect|not quite|not right|no|right|correct)\b[,.:;]?\s*(?:because\s+|since\s+)?", "", why.strip(), flags=re.I).rstrip(".?! ")
    return f". {why[:1].upper()}{why[1:]}" if why else ""


def _lower_first(line: str) -> str:
    return line[0].lower() + line[1:] if re.match(r"(?:To|The|A|An|It|Its|They|This|That|These|Those|Because|Each|Both|You|Your|In|When|Only)\b", line) else line


class Study(Part):
    name = "study"
    rule = ("Studying: you have study_quiz (a spoken quiz or flashcards), study_test (a practice test on screen), study_video_notes (full notes on a YouTube video), "
            "study_due and study_times. If they ask to be quizzed on a file or page, read it and pass its text as material. For notes on “this video”, look at their window "
            "to find its link first. While a quiz is running their answers go straight to it, so don't mark or ask questions yourself.")
    about = re.compile(r"\b(?:stud(?:y|ying|ied)|quiz(?:zes)?|flash ?cards?|practice test|review|video notes|exams?|tests?)\b", re.I)

    def __init__(self, host: Host) -> None:
        super().__init__(host)
        self.lock = RLock()
        kept = host.load("study", {}) or {}
        self.state: dict = {"decks": [], "progress": {}, "test": None, "results": [], "videos": [], "asked": [], "times": None, **kept}
        if self.state["test"]:
            self.state["test"]["marking"] = False  # Vector was closed while marking
        self.quiz: dict | None = None
        self.busy = self.note = ""
        self._asking: datetime | None = None          # you were asked what to be quizzed on
        self._offer: tuple[str, datetime] | None = None  # (deck, when) after video notes
        self.spawn = lambda job: Thread(target=job, daemon=True, name="study").start()
        self.shuffle = random.shuffle
        self.transcript = youtube.fetch

    def start(self) -> None:
        self.host.every(1800, self.nudge)

    # ---- keeping and showing
    def _changed(self) -> None:
        with self.lock:
            self.host.save("study", self.state)
        self.host.show(self.data())

    def _today(self) -> date:
        return self.host.now().date()

    def _items(self) -> dict[str, dict]:
        return {i["id"]: i for d in self.state["decks"] for i in d["items"]}

    def _deck(self, id: str) -> dict | None:
        return next((d for d in self.state["decks"] if d["id"] == id), None)

    def _deck_of(self, item_id: str) -> str:
        return next((d["name"] for d in self.state["decks"] if any(i["id"] == item_id for i in d["items"])), "")

    def _due(self) -> list[str]:
        have = self._items()
        return [i for i in review.due(self.state["progress"], self._today()) if i in have]

    def find_deck(self, topic: str) -> dict | None:
        """A set you already have that this names. The newest, if several do."""
        words = lambda s: set(normal(s).split()) - _STOPWORDS
        want = words(topic)
        if not want:
            return None
        for d in reversed(self.state["decks"]):
            if want <= words(f"{d['name']} {d.get('subject', '')}") or words(d["name"]) == want:
                return d
        return None

    # ---- making material
    def from_notes(self, topic: str) -> tuple[str, str]:
        """What the second brain has on this, and what to call it as a source."""
        if self.host.mind is None:  # an empty second brain counts as false, so ask it this way
            return "", ""
        texts = self.host.choices is None or self.host.choices.now.get("brain_texts", True)
        want = set(normal(topic).split()) - _STOPWORDS
        found = []
        for note, _ in self.host.mind.search(topic, most=10):
            note = self.host.mind.without(note, () if texts else ("texts",))
            if note and want and want <= set(normal(f"{note.name} {note.about} {' '.join(f.text for f in note.facts)}").split()):
                found.append(note)
        material = "\n".join(f"{n.name}: {n.about} {' '.join(f.text for f in n.facts)}".strip() for n in found)
        return (material, f"your notes: {', '.join(n.name for n in found[:4])}") if len(material) >= 300 else ("", "")  # a line or two isn't enough to go on

    def make(self, topic: str, style: str = "quiz", material: str = "", source: str = "", report=None, cancel: Event | None = None) -> dict | None:
        """Has Claude write a set and keeps it. None if it couldn't."""
        if material:
            source = source or "text you gave me"
        else:
            material, source = self.from_notes(topic)
            if not material and _BARE.match(topic.strip()):
                raise NeedMaterial(topic)
        count = {"cards": 16, "quiz": 14, "test": 14}[style]
        said = self.host.claude(make.request(topic, style, count, material, source), system=make.WRITER, shape=make.DECK, model="sonnet", effort="medium", report=report, cancel=cancel, limit=300)
        items = make.items(said.get("items") if isinstance(said, dict) else None, source or f"general knowledge about {topic}")
        if not items or (cancel and cancel.is_set()):
            return None
        return self.add_deck(make.clip(said.get("name"), 60) or topic[:60], make.clip(said.get("subject"), 30), items[0]["source"], items)

    def add_deck(self, name: str, subject: str, source: str, items: list[dict]) -> dict:
        with self.lock:
            deck = {"id": uuid4().hex[:8], "name": name, "subject": subject, "source": source, "made": self._today().isoformat(), "items": items}
            self.state["decks"].append(deck)
        self._changed()
        return deck

    def _write_then(self, topic: str, style: str, material: str, source: str, then) -> str:
        """Writes a set as a job you can see and stop, then does `then(deck)`, which returns what to say."""
        if self.busy:
            return "I'm still writing the last one."
        what = {"cards": "flashcards", "quiz": "questions", "test": "a practice test"}[style]
        self.busy, self.note = f"Writing {what} on {topic[:50]}", ""
        self.host.show(self.data())

        def job(report, cancel: Event) -> str | None:
            line = None
            try:
                report(self.busy)
                deck = self.make(topic, style, material, source, report, cancel)
                if not cancel.is_set():
                    self.busy = ""
                    line = then(deck) if deck else "I couldn't write those just now. Ask me again in a bit."
            except NeedMaterial:
                line = f"I don't have any notes on {topic}. Tell me the subject too, or give me the file."
            finally:
                self.busy = ""
                self.note = line if line and not (self.quiz or self.state["test"]) else ""
                self.host.show(self.data())
            return line
        self.host.background(self.busy, job)
        return f"Give me a moment to write {what} on {topic}."

    # ---- the quiz
    def start_quiz(self, ids: list[str], name: str, style: str = "quiz", voice: bool = True) -> str:
        """Begins with what's due, then what's known least. Returns the first question."""
        with self.lock:
            have = self._items()
            ids = [i for i in ids if i in have]
            if style == "cards":
                ids = [i for i in ids if have[i]["kind"] == "card"] or ids
            elif style == "quiz":
                ids = [i for i in ids if have[i]["kind"] != "worked"] or ids
            if not ids:
                return "There's nothing in that set yet."
            self.quiz = {"name": name, "style": style, "ids": ids, "queue": self._order(ids), "current": "", "asked": 0, "right": 0, "missed": set(), "voice": voice,
                         "flipped": False, "hinted": False, "last": None, "checking": False, "round": 1, "gen": 0, "touched": self.host.now()}
            self._asking = self._offer = None
            self.note = ""
            line = self._next()
        self._changed()
        return line

    def _order(self, ids: list[str]) -> list[str]:
        mixed = list(ids)
        self.shuffle(mixed)
        due, progress = set(self._due()), self.state["progress"]
        return sorted(mixed, key=lambda i: (i not in due, review.strength(progress.get(i))))

    def _next(self) -> str:
        """Moves to the next question and returns it, ready to say. Goes round again rather than running out."""
        q, have, again = self.quiz, self._items(), ""
        q["queue"] = [i for i in q["queue"] if i in have]
        if not q["queue"]:
            q["queue"] = self._order(q["ids"])
            if len(q["queue"]) > 1 and q["queue"][0] == q["current"]:
                q["queue"].append(q["queue"].pop(0))
            q["round"] += 1
            again = "That's all of them, so we'll go round again. " if len(q["ids"]) > 1 else ""
        q.update(current=q["queue"].pop(0), flipped=False, hinted=False, checking=False, gen=q["gen"] + 1)
        return again + self._question()

    def _question(self) -> str:
        item = self._items()[self.quiz["current"]]
        line = spoken(item["q"]).strip()
        if item["kind"] == "choice":
            picks = [f"{letter}, {spoken(c).rstrip('.')}" for letter, c in zip("ABCDE", item["choices"])]
            return f"{line.rstrip('.?:')}: {', '.join(picks[:-1])}, or {picks[-1]}?"
        return ended(line)

    def _verdict(self, item: dict, right: bool | None, why: str) -> str:
        why = spoken(why.splitlines()[0] if why else "").rstrip(".?!")[:220] if item["kind"] != "worked" else ""
        answer = _lower_first(spoken(item["a"]).rstrip(".?!"))
        if right is None:
            return f"I couldn't check that one, so it doesn't count; the answer is {answer}."
        if right:
            return ended(f"Right, {_lower_first(why)}" if why else "Right")
        return ended(f"Not quite, it's {_lower_first(answer)}" + _reason(why))

    def _record(self, right: bool | None, why: str, shown: str = "") -> str:
        """Writes down how it went, moves on, and returns the verdict and the next question."""
        q = self.quiz
        item = self._items()[q["current"]]
        if right is not None:
            progress = self.state["progress"]
            progress[item["id"]] = review.mark(progress.get(item["id"]), right, self._today(), helped=q["hinted"])
            q["asked"] += 1
            q["right"] += right
            if not right:
                q["missed"].add(item["id"])
                if q["queue"]:  # it comes round again in a few questions
                    q["queue"].insert(min(3, len(q["queue"])), item["id"])
        line = shown or self._verdict(item, right, why)
        q["last"] = {"right": right, "line": line, "q": item["q"], "a": item["a"]}
        return f"{line} {self._next()}"

    def judge(self, item: dict, answer: str, out_loud: bool) -> tuple[bool | None, str]:
        """(right, why). Code decides what it's sure of, and Claude gets the rest. (None, "") if nobody could tell."""
        if item["kind"] == "choice" and (i := choice(item["choices"], answer)) is not None:
            return item["choices"][i] == item["a"], item["why"]
        if same(item["a"], answer, item["accept"]):
            return True, item["why"]
        if not normal(answer):
            return False, item["why"]
        said = self.host.claude(make.marking_task(item, answer, out_loud), shape=make.MARK, model="sonnet" if item["kind"] == "worked" else "haiku", effort="low", limit=45)
        if isinstance(said, dict) and isinstance(said.get("right"), bool):
            return said["right"], make.clip(said.get("why"), 300)
        return None, ""

    def command(self, what: str) -> str:
        """Skip, repeat, hint, “I don't know” and stop. All instant."""
        if what == "stop":
            return self.stop_quiz()
        with self.lock:
            q = self.quiz
            if not q:
                return ""
            q["touched"] = self.host.now()
            item = self._items()[q["current"]]
            if what == "repeat":
                return self._question()
            if what == "hint":
                q["hinted"] = True
                first = spoken(item["a"]).strip()
                line = ended(spoken(item["hint"])) if item["hint"] else f"It starts with {first[:1].upper()}." if len(first) > 1 else "Think about what you know for sure."
            elif what == "skip":
                q["queue"].append(q["current"])
                q["last"] = None
                line = f"Skipped. {self._next()}"
            else:  # “I don't know”
                why = item["why"].splitlines()[0] if item["why"] and item["kind"] != "worked" else ""
                line = self._record(False, "", ended(f"It's {_lower_first(spoken(item['a']).rstrip('.?!'))}" + _reason(spoken(why))))
        self._changed()
        return line

    def stop_quiz(self) -> str:
        with self.lock:
            q, self.quiz = self.quiz, None
        if not q:
            return ""
        self._changed()
        if not q["asked"]:
            return "Okay, stopping there."
        missed = len(q["missed"])
        return f"Nice work, you got {q['right']} of {q['asked']}." + (f" I'll bring back the {'one' if missed == 1 else missed} you missed tomorrow." if missed else "")

    def _alive(self) -> bool:
        if self.quiz and self.host.now() - self.quiz["touched"] > IDLE:
            self.quiz = None
            self.host.show(self.data())
        return self.quiz is not None

    # ---- what you say
    def answer(self, text: str) -> str | None:
        t = _plain(text)
        with self.lock:
            running = self._alive()
        if running:
            what = next((name for name, pattern in COMMANDS.items() if pattern.match(t)), None)
            if what:
                return self.command(what)
            if not (_QUIZ.match(t) or _PRACTICE.match(t) or _REVIEW.match(t)):  # asking for a different one switches to it
                return None
        if self._offer and self.host.now() - self._offer[1] <= OFFER:
            if _YES.match(t):
                return f"Okay. {self._quiz_deck(self._offer[0])}"
            if _NO.match(t):
                self._offer = None
                return "Okay, they're on your Study page."
        vid = youtube.video_id(text)
        if not vid and re.search(r"\bthis video\b", t, re.I) and self.host.browser:
            vid = youtube.video_id(getattr(self.host.browser, "url", ""))
        if vid and _VIDEO.search(t):
            return self.take_notes(f"https://youtu.be/{vid}")
        if _REVIEW.match(t):
            return self.review_due()
        if _WHATS_DUE.match(t):
            return self.whats_due()
        if _WHEN.match(t):
            return self.suggest(asked=True)
        if m := _PRACTICE.match(t):
            topic = (m["topic"] or "").strip()
            if not topic or _VAGUE.match(topic):
                return None
            return self.new_test(topic, int(m["minutes"] or 0))
        if m := _QUIZ.match(t):
            topic, style = (m["topic"] or "").strip(), "cards" if re.search(r"flash ?card", m["verb"], re.I) else "quiz"
            if not topic:
                if self._due():
                    return self.review_due()
                self._asking = self.host.now()
                return "What should I quiz you on?"
            if _VAGUE.match(topic):
                return None  # Claude can see what “this” is, and has study_quiz
            return self.quiz_on(topic, style)
        return None

    def wants(self, text: str) -> bool:
        with self.lock:
            if self._alive():
                return True
            # asked what to quiz you on: a question or another command isn't a topic
            return bool(self._asking and self.host.now() - self._asking <= OFFER and not _OTHER.match(_plain(text)))

    def reply(self, text: str) -> str:
        with self.lock:
            running = self._alive()
        if not running:
            if not self._asking:
                return ""
            self._asking = None
            t = _plain(text)
            if COMMANDS["stop"].match(t) or _NO.match(t) or t.lower() in ("nothing", "never mind", "nevermind"):
                return "Okay."
            return self.quiz_on(re.sub(r"^(?:on|about|for) ", "", t), "quiz")
        if instant := self.answer(text):
            return instant
        with self.lock:
            q = self.quiz
            if not q:
                return ""
            q.update(voice=True, checking=True, touched=self.host.now())
            item, gen = self._items()[q["current"]], q["gen"]
        self.host.show(self.data())
        right, why = self.judge(item, text, out_loud=True)
        with self.lock:
            if self.quiz is not q or q["gen"] != gen:
                return "Okay, you got that one on screen."  # saying nothing would send it on to Claude
            line = self._record(right, why)
        self._changed()
        return line

    def quiz_on(self, topic: str, style: str = "quiz", material: str = "", source: str = "") -> str:
        """A quiz on a set you have, or on one written now."""
        opening = lambda deck: f"Okay, {deck['name']}. {self.start_quiz([i['id'] for i in deck['items']], deck['name'], style)}"
        if not material and (deck := self.find_deck(topic)):
            return opening(deck)
        return self._write_then(topic, style, material, source, opening)

    def _quiz_deck(self, id: str, voice: bool = True) -> str:
        deck = self._deck(id)
        return self.start_quiz([i["id"] for i in deck["items"]], deck["name"], "quiz", voice) if deck else "I can't find that set any more."

    def review_due(self, voice: bool = True) -> str:
        ids = self._due()
        if not ids:
            return "Nothing's due for review today."
        return self.start_quiz(ids, "Today's review", "review", voice)

    def whats_due(self) -> str:
        ids = self._due()
        if not ids:
            return "Nothing's due for review today."
        sets = list(dict.fromkeys(self._deck_of(i) for i in ids))
        more = f" and {len(sets) - 2} more" if len(sets) > 2 else ""
        return f"You have {len(ids)} to review, from {' and '.join(sets[:2])}{more}. Say review what's due when you're ready."

    # ---- practice tests
    def new_test(self, topic: str, minutes: int = 0, material: str = "", source: str = "") -> str:
        def ready(deck: dict) -> str:
            self.open_test(deck, minutes)
            return f"Your practice test on {deck['name']} is ready on your Study page."
        return self._write_then(topic, "test", material, source, ready)

    def open_test(self, deck: dict, minutes: int = 0) -> None:
        items = sorted(deck["items"], key=lambda i: {"choice": 0, "card": 1, "short": 1, "worked": 2}[i["kind"]])[:TEST_MOST]
        with self.lock:
            self.quiz = None
            self.state["test"] = {"id": uuid4().hex[:8], "name": deck["name"], "ids": [i["id"] for i in items], "minutes": max(0, min(180, minutes)),
                                  "started": False, "ends": None, "answers": {}, "result": None, "marking": False}
        self._changed()

    def mark_test(self) -> None:
        """Marks the whole test: code where it's sure, and one job for Claude for everything else."""
        with self.lock:
            test = self.state["test"]
            if not test or test["result"] or not test["marking"]:
                return
            have = self._items()
            items = [have[i] for i in test["ids"] if i in have]
            answers = dict(test["answers"])
        marks: dict[str, tuple[bool | None, str]] = {}
        open_ones = []
        for n, item in enumerate(items, 1):
            said = str(answers.get(item["id"], "")).strip()
            if not said:
                marks[item["id"]] = (False, "You left it blank.")
            elif item["kind"] == "choice" and (i := choice(item["choices"], said)) is not None:
                marks[item["id"]] = (item["choices"][i] == item["a"], item["why"])
            elif same(item["a"], said, item["accept"]):
                marks[item["id"]] = (True, "")
            else:
                open_ones.append((n, item, said))
        advice = ""
        if open_ones:
            missed = [i["about"] for i in items if marks.get(i["id"], (True, ""))[0] is False and i["about"]]
            got = self.host.claude(make.test_task(open_ones, test["name"], missed), shape=make.TEST_MARKS, model="sonnet", effort="medium", limit=240)
            got = got if isinstance(got, dict) else {}
            by_n = {r.get("n"): r for r in got.get("results") or [] if isinstance(r, dict)}
            for n, item, _ in open_ones:
                r = by_n.get(n)
                marks[item["id"]] = (bool(r["right"]), make.clip(r.get("why"), 300)) if r and isinstance(r.get("right"), bool) else (None, "I couldn't mark this one.")
            advice = make.clip(got.get("next"), 300)
        with self.lock:
            if self.state["test"] is not test:
                return
            marked = [i for i in items if marks[i["id"]][0] is not None]
            progress = self.state["progress"]
            for item in marked:
                right = marks[item["id"]][0]
                progress[item["id"]] = review.mark(progress.get(item["id"]), right, self._today())
            misses = [{"q": i["q"], "said": str(answers.get(i["id"], "")), "a": i["a"], "about": i["about"], "why": marks[i["id"]][1] or i["why"]}
                      for i in marked if not marks[i["id"]][0]]
            topics = list(dict.fromkeys(m["about"] for m in misses if m["about"]))
            if not advice:
                advice = f"Go over {', '.join(topics[:3])}." if topics else "You've got this. Try a harder one next." if not misses else "Go over the ones you missed."
            score = sum(marks[i["id"]][0] for i in marked)
            test["marking"] = False
            test["result"] = {"score": score, "of": len(marked), "percent": round(100 * score / len(marked)) if marked else 0, "misses": misses, "next": advice, "unmarked": len(items) - len(marked)}
            self.state["results"] = [{"name": test["name"], "score": score, "of": len(marked), "when": self._today().isoformat()}, *self.state["results"]][:30]
        self._changed()
        if marked:
            self.host.say(f"You got {score} of {len(marked)} on the practice test. What to study next is on your Study page.")

    # ---- videos
    def take_notes(self, link: str) -> str:
        if self.busy:
            return "I'm still working on the last one."
        vid = youtube.video_id(link)
        if not vid:
            return "I need a YouTube link for that."
        if old := next((v for v in self.state["videos"] if v["id"] == vid), None):
            self._offer = (old["deck"], self.host.now())
            return f"I already have notes on {spoken(old['title'])}. Want me to quiz you on them?"
        self.busy, self.note = "Taking notes on a video", ""
        self.host.show(self.data())

        def job(report, cancel: Event) -> str | None:
            line = None
            try:
                line = self.video_notes(vid, report, cancel)
            finally:
                self.busy = ""
                self.note = line or ""
                self.host.show(self.data())
            return line
        self.host.background(self.busy, job)
        return "I'll take notes on it and tell you when they're ready."

    def video_notes(self, vid: str, report=lambda step: None, cancel: Event | None = None) -> str | None:
        """Gets the transcript, has Claude write the notes, and keeps them. Returns what to say."""
        report("Getting the transcript")
        try:
            video = self.transcript(vid)
        except youtube.NoTranscript:
            return "That video has no transcript, so I can't take notes on it."
        except youtube.CantRead as e:
            return str(e)
        words, cut = youtube.readable(video)
        report("Writing the notes")
        got = self.host.claude(f"Take notes on this video: {video.title}, by {video.channel}.\n<transcript>\n{words}\n</transcript>",
                               system=make.NOTE_TAKER, shape=make.NOTES, model="sonnet", effort="medium", cancel=cancel, limit=600)
        if cancel and cancel.is_set():
            return None
        if not isinstance(got, dict) or not got.get("ideas"):
            return "I got the transcript, but I couldn't write the notes just now."
        notes = {"id": vid, "title": video.title, "channel": video.channel, "url": video.url, "when": self._today().isoformat(), "cut": cut,
                 "summary": make.clip(got.get("summary"), 600),
                 "ideas": [{"at": make.clip(i.get("at"), 8), "title": make.clip(i.get("title"), 90), "idea": make.clip(i.get("idea"), 600)} for i in got["ideas"][:60]],
                 "terms": [{"term": make.clip(x.get("term"), 90), "means": make.clip(x.get("means"), 300)} for x in got.get("terms", [])[:40]],
                 "check": [{"q": make.clip(x.get("q"), 300), "a": make.clip(x.get("a"), 300)} for x in got.get("check", [])[:12]]}
        source = f"the video {video.title}"[:140]
        cards = [{"kind": "card", "q": f"What does {x['term']} mean?", "a": x["means"], "exact": False} for x in notes["terms"]] + [{"kind": "short", "q": x["q"], "a": x["a"], "exact": False} for x in notes["check"]]
        items = make.items(cards, source)
        notes["deck"] = self.add_deck(video.title[:60], "", source, items)["id"] if items else ""
        with self.lock:
            self.state["videos"] = [notes, *[v for v in self.state["videos"] if v["id"] != vid]][:60]
        if self.host.mind is not None:
            self.host.mind.learn([{"name": video.title[:80], "kind": "note", "branch": "Watched and read", "about": notes["summary"],
                                   "facts": [f"At {i['at']}, {i['title']}: {i['idea']}" for i in notes["ideas"]] + [f"{x['term']}: {x['means']}" for x in notes["terms"]]}], source="video")
        self._changed()
        self._offer = (notes["deck"], self.host.now()) if notes["deck"] else None
        self.host.pop({"id": f"study:video:{vid}", "kind": "text", "title": "Video notes", "big": video.title[:90], "text": notes["summary"][:300], "stay": 30,
                       "buttons": [{"text": "Quiz me", "do": "video_quiz", "value": vid, "main": True}, {"text": "Not now", "do": "no_quiz", "value": vid}]})
        long = " It's very long, so they only cover the first part." if cut else ""
        return f"I saved notes on {spoken(video.title)}.{long} Want me to quiz you on them?"

    # ---- study times
    def _upcoming(self) -> list[dict]:
        return times.tests(self.host.courses, self.host.assignments, self._today())

    def suggest(self, asked: bool = False) -> str:
        """Pops two or three free times before the next test. Nothing goes on the calendar unless you press one."""
        coming = self._upcoming()
        key = lambda t: f"{t['name']}|{t['due'].isoformat()}"
        if not asked:
            coming = [t for t in coming if key(t) not in self.state["asked"]]
        if not coming:
            return "I don't see any tests coming up." if asked else ""
        test, now = coming[0], self.host.now()
        events = self.host.day.between(now - timedelta(hours=3), datetime.combine(test["due"], datetime.min.time())) if self.host.day else []
        free = times.slots(events, now, test["due"])
        if not free:
            return f"I couldn't find a free 45 minutes before {test['name']}." if asked else ""
        allowed = getattr(self.host.day, "allowed", None) if self.host.day else None
        blind = not self.host.day or bool(allowed and not allowed()[0])
        gap = (test["due"] - now.date()).days
        when = "tomorrow" if gap == 1 else f"on {test['due']:%A}" if gap < 7 else f"on {test['due']:%B} {test['due'].day}"
        slots = [{"value": at.isoformat(), "label": times.label(at, now)} for at in free]
        with self.lock:
            self.state["times"] = {"test": test["name"], "when": when, "slots": slots, "booked": [], "blind": blind}
            self.state["asked"] = [*[k for k in self.state["asked"] if k != key(test)], key(test)][-50:]
        self._changed()
        self.host.pop({"id": "study:times", "kind": "list", "title": "Study times", "stay": 60, "items": [{"text": test["name"][:70], "side": when.removeprefix("on ")}],
                       "more": "I couldn't check your calendar, so make sure you're free." if blind else "Pick one to put it on your calendar.",
                       "buttons": [*({"text": s["label"], "do": "book", "value": s["value"], "main": n == 0} for n, s in enumerate(slots)), {"text": "Not now", "do": "no_times"}]})
        return f"You have {spoken(test['name'])} {when}. I put some study times on screen, so pick one if you like."

    def nudge(self) -> None:
        """Now and then: if there's a new test coming, offers times for it. Once per test, and only in the afternoon or evening."""
        if 15 <= self.host.now().hour < 21 and not self.quiz:
            self.suggest()

    def _book(self, value: str) -> None:
        with self.lock:
            plan = self.state["times"]
            slot = next((s for s in (plan or {}).get("slots", []) if s["value"] == value), None)
            if not slot or value in plan["booked"]:
                return
            plan["booked"].append(value)  # so two presses can't add it twice

        def job() -> None:
            at = datetime.fromisoformat(value)
            if self.host.day and self.host.day.add_event(f"Study for {plan['test']}", at, at + timedelta(minutes=times.LENGTH)):
                self.host.drop("study:times")
                self.host.say(f"Done, it's on your calendar {slot['label'].replace('Today', 'today').replace('Tomorrow', 'tomorrow')}.")
            else:
                plan["booked"].remove(value)
                self.host.say("I couldn't add that to your calendar.")
            self._changed()
        self.spawn(job)

    # ---- the screen
    def told(self, what: str, value) -> None:
        if what == "quiz":
            self._quiz_deck(str(value), voice=False)
        elif what == "due":
            self.review_due(voice=False)
        elif what == "flip" and self.quiz:
            self.quiz.update(flipped=not self.quiz["flipped"], touched=self.host.now())  # the page has already turned it, so nothing is sent back
        elif what in ("right", "wrong", "choose", "skip", "hint", "idk", "end", "typed") and self.quiz:
            self._pressed(what, value)
        elif what == "make" and isinstance(value, dict) and (topic := str(value.get("topic", "")).strip()[:120]):
            if value.get("style") == "test":
                self.new_test(topic, material=str(value.get("material", "")).strip())
            else:
                self._write_then(topic, "cards" if value.get("style") == "cards" else "quiz", str(value.get("material", "")).strip(), "text you pasted",
                                 lambda deck: f"Your set on {deck['name']} is ready.")
        elif what == "test" and (deck := self._deck(str(value))):
            self.open_test(deck)
        elif what.startswith("test_") or what in ("answer", "finish", "close_test"):
            self._test_pressed(what, value)
        elif what == "video":
            link = str(value.get("link", "") if isinstance(value, dict) else value)
            self.note = "" if youtube.video_id(link) else "I need a YouTube link for that."
            if not self.note:
                self.take_notes(link)
            else:
                self.host.show(self.data())
        elif what == "watch" and isinstance(value, str) and (m := re.fullmatch(r"([\w-]{11}) ((?:\d+:)?\d+:\d\d)", value)):
            seconds = 0
            for part_of in m[2].split(":"):
                seconds = seconds * 60 + int(part_of)
            self.host.open(f"https://www.youtube.com/watch?v={m[1]}&t={seconds}s")
        elif what == "video_quiz" and (video := next((v for v in self.state["videos"] if v["id"] == value), None)):
            self.host.drop(f"study:video:{value}")
            line = self._quiz_deck(video["deck"])
            self.host.say(line)
        elif what == "no_quiz":
            self._offer = None
            self.host.drop(f"study:video:{value}")
        elif what == "book":
            self._book(str(value))
        elif what == "no_times":
            self.state["times"] = None
            self.host.drop("study:times")
            self._changed()
        elif what == "suggest":
            def job() -> None:
                line = self.suggest(asked=True)
                self.note = "" if self.state["times"] else line
                self.host.show(self.data())
            self.spawn(job)

    def _pressed(self, what: str, value) -> None:
        """A press during a quiz. If it's being said out loud too, what comes next is said as well."""
        with self.lock:
            q = self.quiz
            item = self._items()[q["current"]]
            q["touched"], voice, gen = self.host.now(), q["voice"], q["gen"]
        line = ""
        if what == "end":
            line = self.stop_quiz()
        elif what in ("skip", "hint", "idk"):
            line = self.command(what)
        elif what in ("right", "wrong"):
            with self.lock:
                line = self._record(what == "right", "", "Marked right." if what == "right" else "Marked to come back.")
            self._changed()
        elif what == "choose" and item["kind"] == "choice" and str(value).isdigit() and int(value) < len(item["choices"]):
            with self.lock:
                line = self._record(item["choices"][int(value)] == item["a"], item["why"])
            self._changed()
        elif what == "typed" and not q["checking"]:
            typed = str(value.get("answer", "") if isinstance(value, dict) else value).strip()
            if not typed:
                return
            q["checking"] = True
            self.host.show(self.data())

            def job() -> None:
                right, why = self.judge(item, typed, out_loud=False)
                with self.lock:
                    if self.quiz is not q or q["gen"] != gen:
                        return
                    said = self._record(right, why)
                self._changed()
                if voice:
                    self.host.say(said)
            self.spawn(job)
        if voice and line:
            self.host.say(line)

    def _test_pressed(self, what: str, value) -> None:
        with self.lock:
            test = self.state["test"]
            if not test:
                return
            if what == "close_test":
                self.state["test"] = None
            elif test["result"] or test["marking"]:
                return
            elif what == "test_start" and not test["started"]:
                minutes = int(value) if str(value).isdigit() else test["minutes"]
                test.update(started=True, minutes=min(180, minutes), ends=self.host.now().timestamp() + min(180, minutes) * 60 if minutes else None)
            elif what in ("answer", "finish") and isinstance(value, dict):
                given = value.get("answers", {}) if what == "finish" else {value.get("id"): value.get("text", "")}
                test["answers"].update({i: str(a)[:2000] for i, a in given.items() if i in test["ids"]})
            if what == "finish":
                test["marking"] = True
        if what == "answer":
            with self.lock:
                self.host.save("study", self.state)  # no redraw while you're typing
            return
        self._changed()
        if what == "finish":
            self.spawn(self.mark_test)

    def data(self) -> dict:
        with self.lock:
            have, progress, today = self._items(), self.state["progress"], self._today()
            due = self._due()
            week = (today + timedelta(days=7)).isoformat()
            quiz = None
            if q := self.quiz:
                item = have.get(q["current"])
                if item:
                    quiz = {"name": q["name"], "style": q["style"], "asked": q["asked"], "right": q["right"], "of": len(q["ids"]), "flipped": q["flipped"], "voice": q["voice"],
                            "checking": q["checking"], "last": q["last"],
                            "card": {**{k: item[k] for k in ("id", "kind", "q", "a", "choices", "why", "source", "exact")}, "hint": (item["hint"] or f"It starts with {item['a'][:1]}.") if q["hinted"] else ""}}
            test = None
            if t := self.state["test"]:
                test = {k: t[k] for k in ("id", "name", "minutes", "started", "ends", "answers", "result", "marking")}
                test["items"] = [{k: have[i][k] for k in ("id", "kind", "q", "choices")} for i in t["ids"] if i in have]
            return {
                "quiz": quiz, "test": test, "busy": self.busy, "note": self.note,
                "due": {"count": len(due), "later": sum(1 for i, e in progress.items() if i in have and e.get("due") and today.isoformat() < e["due"] <= week),
                        "items": [{"q": have[i]["q"], "deck": self._deck_of(i)} for i in due[:5]]},
                "decks": [{"id": d["id"], "name": d["name"], "source": d["source"], "count": len(d["items"]), "known": review.known([i["id"] for i in d["items"]], progress),
                           "due": sum(1 for i in d["items"] if i["id"] in due)} for d in reversed(self.state["decks"])],
                "results": self.state["results"][:4], "videos": self.state["videos"][:12],
                "times": self.state["times"], "tests": [{"name": t["name"], "day": f"{t['due']:%a %b} {t['due'].day}"} for t in self._upcoming()[:4]],
            }

    # ---- for a brain
    def notes(self, text: str, cloud: bool) -> str:
        data = self.data()
        lines = [f"{data['due']['count']} questions are due for review today."]
        if data["decks"]:
            lines.append("Study sets: " + "; ".join(f"{d['name']} ({d['count']}, {d['known']}% known)" for d in data["decks"][:10]) + ".")
        if data["tests"]:
            lines.append("Tests coming up: " + "; ".join(f"{t['name']} on {t['day']}" for t in data["tests"]) + ".")
        if data["videos"]:
            lines.append("Videos with notes: " + "; ".join(v["title"] for v in data["videos"][:6]) + ".")
        return "\n".join(lines)

    def cards(self, text: str) -> list[dict]:
        if not (_WHATS_DUE.match(_plain(text)) and (ids := self._due())):
            return []
        have = self._items()
        return [{"id": "study:due", "part": self.name, "kind": "list", "title": "Due for review", "corner": str(len(ids)), "stay": 14, "items": [{"text": have[i]["q"][:70], "side": self._deck_of(i)[:20]} for i in ids[:5]],
                 "buttons": [{"text": "Review now", "do": "due", "main": True}]}]

    def tools(self) -> list:
        material = {"material": said_as("The text to study from, such as what a file or page says"), "source": said_as("Where the material came from, such as the file's name")}

        def quiz(topic: str = "", material: str = "", source: str = "", style: str = "quiz") -> str:
            if style == "review" or not topic:
                line = self.review_due()
            else:
                line = self.quiz_on(topic, "cards" if style == "flashcards" else "quiz", material, source)
            return f"Say this to them, word for word, and nothing else. Their answers go straight to the quiz: {line}"

        def test(topic: str, material: str = "", source: str = "", minutes: int = 0) -> str:
            return self.new_test(topic, int(minutes or 0), material, source)

        def video(link: str) -> str:
            return self.take_notes(link)

        def due() -> str:
            return f"{self.whats_due()}\n{self.notes('', True)}"

        return [
            Tool("study_quiz", "Starts a quiz or flashcards out loud and on screen, on a topic, on text you give it, or on what's due for review.",
                 {"topic": said_as("What to quiz on"), "style": {"type": "string", "enum": ["quiz", "flashcards", "review"]}, **material}, quiz,
                 optional=("topic", "style", "material", "source"), steps=lambda **_: "Setting up a quiz"),
            Tool("study_test", "Makes a full practice test on their Study page, marked at the end. `minutes` adds a timer.",
                 {"topic": said_as("What the test is on"), "minutes": {"type": "integer"}, **material}, test, optional=("minutes", "material", "source"), steps=lambda **_: "Writing a practice test"),
            Tool("study_video_notes", "Gets a YouTube video's transcript and saves full notes on it to their second brain.",
                 {"link": said_as("The video's YouTube link")}, video, steps=lambda **_: "Taking notes on a video"),
            Tool("study_due", "What's due for review, their study sets and how well they know each, and tests coming up.", {}, due),
            Tool("study_times", "Puts two or three free study times before their next test on screen. They choose; you never add one yourself.", {},
                 lambda: self.suggest(asked=True)),
        ]


part = Study
