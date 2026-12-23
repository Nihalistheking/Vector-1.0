"""The conversation you have by text, and on calls from your phone. The Mac's Chat page and your phone show the same one.

It shares Vector's memory of what was said, but nothing in it is said out loud on the Mac.
"""
from __future__ import annotations

import base64
import json
import logging
import re
import time
from collections import deque
from datetime import datetime
from queue import Queue
from threading import Event, RLock, Thread, Timer, current_thread

import numpy as np

from ..brain.base import BrainError
from ..core import commands
from ..core.text import Sentences, speakable, strip_working, without, without_cards, without_working
from ..ears.interrupt import CUT_IN, STOP
from ..ears.wake import FRAME, NOTHING, PER_SECOND, Talking, without_name
from ..hands import texting
from ..hud import cards

log = logging.getLogger("vector.phone")
BYE = re.compile(r"^\W*(?:ok(?:ay)?\W+|all right\W+|thanks?(?: you)?\W+)*(?:good ?bye|bye(?:[\s-]?bye)?|hang up|end (?:the |this )?call|talk (?:to you )?(?:later|soon)|that(?:'s| is|’s) (?:all|it)(?: for now)?)\b[\w\s,.!'’]{0,24}$", re.I)
HOUR = 3600
SEEN_WITHIN = 4  # how many seconds your phone gets to put something on its screen before it buzzes instead
SAID = {("messages", False): ", by text message", ("mac", False): ", by text", ("phone", False): ", by text from their phone", ("phone", True): ", on a call from their phone"}
RULE = ("A message marked \"by text\" is one the user typed in a chat, and your answer is read there, not heard: links and short plain lists are fine. If it's from their phone, they're probably away from this Mac, "
        "so don't put things on its screen unless they ask. Cards show up in the chat instead. \"By text message\" means your answer arrives in Messages like a friend's text: keep it short and plain, "
        "with no headings or tables, and never use a card there, because it can't be shown. Put everything in the words. Photos and files they text you are listed with their message, so look at them first.")
LOOKS = {"look", "show_waiting", "due", "turn_up", "open"}         # buttons that only make sense in front of the Mac
PRESSES = {"stop_timer", "stop_job", "music"}                      # what a card on the phone may do, along with its own part's buttons


class Turn:
    def __init__(self, text: str, where: str, aloud: bool, files: list[str] = ()) -> None:
        self.text, self.where, self.aloud, self.files, self.cancel = text, where, aloud, list(files), Event()


def packed(sound: np.ndarray) -> str:
    """Vector's voice, made lighter for the trip: 16,000 numbers a second instead of 24,000, with nothing you'd miss on a phone."""
    n = len(sound) * 2 // 3
    light = np.fft.irfft(np.fft.rfft(sound)[:n // 2 + 1], n) * (n / len(sound)) if n else sound
    return base64.b64encode((np.clip(light, -1, 1) * 32_000).astype("<i2").tobytes()).decode()


def for_phone(card: dict) -> dict:
    """The same card, without the buttons and links that only work on the Mac."""
    fits = lambda b: b.get("do") in PRESSES or (card.get("part") and b.get("do") not in LOOKS)
    out = {**card, "buttons": [b for b in card.get("buttons") or [] if fits(b)]}
    if isinstance(card.get("items"), list):
        out["items"] = [{k: v for k, v in x.items() if k != "open" or str(v).startswith("https://")} if isinstance(x, dict) else x for x in card["items"]]
    return out


class Chat:
    def __init__(self, app) -> None:
        self.app = app
        self.lines: list = []                       # phones with the page open right now
        self.on_mac = lambda what, value: None      # the Mac's own Chat page
        self.recent: deque = deque(maxlen=80)       # the chat so far, for when a page is opened again: [what, value, when]
        self.asking: dict | None = None             # a question waiting for your yes
        self.state, self.saying = "idle", ""
        self.call: Call | None = None
        self.last, self.at = "voice", -HOUR         # how you last spoke to Vector: voice, mac or phone
        self.turn: Turn | None = None
        self._turns: list[Turn] = []
        self._unanswered = ""                       # what you've said on a call, until Vector starts to answer
        self.buzz = lambda text, title="Vector", keep=0, topic="": None  # sends a notification to your phone (see push.py)
        self.can_buzz, self.push_key = lambda: False, lambda: ""
        self._nudges, self._unseen = 0, {}          # what your phone hasn't shown yet
        self.text, self.texts = lambda words: False, None  # Vector's own contact in Messages (see texts.py)
        self._unsent = ""                           # what's still to go there
        self._lock, self._todo = RLock(), Queue()
        self._worker = Thread(target=self._work, name="chat", daemon=True)
        self._worker.start()

    # To the screens
    def send(self, what: str, value=None) -> None:
        with self._lock:
            if what == "state":
                self.state = value
            elif what in ("you", "vector"):
                self.recent.append([what, value, time.time()])
            elif what == "you_again":  # the rest of what you were saying, so it replaces the first half
                at = next((i for i in range(len(self.recent) - 1, -1, -1) if self.recent[i][0] == "you"), None)
                if at is not None:
                    self.recent[at] = ["you", value, time.time()]
            elif what == "card":
                at = next((i for i, x in enumerate(self.recent) if x[0] == "card" and x[1]["id"] == value["id"]), None)
                if at is not None:
                    del self.recent[at]
                self.recent.append([what, value, time.time()])
            for line in list(self.lines):
                line.put((what, value))
        if what not in ("audio", "hush", "ended", "seen"):
            self.on_mac(what, value)

    def everything(self) -> dict:
        return {"chat": list(self.recent), "saying": self.saying, "state": self.state, "asking": self.asking, "call": bool(self.call), "push": self.push_key() if self.lines else ""}

    def connect(self, line) -> None:
        with self._lock:
            self.lines.append(line)
            line.put(("before", self.everything()))
        self.app.phoneChanged()

    def leave(self, line) -> None:
        with self._lock:
            if line in self.lines:
                self.lines.remove(line)
        self.app.phoneChanged()
        if self.call:
            later = Timer(30, self.check)
            later.daemon = True
            later.start()

    def let_go(self) -> None:
        """Closes every phone's page, such as when you remove them."""
        self.end_call()
        with self._lock:
            lines, self.lines = self.lines, []
        for line in lines:
            line.put(None)

    def check(self) -> None:
        """Ends a call that has gone silent on us, such as when the phone lost its signal."""
        if self.call and time.monotonic() - self.call.fed > 30:
            self.end_call()

    # Where you are
    def spoke(self, where: str) -> None:
        self.last, self.at = where, time.monotonic()

    @property
    def from_phone(self) -> bool:
        """Whether what's being answered on this very thread came from your phone."""
        return current_thread() is self._worker and bool(self.turn) and self.turn.where in ("phone", "messages")

    @property
    def by_message(self) -> bool:
        return bool(self.turn) and self.turn.where == "messages"

    def where_to_ask(self):
        """Questions come up in the chat if that's how you last spoke to Vector. Otherwise it asks out loud on the Mac."""
        return self.ask if self.last != "voice" and time.monotonic() - self.at < HOUR else None

    def ask(self, question: dict | None) -> None:
        self.asking = question
        self.send("ask", question)
        if question and self.call:
            self._aloud(question["text"])
        elif question and self.last == "messages":
            self.flush()
            self.text("\n".join(filter(None, [question["text"], question["detail"], "Reply yes or no."])))
        elif question and self.last == "phone":
            self.nudge(question["text"], "I need a yes or no", 300, "ask", lambda: self.asking is question)

    # Notifications
    def nudge(self, text: str, title: str = "Vector", keep: int = 12 * HOUR, topic: str = "", still=lambda: True) -> bool:
        """Buzzes your phone, unless it's open and shows this within a few seconds. True if it reaches you either way."""
        if self.call or not self.can_buzz():
            return bool(self.lines)
        if not self.lines:
            self.buzz(text, title, keep, topic)
            return True
        with self._lock:
            self._nudges += 1
            n = self._nudges
            later = self._unseen[n] = Timer(SEEN_WITHIN, lambda: self._unseen.pop(n, None) and still() and self.buzz(text, title, keep, topic))
            later.daemon = True
            later.start()
        self.send("seen", n)
        return True

    def seen(self, n: int = 0) -> None:
        """Your phone says that one is on its screen. With no number, everything so far is."""
        for k in [n] if n else list(self._unseen):
            if later := self._unseen.pop(k, None):
                later.cancel()

    def show(self, card: dict) -> None:
        if self.by_message:
            self._unsent += f"\n{cards.in_words(card)}"
        else:
            self.send("card", for_phone(card))

    # Vector's own contact in Messages
    def flush(self) -> None:
        """Texts what it has said so far, such as "let me check" before it goes and looks."""
        words, self._unsent = self._unsent.strip(), ""
        if words:
            self.text(words)

    def step(self, what: str) -> None:
        self.send("step", what)
        if self.by_message:
            self.flush()

    def _on_it(self, turn: Turn) -> None:
        if self.turn is turn and not turn.cancel.is_set() and not self.asking and not self.saying.strip():
            self.text("On it.")

    def tell(self, line: str, card: dict | None = None, keep: int = 12 * HOUR) -> bool:
        """News you didn't just ask for, such as a finished job. True if it reached your phone, so the Mac needn't say it."""
        if self.last == "messages" and time.monotonic() - self.at < 12 * HOUR:
            if line:
                self.send("vector", line)
            return self.text(line) if line else False
        if self.last != "phone" or time.monotonic() - self.at > 12 * HOUR:
            return False
        if card:
            self.show(card)
        if line:
            self.send("vector", line)
            if self.call:
                self._aloud(line)
            return self.nudge(speakable(line), keep=keep)
        return bool(self.lines)

    # From you
    def say(self, text: str, where: str = "phone", aloud: bool = False, files: list[str] = ()) -> None:
        text = text.strip()[:4000]
        if not text:
            return
        self.spoke(where)
        if where == "phone":
            self.seen()
        if self.asking:
            if self.app.approvals.hear(text) is not None:
                self.send("you", text)
                return
            self.app.approvals.answer(False)  # you said something else, so that's a no, and a new request
        if (command := commands.spot(text)) and command.do == "stop":
            self.send("you", text)
            self.stop()
            if where == "messages":
                self.text("Okay, stopped.")
            if re.search(r"\b(?:everything|all)\b", text, re.I):
                self.app.jobs.stop()
            return
        joined = aloud and self._unanswered
        if joined:
            text = f"{self._unanswered} {text}"
        if aloud:
            self.stop()  # on a call the newest thing you said is what counts. Texts wait their turn
        turn = Turn(text, where, aloud, files)
        self.send("you_again" if joined else "you", text)
        with self._lock:
            self._turns.append(turn)
        self._todo.put(turn)

    def stop(self) -> None:
        with self._lock:
            turns = list(self._turns)
        for turn in turns:
            turn.cancel.set()
        if self.asking:
            self.app.approvals.answer(False)

    def answer(self, yes: bool) -> None:
        if self.asking:
            self.app.approvals.answer(yes)

    def press(self, id: str, what: str, value) -> None:
        """A button on a card in the phone's chat. Only the ones that card really has."""
        card = next((x[1] for x in self.recent if x[0] == "card" and x[1]["id"] == id), None)
        if card and what in PRESSES:
            self.app.told(what, value)
        elif card and card.get("part") and any(b.get("do") == what for b in card.get("buttons") or []):
            self.app.told("part", {"name": card["part"], "what": what, "value": value})

    # Answering
    def _work(self) -> None:
        while True:
            turn = self._todo.get()
            try:
                if not turn.cancel.is_set():
                    self.turn = turn
                    self._answer(turn)
            except Exception:
                log.exception("The chat failed")
            finally:
                self.turn = None
                with self._lock:
                    self._turns.remove(turn)

    def _answer(self, turn: Turn) -> None:
        app, session, text, whole = self.app, self.app.session, turn.text, []
        private = texting.wants_reading(text) is not None or texting.wants_sending(text) is not None
        asked, cloud, at_once = f"[{datetime.now():%-I:%M %p}{SAID.get((turn.where, turn.aloud), '')}] {text}", False, None
        personal, session._looked = False, False
        self.saying, self._unanswered = "", text if turn.aloud else ""
        self.send("state", "thinking")
        if turn.files:
            app.dropped = (time.monotonic(), turn.files)  # listed with the question, the same as files dropped on the window
        waiting = Timer(max(.1, session.fill_after or 3), self._fill, (turn,))
        waiting.daemon = True
        if turn.aloud:
            waiting.start()
        elif turn.where == "messages":
            waiting = Timer(12, self._on_it, (turn,))
            waiting.daemon = True
            waiting.start()
        lines = Sentences(quick_start=True)

        def out(piece: str) -> None:
            if turn.aloud:
                for line in lines.feed(piece):
                    self._line(turn, line)
            elif piece:
                self._piece(piece)
        try:
            for card in app.cardsFor(text) if turn.where != "messages" else ():
                self._card(turn, card)
            if at_once := session.before(text):
                whole.append(at_once)
                if not (at_once == "Here you are." and self._unsent.strip()):  # a text says what's on the card instead
                    out(at_once)
            else:
                pick = app.brains.pick(text)
                while True:
                    try:
                        cloud = pick.brain.cloud
                        personal = self._read_out(turn, text, asked, pick, whole, out)
                        break
                    except BrainError as e:  # it couldn't, so the next best steps in
                        if whole or turn.cancel.is_set() or not (following := app.brains.after(pick, str(e))):
                            raise
                        pick = following
                if not whole and not turn.cancel.is_set():
                    raise BrainError("I lost my train of thought there. Could you ask me again?")
        except BrainError as e:
            out(str(e))
        except Exception:
            log.exception("Answering in the chat failed")
            out("Something went wrong there. Try that again.")
        finally:
            waiting.cancel()
            if turn.aloud and (rest := lines.rest()):
                self._line(turn, rest)
            said, cut_off = without_cards("".join(whole)), turn.cancel.is_set()
            shown, self.saying = self.saying.strip(), ""
            if turn.where == "messages":
                self.flush()
            if not cut_off:
                self._unanswered = ""
            with self._lock:
                if shown:
                    self.recent.append(["vector", shown, time.time()])
                self.send("done")
                self.send("state", "listening" if self.call else "idle")
            if turn.where == "phone" and shown and not turn.aloud and not cut_off:
                self.nudge("Your answer is ready." if private else speakable(shown))
            if said and not (cut_off and turn.aloud and not shown):
                session._remember(asked, shown if cut_off else said, cut_off, private, personal or session._looked)
                if session.learned_from and not private and not at_once:
                    session.learned_from(text, strip_working(said))
                if cloud:
                    session.reread()

    def _read_out(self, turn: Turn, text: str, asked: str, pick, whole: list[str], out) -> bool:
        """True if it was told anything about you."""
        session = self.app.session
        if pick.notice:
            out(pick.notice + " ")
        notes = session.facts(text, pick.brain.cloud) if session.facts and pick.brain.trusted else ""

        def got(card: str) -> None:
            if made := cards.clean(card):
                self._card(turn, {**made, "id": f"claude:{time.time():.0f}"})
        for piece in without(without_working(pick.brain.reply(session._messages(asked + notes, pick.brain), turn.cancel, pick.effort)), "card", got=got):
            if turn.cancel.is_set():
                break
            whole.append(piece)
            out(piece)
        return bool(notes)

    def _card(self, turn: Turn, card: dict) -> None:
        if turn.where in ("phone", "messages"):
            self.show(card)
        else:
            self.app.popSoon(card)

    def _piece(self, piece: str) -> None:
        self.saying += piece
        if self.by_message:
            self._unsent += piece
        self.send("piece", piece)

    def _line(self, turn: Turn, line: str) -> None:
        words = speakable(line)
        if words and not turn.cancel.is_set():
            sound = packed(self.app.session.voice.speak(words))
            if not turn.cancel.is_set():
                self._unanswered = ""
                self._piece(line.strip() + " ")
                self.send("audio", sound)

    def _fill(self, turn: Turn) -> None:
        """A few words while it thinks, so the line never sounds dead."""
        fillers = list(self.app.session._fillers.values())
        if fillers and self._unanswered and self.call and not turn.cancel.is_set() and not self.asking:
            self.send("audio", packed(fillers[len(self.recent) % len(fillers)]))

    def _aloud(self, words: str) -> None:
        self.send("audio", packed(self.app.session.voice.speak(speakable(words))))

    # Calls
    def start_call(self) -> None:
        if not self.app.session._ready:
            self.send("vector", "I'm still waking up. Try again in a moment.")
            self.send("ended")
            return
        self.spoke("phone")
        self.call = Call(self)
        self.send("state", "listening")
        self.app.phoneChanged()
        self._aloud(f"Hello{f', {self.app.session.call_you}' if self.app.session.call_you else ''}.")

    def end_call(self, goodbye: str = "") -> None:
        if not self.call:
            return
        self.stop()
        if goodbye:
            self.send("vector", goodbye)
            self._aloud(goodbye)
        self.call, self._unanswered = None, ""
        self.send("ended")
        self.send("state", "idle")
        self.app.phoneChanged()


class Call:
    """Hears you through your phone, which has already taken Vector's own voice out. Everything you say is for Vector, so it doesn't need its name.

    While Vector is talking, only "stop" and its name cut in, the same as on the Mac.
    """
    ALONE = 120  # seconds of nothing at all before it hangs up, so a call you forgot doesn't keep listening

    def __init__(self, chat: Chat, talking=None) -> None:
        self._chat, self._hears = chat, talking or Talking()
        self._rest = np.zeros(0, dtype=np.float32)
        self._before: deque = deque(maxlen=12)
        self._alone = self._loud = self._hushed = 0
        self.fed = time.monotonic()
        self._done()

    def _done(self) -> None:
        self._kept: list[np.ndarray] | None = None
        self._over = self._checked = False
        self._loud = 0

    def feed(self, sound: bytes, over: bool) -> None:
        """A piece of 16 kHz sound from the phone. `over` means Vector was talking just then."""
        self.fed = time.monotonic()
        heard = np.concatenate((self._rest, np.frombuffer(sound[:len(sound) // 2 * 2], dtype="<i2").astype(np.float32) / 32768))
        whole = len(heard) // FRAME * FRAME
        for i in range(0, whole, FRAME):
            self._frame(heard[i:i + FRAME], over)
        self._rest = heard[whole:]

    def _frame(self, frame: np.ndarray, over: bool) -> None:
        speech = self._hears(frame) > .55
        self._loud = self._loud + 1 if speech else max(0, self._loud - 1)
        self._hushed = 0 if speech else self._hushed + 1
        if self._kept is None:
            self._alone = 0 if speech or over or self._chat.turn else self._alone + 1
            self._before.append(frame)
            if self._alone > self.ALONE * PER_SECOND:
                self._chat.end_call("I'll let you go. Call me when you need me.")
            elif self._loud >= 6:
                self._kept, self._over = list(self._before), over
                if not over:
                    self._chat.send("state", "listening")
            return
        self._kept.append(frame)
        seconds = len(self._kept) / PER_SECOND
        self._over = self._over and over  # it finished while you were already talking, so this is for Vector after all
        if self._over:
            ended = self._hushed >= .4 * PER_SECOND
            if ended or (seconds > 1.6 and not self._checked):
                self._checked = True
                said = self._words(self._kept)
                if STOP.search(said) or CUT_IN.search(said):
                    self._chat.stop()
                    self._chat.send("hush")
                    self._over = False  # and if it was its name, the rest is your request
                    if STOP.search(said):
                        self._done()
                        self._chat.send("state", "listening")
                elif ended:
                    self._done()
        elif self._hushed >= .75 * PER_SECOND or seconds >= 30:
            kept = self._kept
            self._done()
            self._understand(without_name(self._words(kept)))

    def _words(self, kept: list[np.ndarray]) -> str:
        return self._chat.app.session.ears.transcribe(np.concatenate(kept)).strip()

    def _understand(self, text: str) -> None:
        if NOTHING.match(text):
            self._chat.send("state", "thinking" if self._chat.turn else "listening")
        elif BYE.match(text):
            self._chat.send("you", text)
            self._chat.end_call("Goodbye.")
        else:
            self._chat.say(text, aloud=True)


def event(what: str, value) -> bytes:
    return f"data: {json.dumps([what, value], default=str)}\n\n".encode()
