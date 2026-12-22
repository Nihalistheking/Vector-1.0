"""One conversation with your phone: texts, and calls where you talk back and forth. It shares Vector's memory of what was said, but nothing is said out loud on the Mac."""
from __future__ import annotations

import base64
import json
import logging
import re
from collections import deque
from datetime import datetime
from queue import Queue
from threading import Event, Lock, Thread

import numpy as np

from ..brain.base import BrainError
from ..core.text import Sentences, speakable, strip_working, without, without_cards, without_working
from ..ears.wake import FRAME, PER_SECOND, Talking
from ..hands import texting
from ..hud import cards

log = logging.getLogger("vector.phone")
BYE = re.compile(r"^\W*(?:ok(?:ay)?\W+)?(?:good ?bye|bye(?: bye)?|hang up|end (?:the )?call|talk (?:to you )?later|that's all(?: for now)?)\b[\w\s,.!']{0,24}$", re.I)
ANSWER_RATE = 16_000


class PhoneTalk:
    def __init__(self, app) -> None:
        self.app = app
        self.line: Queue | None = None      # what's on its way to the phone, while its page is open
        self.recent: deque = deque(maxlen=60)  # the chat so far, for when the page is opened again
        self._one, self._cancel = Lock(), Event()
        self.call: Call | None = None

    # To the phone
    def send(self, what: str, value=None) -> None:
        if what in ("you", "vector", "card"):
            self.recent.append((what, value))
        if self.line:
            self.line.put((what, value))

    def connect(self) -> Queue:
        """The page just opened. An older one, if there was one, is let go."""
        if self.line:
            self.line.put(None)
        self.line = line = Queue()
        line.put(("before", list(self.recent)))
        return line

    # From the phone
    def say(self, text: str, aloud: bool = False) -> None:
        if text := text.strip()[:4000]:
            self.stop()
            Thread(target=self._turn, args=(text, aloud), name="phone", daemon=True).start()

    def stop(self) -> None:
        self._cancel.set()

    def answer(self, yes: bool) -> None:
        self.app.approvals.answer(yes)

    def _turn(self, text: str, aloud: bool) -> None:
        with self._one:  # the one before has been told to stop, so this is only a moment
            cancel = self._cancel = Event()
            session, approvals = self.app.session, self.app.approvals
            private = texting.wants_reading(text) is not None or texting.wants_sending(text) is not None
            asked, whole = f"[{datetime.now():%-I:%M %p}] {text}", []
            self.send("you", text)
            self.send("state", "thinking")
            approvals.elsewhere = lambda q: self.send("ask", q)
            try:
                for card in self.app.cardsFor(text):
                    self.send("card", card)
                if at_once := session.before(text):
                    whole.append(at_once)
                    self._out(at_once, aloud, cancel)
                    return
                lines, pick = Sentences(quick_start=aloud), self.app.brains.pick(text)
                try:
                    pieces = self._pieces(text, asked, pick, cancel, whole)
                    for piece in pieces:
                        for line in lines.feed(piece):
                            self._out(line, aloud, cancel)
                except BrainError as e:
                    if whole or cancel.is_set() or not pick.brain.cloud or not self.app.brains.auto:
                        raise
                    for piece in self._pieces(text, asked, self.app.brains.instead(str(e)), cancel, whole):
                        for line in lines.feed(piece):
                            self._out(line, aloud, cancel)
                if rest := lines.rest():
                    self._out(rest, aloud, cancel)
            except BrainError as e:
                self._out(str(e), aloud, cancel)
            except Exception:
                log.exception("The phone's turn failed")
                self._out("Something went wrong there. Try that again.", aloud, cancel)
            finally:
                approvals.elsewhere = None
                said = without_cards("".join(whole))
                if said:
                    session._remember(asked, said, cancel.is_set(), private)
                    if session.learned_from and not private:
                        session.learned_from(text, strip_working(said))
                self.send("done", None)

    def _pieces(self, text, asked, pick, cancel, whole):
        session = self.app.session
        notes = session.facts(text, pick.brain.cloud) if session.facts else ""
        def got(card: str) -> None:
            if made := cards.clean(card):
                self.send("card", made)
        for piece in without(without_working(pick.brain.reply(session._messages(asked + notes, pick.brain), cancel, pick.effort)), "card", got=got):
            if cancel.is_set():
                return
            whole.append(piece)
            yield piece

    def _out(self, line: str, aloud: bool, cancel: Event) -> None:
        words = speakable(line)
        if not words or cancel.is_set():
            return
        self.send("vector", line.strip())
        if aloud:
            sound = self.app.session.voice.speak(words)
            if not cancel.is_set():
                low = np.interp(np.arange(0, len(sound), 1.5), np.arange(len(sound)), sound)
                if self.call:
                    self.call.talking(len(low) / ANSWER_RATE)
                self.send("audio", base64.b64encode((np.clip(low, -1, 1) * 32_000).astype("<i2").tobytes()).decode())

    # Calls
    def start_call(self) -> None:
        self.call = Call(self)
        self.send("state", "listening")

    def end_call(self) -> None:
        self.call = None
        self.stop()
        self.send("ended", None)


class Call:
    """Hears you through the phone. Everything you say is for Vector, and talking over it makes it stop and listen."""
    def __init__(self, talk: PhoneTalk, talking: Talking | None = None) -> None:
        import time
        self._talk, self._hears, self._clock = talk, talking or Talking(), time.monotonic
        self._rest = np.zeros(0, dtype=np.float32)
        self._before: deque = deque(maxlen=10)
        self._kept: list[np.ndarray] | None = None
        self._loud = self._hushed = 0
        self._until = 0.0  # when what it's saying will be over

    def talking(self, seconds: float) -> None:
        self._until = max(self._until, self._clock()) + seconds

    def feed(self, sound: bytes) -> None:
        """A piece of 16 kHz sound from the phone, which has already taken Vector's own voice out of it."""
        heard = np.concatenate((self._rest, np.frombuffer(sound[:len(sound) // 2 * 2], dtype="<i2").astype(np.float32) / 32768))
        for i in range(0, len(heard) - FRAME + 1, FRAME):
            self._frame(heard[i:i + FRAME])
        self._rest = heard[len(heard) // FRAME * FRAME:]

    def _frame(self, frame: np.ndarray) -> None:
        speech = self._hears(frame) > .55
        self._loud = self._loud + 1 if speech else max(0, self._loud - 1)
        self._hushed = 0 if speech else self._hushed + 1
        if self._kept is None:
            self._before.append(frame)
            over_it = self._clock() < self._until
            if self._loud >= (9 if over_it else 4):  # a bit more sure when it's talking, so a cough doesn't stop it
                if over_it:
                    self._talk.stop()
                    self._until = 0.0
                    self._talk.send("hush", None)
                self._kept = list(self._before)
                self._talk.send("state", "listening")
            return
        self._kept.append(frame)
        if self._hushed >= .7 * PER_SECOND or len(self._kept) >= 30 * PER_SECOND:
            sound, self._kept, self._loud = np.concatenate(self._kept), None, 0
            Thread(target=self._understand, args=(sound,), name="phone ears", daemon=True).start()

    def _understand(self, sound: np.ndarray) -> None:
        text = self._talk.app.session.ears.transcribe(sound).strip()
        if len(re.sub(r"\W", "", text)) < 2:
            return
        approvals = self._talk.app.approvals
        if approvals.waiting and approvals.hear(text) is not None:
            return
        if BYE.match(text):
            self._talk.send("you", text)
            self._talk.send("vector", "Goodbye.")
            self._talk.end_call()
        else:
            self._talk.say(text, aloud=True)


def event(what: str, value) -> bytes:
    return f"data: {json.dumps([what, value], default=str)}\n\n".encode()
