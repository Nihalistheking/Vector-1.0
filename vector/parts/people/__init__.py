"""The people part: how you write, help with messages, who's waiting and what you promised, and emails to professors.

What the rest of Vector hands it (all of these can be called from any thread):

    part.learn_style(samples)     your own writing, as plain dictionaries (see style.py)
    part.arrived(message)         a new message: {who, group, text, app, when, to, subject, mentioned, before}
    part.answered(message)        something you sent yourself, in the same shape
    part.voice_for("school")      how you write, for any other part. Also as vector.parts.people.voice_for

It sends through host.send(app, who, group, to, subject, text), and only after host.ask said yes to those exact words.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from threading import Thread

from ...core import config
from ...core.choices import read_file
from ...hands.toolbox import Tool, text as words
from ...mind.taste import never
from .. import Part
from . import style as styles
from .messages import Messages, TEXTS, key, tidy_replies
from .professors import MOST, STATES, Professors, last_name
from .track import Track

NUMBERS = {w: n for n, w in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1)} | {"a": 1, "an": 1, "a couple": 2, "a couple of": 2, "a few": 3, "some": 5, "fifteen": 15, "twenty": 20}
_N = r"(?P<n>\d{1,2}|a couple(?: of)?|a few|" + "|".join(sorted((w for w in NUMBERS if " " not in w), key=len, reverse=True)) + r")"
_WHO = r"(?P<who>[\w.'’-]+(?: [\w.'’-]+){0,2}?)"
_WAITING = re.compile(r"who (?:do i (?:need|have) to|should i|haven'?t i|do i still (?:need|have) to|am i supposed to) (?:reply|respond|write|text|get|message|answer|replied|responded|texted|answered)(?: back)?(?: to| back to)?|who(?:'?s| is| are)? (?:still )?waiting (?:for|on) (?:me|a reply|an answer)(?: to (?:reply|answer|respond))?|(?:do i have |are there )?any(?:one|body)?(?: messages)?(?: i need to| to) (?:reply|respond) to|what messages do i (?:need|have) to (?:answer|reply to)")
_OWE = re.compile(rf"what (?:do i (?:still )?owe|did i promise|have i promised) {_WHO}(?: i(?:'d| would) do)?")
_OWED = re.compile(rf"what (?:does {_WHO} (?:still )?owe me|did (?P<who2>[\w.'’-]+(?: [\w.'’-]+)?) promise(?: me)?)")
_ALL_OWED = re.compile(r"what (?:have i promised|did i promise|do i owe)(?: (?:people|everyone|anyone|anybody))?|what are my promises|(?:my|show(?: me)? my) promises|what does (?:everyone|everybody|anyone) owe me")
_FIND = re.compile(rf"(?:find|look for|get|search for)(?: me)?(?: {_N})?(?: more)? (?:(?P<kind>[\w -]{{3,40}}?) )?(?:professors?|profs?)(?: (?:(?:who|that) (?:study|studies|research|researches|work on|works on|do|teach)|in|for|studying|researching|working on|about) (?P<topic>.{{3,90}}?))?(?: (?:near|around|close to) (?P<near>.{{2,50}}))?")
_WRITE = re.compile(rf"(?:write|draft|make)(?: me)?(?: (?:an? )?emails?)?(?: (?:for|to))?(?: (?:the|all(?: the)?|my))?(?: {_N})?(?: more)? ?(?:professor |prof )?(?:emails? to )?(?:the |my )?(?:{_N.replace('?P<n>', '?P<n2>')} )?(?:professors?|profs?)(?: emails?)?(?: (?:(?:who|that) (?:study|research|work on)|in|about) (?P<topic>.{{3,90}}))?")
_SENT = re.compile(r"i (?:just )?(?:sent|emailed)(?: (?:the|my|an) (?:email|follow.?up)(?: to)?| to)? (?:professor|prof|dr|doctor) (?P<who>[\w'’-]+(?: [\w'’-]+)?)(?: (?:the|my|an) (?:email|follow.?up))?")
_ANSWERED = re.compile(r"(?:professor|prof|dr|doctor) (?P<who>[\w'’-]+(?: [\w'’-]+)?) (?:replied|answered|wrote back|got back to me|emailed me back|responded)")
_LIST = re.compile(r"(?:how(?:'?s| is| are)|show(?: me)?|what(?:'?s| is)) (?:my |the )?(?:professors?|professor (?:list|emails?)|internship emails?)(?: (?:going|doing|list))?")
_STYLE = re.compile(r"(?:how do i write|what(?:'?s| is) my writing style|describe (?:my writing|how i write)|what do i sound like)")
_SKIP = re.compile(rf"(?:don'?t (?:help|suggest replies|suggest anything)|stop (?:helping|suggesting replies)|skip (?:messages|texts))(?: me)?(?: with| for| from)?(?: (?:messages|texts))?(?: from| with)? {_WHO}")
_IS_MY = re.compile(r"(?P<who>[\w.'’-]+(?: [\w.'’-]+)?) is (?P<about>my [\w' -]{3,60})")
_THEY_ARE = re.compile(r"(?:(?:oh |no |actually )*)(?:(?:he|she|they|it|that)(?:'?s| is|'?re| are) )?(?P<about>(?:my|an?|the|just an?|just my) [\w' -]{3,60})")
_SHOW = re.compile(rf"(?:help me (?:reply|respond|answer)|(?:suggest|show|give me)(?: me)?(?: some| the| a few)? repl(?:y|ies)|what (?:should|can|do) i (?:say|write|text) back)(?: to| for)? {_WHO}")
_here = None  # the one that's running


def voice_for(kind: str, cloud: bool = True) -> str:
    """How they write, as directions for a brain: "school", "email" or "texts". Works for any part, whether this one is running or not.

    Leave `cloud` on if Claude will read it. Then nothing from their texts is in it while “Claude can use notes from my texts” is off."""
    if _here:
        return _here.voice_for(kind, cloud)
    return styles.voice(read_file(config.DATA / "people" / "style.json", {}), kind, private=cloud and styles.KIND_OF.get(kind) == "texts")


def machine_words(text: str, kind: str = "school") -> list[str]:
    """Phrases in this that sound like a machine wrote them and that they never use themselves."""
    return styles.machine_words(text, _here.avoid(kind) if _here else None)


class People(Part):
    name = "people"
    rule = ("People: you can see who's waiting for a reply, promises both ways, and what's known about each person, and you can put replies on screen with people_offer. You can't send anything: the user presses one, and Vector asks them first. "
            "For internships, professors_find looks for real professors in biology and medicine, and professors_write saves emails to them as Gmail drafts. The user adds their resume and sends them. "
            "Call writing_voice before writing anything in the user's name. Never help check or change writing to get past an AI detector.")
    about = re.compile(r"\b(?:repl(?:y|ies|ied)|respond|owes?|promis\w+|briefing|brief me|catch me up|birthdays?|professors?|internships?|follow.?ups?|waiting (?:for|on) me|texted|messages?)\b", re.I)

    def __init__(self, host) -> None:
        global _here
        super().__init__(host)
        self.settings = {"near": "", "skip": [], "names": [], "about_me": [], **(host.load("settings", {}) or {})}
        self.style = host.load("style", {}) or {}
        self.messages, self._asking = Messages(self), None
        self.track, self.professors = Track(self), Professors(self)
        _here = self

    def start(self) -> None:
        self.host.every(300, self.look)

    def look(self) -> None:
        self.track.check()
        self.professors.check_follow_ups()

    @staticmethod
    def later(job, *given) -> None:
        """Slow things never hold up the screen."""
        Thread(target=job, args=given, name="people", daemon=True).start()

    def refresh(self) -> None:
        self.host.show(self.data())

    def save_settings(self) -> None:
        self.host.save("settings", self.settings)
        self.refresh()

    # What Claude may know
    def texts_ok(self) -> bool:
        return bool(self.host.choices and self.host.choices.now.get("brain_texts") is True)

    def may_tell(self, app: str) -> bool:
        return app not in TEXTS or self.texts_ok()

    # How you write
    def learn_style(self, samples: list[dict]) -> dict:
        """Measures everything again from these. Hand it all the samples you have, not only the new ones."""
        self.style = styles.study(samples, self.host.now().date(), self.style)
        self.host.save("style", self.style)
        self.refresh()
        return self.style

    def voice_for(self, kind: str, cloud: bool = True) -> str:
        return styles.voice(self.style, kind, private=cloud and styles.KIND_OF.get(kind, kind) == "texts" and not self.texts_ok())

    def avoid(self, kind: str) -> list[str]:
        return self.style.get("kinds", {}).get(kind, {}).get("measured", {}).get("avoid") or list(styles.MACHINE)

    def fix_style(self, kind: str, line: str = "", drop: str = "", undo: str = "") -> bool:
        """You corrected what it says about you, took away an example, or took a correction back."""
        if kind not in styles.KINDS:
            return False
        one = self.style.setdefault("kinds", {}).setdefault(kind, {})
        fixes, line = one.setdefault("fixes", []), " ".join(line.split())[:200]
        if line and not never(line) and line not in fixes:
            fixes.append(line)
        if undo in fixes:
            fixes.remove(undo)
        if drop:
            one.setdefault("dropped", []).append(drop)
            one["examples"] = [x for x in one.get("examples", []) if x["id"] != drop]
        self.host.save("style", self.style)
        self.refresh()
        return True

    # Messages come in and go out
    def arrived(self, message: dict) -> None:
        """Returns at once. The replies show up on a card a few seconds later."""
        if message.get("app") == "Gmail" and (p := self.professors.heard_from(f"{message.get('to', '')} {message.get('who', '')}")):
            self.host.say(f"Professor {last_name(p['name'])} wrote back to you.")
        if item := self.messages.arrived(message):
            self.refresh()
            self.later(self.messages.suggest, item["id"])

    def answered(self, message: dict) -> None:
        self.messages.answered(message)
        self.refresh()
        self.later(self.track.wrote, message)

    def about_person(self, who: str, cloud: bool) -> str:
        """What's known about someone, without anything from texts if Claude would read it and mustn't."""
        out, p = [], self.messages.find_person(who)
        if p:
            if p["sure"] and p["about"]:
                out.append(f"They're {p['about']}.")
            if p["topic"] and (not cloud or self.may_tell(p.get("topic_from", ""))):
                out.append(f"Last talked about: {p['topic']}.")
        if self.host.mind is not None and (note := self.host.mind.get(p["name"] if p else who)) and note.kind == "person":
            if note := self.host.mind.without(note, ("texts",) if cloud and not self.texts_ok() else ()):
                out += [note.about] * bool(note.about) + [f.text for f in note.facts[-6:]]
        out += [self.track.in_words(x) for x in self.track.open(p["name"] if p else who, cloud=cloud)]
        return "\n".join(f"- {x}" for x in dict.fromkeys(out))

    # Said out loud
    def answer(self, text: str) -> str | None:
        said = " ".join(re.sub(r"[?!,.]+(?=\s|$)", " ", text.lower().replace("’", "'")).split())
        said = re.sub(r"^(?:(?:hey |ok )?vector |please |can you |could you |okay |so )+|(?: please| vector| right now| for me)+$", "", said)
        if _WAITING.fullmatch(said):
            return self.say_waiting()
        if _ALL_OWED.fullmatch(said):
            return self.say_promises("", "them" if "owe me" in said else "me")
        if m := _OWE.fullmatch(said):
            return self.say_promises(m["who"], "me")
        if m := _OWED.fullmatch(said):
            return self.say_promises(m["who"] or m["who2"], "them")
        if (m := _FIND.fullmatch(said)) and "email" not in said:
            topic = " ".join(filter(None, (m["kind"] if m["kind"] not in ("some", "good", "more", "real", "college", "university") else "", m["topic"])))
            return self.start_finding(self.number(m["n"]) or 5, re.sub(r"^(?:in|on|about|who study) ", "", topic), (m["near"] or "").title() if m["near"] not in ("me", "here", "my house", "us") else "")
        if m := _WRITE.fullmatch(said):
            return self.start_writing(self.number(m["n"] or m["n2"]), re.sub(r"^(?:who|that|in|about|for) (?:study |research )?", "", m["topic"] or ""))
        for pattern, state in ((_SENT, "sent"), (_ANSWERED, "replied")):
            if (m := pattern.fullmatch(said)) and (p := self.professors.mark(m["who"], state)):
                return self.say_marked(p)
        if _LIST.fullmatch(said):
            return self.say_professors()
        if _STYLE.fullmatch(said):
            return self.say_style()
        if (m := _SHOW.fullmatch(said)) and (item := self.waiting_from(m["who"])):
            self.later(self.show_replies, item["id"])
            return f"Here's what you could say to {item['who']}."
        if (m := _SKIP.fullmatch(said)) and (p := self.messages.find_person(m["who"])):
            self.skip(p["name"])
            return f"All right, I won't suggest replies to {p['name']}."
        if (m := _IS_MY.fullmatch(said)) and (p := self.messages.find_person(m["who"])) and not never(said):
            self.messages.who_is(p["name"], self.to_you(m["about"]))
            self.refresh()
            return f"Got it. {p['name']} is {self.to_you(m['about'])}."
        return None

    def wants(self, text: str) -> bool:
        """Only right after it asked you who someone is."""
        who, until = self._asking or ("", None)
        return bool(who and self.host.now() < until and _THEY_ARE.fullmatch(self.plain(text)) and not never(text))

    def reply(self, text: str) -> str:
        who, about = self._asking[0], self.to_you(_THEY_ARE.fullmatch(self.plain(text))["about"])
        self._asking = None
        self.messages.who_is(who, about)
        self.refresh()
        return f"Thanks. {who} is {about}."

    plain = staticmethod(lambda text: " ".join(re.sub(r"[?!,.]+(?=\s|$)", " ", text.lower().replace("’", "'")).split()))
    to_you = staticmethod(lambda about: re.sub(r"^(?:just )?(my|an?|the)\b", lambda m: "your" if m[1] == "my" else m[1], about))
    number = staticmethod(lambda said: 0 if not said else int(said) if said.isdigit() else NUMBERS.get(said.strip(), 0))

    def waiting_from(self, name: str) -> dict | None:
        k = key(name)
        return next((x for x in reversed(self.messages.waiting()) if k == key(x["who"]) or k in key(x["who"]).split() or (x["group"] and k == key(x["group"]))), None)

    def say_waiting(self) -> str:
        found = self.messages.waiting()[::-1]
        if not found:
            return "Nobody's waiting for a reply."
        first = "; ".join(f"{x['who']}{' ' + self.wanting(x['wants']) if x['wants'] else ''}" for x in found[:3])
        return f"{len(found)} {'person is' if len(found) == 1 else 'people are'} waiting. {first}." + (f" And {len(found) - 3} more on the People page." if len(found) > 3 else "")

    @staticmethod
    def wanting(wants: str) -> str:
        """“They want to know if you're free” reads better after a name as “wants to know if you're free”."""
        said = re.sub(r"^(?:they|he|she|the sender|the person|\w+) (?=want|ask|need)", "", wants.strip().rstrip("."), flags=re.I)
        said = re.sub(r"^(want|ask|need)\b", r"\1s", said, flags=re.I)
        return said[:1].lower() + said[1:] if re.match(r"(?:wants|asks|needs|asking|wanting)\b", said, re.I) else f"says: {said}"

    def say_promises(self, who: str, by: str) -> str:
        p = self.messages.find_person(who) if who else None
        name = p["name"] if p else who.title()
        found = self.track.open(name if who else "", by)
        if not found and who and not p:
            found = [x for x in self.track.open("", by) if key(who) in key(x["who"]).split()]
        if not found:
            return (f"Nothing that I know of. You haven't promised {name} anything." if who else "You don't owe anyone anything that I know of.") if by == "me" else (f"{name} hasn't promised you anything that I know of." if who else "Nobody owes you anything that I know of.")
        one = lambda x: (f"{x['what']}{' for ' + x['who'] if not who and by == 'me' and key(x['who']) not in key(x['what']) else ''}{' by ' + self.track.day_name(x['when']) if x['when'] else ''}")
        if by == "me":
            return f"You promised{' ' + name if who else ''} you'd " + ", and ".join(one(x) for x in found[:4]) + "."
        return " ".join(self.track.in_words(x) for x in found[:4])

    def say_professors(self) -> str:
        n = {s: sum(p["state"] == s for p in self.professors.list) for s in STATES}
        if not self.professors.list:
            return "There's nobody on the list yet. Say, find me five professors who study memory."
        parts = [f"{n[s]} {named}" for s, named in (("found", "found"), ("drafted", "in your drafts"), ("sent", "sent"), ("followed", "followed up"), ("replied", "replied")) if n[s]]
        return f"You have {len(self.professors.list)} professor{'s' * (len(self.professors.list) != 1)}: {', '.join(parts)}."

    def say_marked(self, p: dict) -> str:
        if p["state"] == "replied":
            return f"Nice. I've marked that Professor {last_name(p['name'])} replied, so there won't be any follow-ups."
        after = self.professors.next_follow_up(p)
        return "Got it." + (f" If they don't answer, I'll put a follow-up in your drafts {('on ' if (after[1] - self.host.now().date()).days > 1 else '')}{self.track.day_name(after[1].isoformat())}." if after else " That was the last follow-up.")

    def say_style(self) -> str:
        for kind in ("school", "email", "texts"):
            if about := self.style_lines(kind):
                return f"{'In school writing, y' if kind == 'school' else 'In emails, y' if kind == 'email' else 'In texts, y'}{about[0][1:]} {' '.join(about[1:4])} The rest is on the People page."
        return "I haven't read enough of your writing yet."

    def style_lines(self, kind: str) -> list[str]:
        return styles.lines(self.style.get("kinds", {}).get(kind, {}).get("measured") or {}, kind)

    # Professors
    def start_finding(self, count: int, topic: str = "", near: str = "") -> str:
        count = max(1, min(count, MOST))
        self.host.background(f"Finding {count} professor{'s' * (count != 1)}", lambda report, cancel: self.professors.find(count, topic, near, report, cancel))
        return f"On it. I'll look for {count} professor{'s' * (count != 1)}{(' who study ' if count != 1 else ' who studies ') + topic if topic else ' in biology and medicine'}, and check each one's page."

    def start_writing(self, count: int = 0, topic: str = "", only: list[str] | None = None) -> str:
        n = len(only) if only else count or len(self.professors.ready())
        if not n:
            return "There's nobody left to write to. Tell me how many professors to find first."
        n = min(n, MOST)
        self.host.background(f"Writing to {n} professor{'s' * (n != 1)}", lambda report, cancel: self.professors.draft_many(n, topic, report, cancel, only))
        return f"I'll write {n} email{'s' * (n != 1)} and leave {'them' if n != 1 else 'it'} in your Gmail drafts. You send {'them' if n != 1 else 'it'} yourself."

    # For a brain
    def notes(self, text: str, cloud: bool) -> str:
        t, out, now = self.track, [], self.host.now()
        waiting = [x for x in self.messages.waiting()[::-1] if not cloud or self.may_tell(x["app"])]
        if waiting:
            out.append("Waiting for a reply from the user: " + "; ".join(f"{x['who']} on {x['app']}" + (f", {self.wanting(x['wants'])}" if x["wants"] else "") + (f", due {t.day_name(x['deadline'])}" if x["deadline"] and t.day(x["deadline"], ahead=True) else "") for x in waiting[:8]) + ".")
        for by, title in (("me", "The user promised"), ("them", "Promised to the user")):
            if found := t.open(by=by, cloud=cloud):
                out.append(f"{title}: " + "; ".join(f"{x['who']}: {x['what']}" + (f", by {t.day_name(x['when'])}" if x["when"] else "") for x in found[:8]) + ".")
        if quiet := [a for a in t.asked if (now - datetime.fromisoformat(a["when"]).replace(tzinfo=None)).days >= 2 and (not cloud or self.may_tell(a["app"]))]:
            out.append("No answer yet to the user: " + ", ".join(a["who"] for a in quiet[:6]) + ".")
        if soon := t.birthdays(cloud=cloud):
            out.append("Birthdays: " + ", ".join(f"{who} {t.day_name(on)}" for who, on in soon) + ".")
        if self.professors.list and re.search(r"professor|intern|follow|brief|catch me up", text, re.I):
            out.append(self.say_professors().replace("You have", "Professors for internships:", 1))
        return "\n".join(out)

    def tools(self) -> list[Tool]:
        many = {"type": "integer", "minimum": 1, "maximum": MOST}
        return [
            Tool("people_waiting", "Who is waiting for a reply from the user, what they promised people and what people promised them.", {}, lambda: self.notes("briefing", cloud=True) or "Nobody is waiting, and there are no open promises."),
            Tool("people_about", "What's known about one person: who they are to the user, the last thing talked about, and promises.", {"name": words("Their name")}, lambda name: self.about_person(name, cloud=True) or f"Nothing is known about {name}."),
            Tool("people_offer", "Puts up to three replies you wrote on screen, for someone who's waiting. Call writing_voice first. This doesn't send anything: the user picks one, can change it, and is asked before it goes.",
                 {"name": words("Who it's for"), "replies": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 3}}, self.offer, steps=lambda name, **_: f"Writing replies to {name}"),
            Tool("people_promise", "Writes down a promise the user made to someone, or someone made to the user, when the user says so. Never for money.",
                 {"who": words("The other person"), "by": {"enum": ["me", "them"], "description": "me if the user promised it"}, "what": words("What was promised, starting with a verb"), "when": words("YYYY-MM-DD, or empty")}, self.add_promise, optional=("when",)),
            Tool("writing_voice", "How the user writes, with real examples. Call it before writing anything in their name.", {"kind": {"enum": list(styles.KINDS)}}, lambda kind: self.voice_for(kind, cloud=True)),
            Tool("professors_find", "Finds real professors for biology and medicine internships and checks each one's page. It runs in the background, and the user hears when it's done.",
                 {"count": many, "topic": words("What they study, such as memory. Empty for any"), "near": words("A city, only if the user named one just now")}, lambda count, topic="", near="": self.start_finding(int(count), topic, near), optional=("topic", "near")),
            Tool("professors_list", "The professors found so far, where each one stands, and the pages their facts came from.", {}, self.list_for_brain),
            Tool("professors_write", "Writes emails to professors on the list and saves them as Gmail drafts, never sending. It finds more people first if there aren't enough. Runs in the background.",
                 {"count": many, "topic": words("Only ones who study this. Empty for any")}, lambda count, topic="": self.start_writing(int(count), topic), optional=("topic",)),
            Tool("professors_mark", "Notes that the user sent an email or follow-up to a professor, or that a professor replied. Only when the user says so.", {"name": words("The professor"), "state": {"enum": ["sent", "replied"]}},
                 lambda name, state: self.say_marked(p) if (p := self.professors.mark(name, state)) else f"There's no {name} on the list, or more than one."),
        ]

    def offer(self, name: str, replies: list[str]) -> str:
        item, replies = self.waiting_from(name), tidy_replies(replies)
        if not item:
            return f"{name} isn't waiting for a reply, so there's nobody to send it to."
        if not replies:
            return "Those had blanks in them. Write them so they can be sent as they are."
        item["replies"] = replies
        self.messages.save()
        self.host.pop(self.messages.card(item))
        self.refresh()
        return "They're on screen. The user picks one, and Vector asks before it sends."

    def add_promise(self, who: str, by: str, what: str, when: str = "") -> str:
        p = self.messages.find_person(who)
        kept = self.track.promise(by, p["name"] if p else who, what, when)
        self.refresh()
        return self.track.in_words(kept) if kept else "I didn't write that down. Either it's there already, or it's something I never save, such as money."

    def list_for_brain(self) -> str:
        return "\n".join(f"{p['name']}, {p['title']}, {p['school']}{', near the user' if p['near'] else ''}. {p['state']}. Studies {p['field']}. " + " ".join(f"{f['text']} ({f['url']})" for f in p["facts"][:3]) + (f" Paper: “{p['paper']['title']}” ({p['paper']['url']})" if p["paper"] else "") for p in self.professors.list) or "Nobody yet."

    # Pressed on a card or on the screen
    def told(self, what: str, value) -> None:
        """On the main thread, so anything slow goes to one of its own."""
        given = value if isinstance(value, dict) else {}
        item = self.messages.get(str(given.get("to") or value or ""))
        if what == "reply":  # {to, text}, from a card or from the words you edited on the screen
            self.later(self.send, str(given.get("to") or ""), str(given.get("text") or ""))
        elif what == "more" and item:
            self.later(self.show_replies, item["id"], str(given.get("wish") or ""), True)
        elif what == "done_with" and item:
            item["state"] = "let go"
            self.messages.save()
            self.host.drop(f"message:{item['id']}")
        elif what in ("who_right", "who_wrong") and item:
            someone = self.messages.person(item["who"])
            if what == "who_right":
                self.messages.who_is(someone["name"], someone["about"], someone["relation"])
            else:
                someone.update(relation="", about="")
                self._asking = (someone["name"], self.host.now() + timedelta(seconds=60))
                self.messages.save()
                self.host.say(f"Who is {someone['name']}?")
            self.host.pop(self.messages.card(item, ask_who=False))
        elif what == "who":  # {name, about}
            if given.get("name") and str(given.get("about") or "").strip() and not never(str(given["about"])):
                self.messages.who_is(str(given["name"]), self.to_you(str(given["about"])))
        elif what == "remind" and item:
            self.later(self.remind, item)
        elif what in ("skip", "unskip") and str(value or "").strip():
            self.skip(str(value), what == "skip")
        elif what == "show_waiting":
            for x in [x for x in self.messages.waiting() if x["replies"]][-3:]:
                self.host.pop(self.messages.card(x))
        elif what == "follow_up":
            self.later(self.follow_up, str(value))
        elif what == "let_go":
            with self.track.lock:
                self.track.asked = [a for a in self.track.asked if a["id"] != value]
                self.track.save()
        elif what in ("kept", "not_kept"):
            self.track.finish(str(value), what == "kept")
        elif what == "settings":  # {near, about_me}, about_me with one thing on each line
            if "near" in given:
                self.settings["near"] = " ".join(str(given["near"]).split())[:80]
            if "about_me" in given:
                self.settings["about_me"] = [x[:240] for x in (" ".join(line.split()).lstrip("-• ") for line in str(given["about_me"]).splitlines()) if x and not never(x)][:30]
            self.save_settings()
        elif what == "find" and given:
            self.host.say(self.start_finding(self.number(str(given.get("count") or "5")) or 5, str(given.get("topic") or "")))
        elif what == "write":
            self.host.say(self.start_writing(only=[str(value)]) if value and value != "all" else self.start_writing())
        elif what in ("prof_sent", "prof_replied"):
            if p := self.professors.mark(str(value), "sent" if what == "prof_sent" else "replied"):
                self.host.say(self.say_marked(p))
        elif what == "prof_drop":
            with self.professors.lock:
                self.professors.list = [p for p in self.professors.list if p["id"] != value]
            self.professors.save()
        elif what == "open_page":
            if any(value in (p["page"], p["email_page"], (p["paper"] or {}).get("url"), *(f["url"] for f in p["facts"])) for p in self.professors.list):
                self.host.open(str(value))
        elif what == "style_fix":
            self.fix_style(str(given.get("kind")), str(given.get("line") or ""))
        elif what == "style_undo":
            self.fix_style(str(given.get("kind")), undo=str(given.get("line") or ""))
        elif what == "style_drop":
            self.fix_style(str(given.get("kind")), drop=str(given.get("id") or ""))
        self.refresh()

    def send(self, id: str, text: str) -> None:
        self.host.say(self.messages.send(id, text))

    def show_replies(self, id: str, wish: str = "", fresh: bool = False) -> None:
        item = self.messages.get(id)
        if item and item["replies"] and not fresh:
            self.host.pop(self.messages.card(item))
        elif not self.messages.suggest(id, wish=wish, wait=False):
            self.host.say("I couldn't think of replies just now.")

    def follow_up(self, id: str) -> None:
        """Three ways to follow up on something you asked, sent the same careful way as a reply."""
        a = next((a for a in self.track.asked if a["id"] == id), None)
        if not a:
            return
        item = {"id": f"f{a['id']}", "who": a["who"], "group": "", "text": f"(No answer yet.) You wrote: {a['text']}", "app": a["app"], "when": self.host.now().isoformat(timespec="seconds"), "to": a["to"], "subject": "", "mentioned": None, "before": [], "state": "waiting", "wants": "",
                "replies": [], "topic": "", "deadline": "", "deadline_what": "", "nudged": "follow-up", "formal": False, "turn": 1, "private": False}
        with self.messages.lock:
            self.messages.items = [x for x in self.messages.items if x["id"] != item["id"]] + [item]
        self.show_replies(item["id"], "follow up in a friendly way on what the student wrote, because there's been no answer", True)

    def remind(self, item: dict) -> None:
        day = datetime.fromisoformat(item["deadline"])
        when = next((t for t in (day - timedelta(hours=6), day + timedelta(hours=8)) if t > self.host.now()), None)  # 6 the evening before, or 8 that morning
        what = item["deadline_what"] or item["wants"] or f"Reply to {item['who']}"
        if when and self.host.day and self.host.day.add_reminder(what[:1].upper() + what[1:], when):
            self.host.say(f"I'll remind you {self.track.day_name(when.date().isoformat())} at {when:%-I %p}.")
        else:
            self.host.say("I couldn't add that reminder.")

    def skip(self, name: str, on: bool = True) -> None:
        self.settings["skip"] = [s for s in self.settings["skip"] if key(s) != key(name)] + [name.strip()[:80]] * on
        if on:
            for x in self.messages.waiting():
                if key(name) in (key(x["who"]), key(x["group"])):
                    x["state"] = "let go"
                    self.host.drop(f"message:{x['id']}")
            self.messages.save()
        self.save_settings()

    # The screen
    def data(self) -> dict:
        t, now = self.track, self.host.now()
        with self.messages.lock:
            when = lambda iso: (lambda at: f"{at:%-I:%M %p}" if at.date() == now.date() else t.day_name(at.date().isoformat()).capitalize())(datetime.fromisoformat(iso).replace(tzinfo=None))
            people = sorted((p for p in self.messages.people.values() if p["seen"]), key=lambda p: p["seen"], reverse=True)[:40]
            return {
                "waiting": [{"id": x["id"], "who": x["who"], "about": self.messages.person(x["who"])["about"], "app": x["app"], "group": x["group"], "text": x["text"][-600:], "wants": x["wants"], "replies": x["replies"], "when": when(x["when"]), "formal": x["formal"],
                             "due": t.day_name(x["deadline"]) if x["deadline"] and t.day(x["deadline"], ahead=True) else "", "old": (now - datetime.fromisoformat(x["when"]).replace(tzinfo=None)).days >= 2} for x in self.messages.waiting()[::-1][:12]],
                "promises": [{"id": p["id"], "by": p["by"], "who": p["who"], "what": p["what"][:1].upper() + p["what"][1:], "when": t.day_name(p["when"]).capitalize() if p["when"] else "", "late": bool(p["when"] and p["when"] < now.date().isoformat())} for p in t.open()[:30]],
                "people": [{"name": p["name"], "about": p["about"], "relation": p["relation"], "sure": p["sure"], "topic": p["topic"], "when": when(p["seen"]), "from": p["from"], "owe": len(t.open(p["name"], "me")), "owed": len(t.open(p["name"], "them")),
                            "birthday": f"{datetime.strptime('2024-' + p['birthday'], '%Y-%m-%d'):%B %-d}" if p["birthday"] else "", "skip": any(key(s) == key(p["name"]) for s in self.settings["skip"])} for p in people],
                "skip": self.settings["skip"], "near": self.settings["near"], "about_me": self.settings["about_me"],
                "professors": [self.professor_row(p) for p in self.professors.list],
                "style": [{"kind": k, "name": name, "lines": self.style_lines(k), "examples": one.get("examples", []), "fixes": one.get("fixes", []), "samples": (one.get("measured") or {}).get("samples", 0)} for k, name in styles.KINDS.items() for one in [self.style.get("kinds", {}).get(k, {})]]}

    def professor_row(self, p: dict) -> dict:
        after, last = self.professors.next_follow_up(p), p["emails"][-1] if p["emails"] else None
        return {**{k: p[k] for k in ("id", "name", "title", "school", "place", "near", "lab", "field", "email", "page", "facts", "paper", "doubts", "state")}, "draft": last and {k: last[k] for k in ("subject", "body", "again", "in_gmail", "changed")},
                "to_send": bool(last and len(p["emails"]) > len(p["sent"])), "next": self.track.day_name(after[1].isoformat()) if after else "", "can_write": bool(p["facts"] or p["paper"])}


part = People
