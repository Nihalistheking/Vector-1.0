"""Asks you before anything risky, and waits for a yes. Silence means no."""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from threading import Event, Lock

_YES = re.compile(r"(?:yes|yeah|yep|yup|sure|ok|okay|go ahead|do it|go for it|please do|send it|yes please|confirm|approved?|that s fine|sounds good|correct|absolutely|of course)(?: (?:please|vector|do it|go ahead|send it|thanks|that s fine))*")
_NO = re.compile(r"(?:no|nope|nah|don t|do not|stop|cancel|never ?mind|wait|not yet|hold on|leave it)(?: .{0,40})?")


@dataclass
class Question:
    text: str
    detail: str = ""
    answered: Event = field(default_factory=Event)
    yes: bool = False


class Approvals:
    def __init__(self, show: Callable[[dict | None], None] = lambda q: None, say: Callable[[str], None] = lambda line: None, patience: float = 90, away: float = 300) -> None:
        self._show, self._say, self._patience, self._away = show, say, patience, away  # you get longer when it has to reach you somewhere else
        self._lock = Lock()
        self.waiting: Question | None = None
        self.elsewhere: Callable[[], Callable[[dict | None], None] | None] = lambda: None  # where else to ask, such as your phone, if that's where you are

    def ask(self, text: str, detail: str = "") -> bool:
        """Blocks until you answer. Anything but a clear yes is a no."""
        with self._lock:  # one question at a time
            q = self.waiting = Question(text, detail)
            question, elsewhere = {"text": text, "detail": detail[:600]}, self.elsewhere()
            self._show(question)
            elsewhere(question) if elsewhere else self._say(text)  # asked in writing, so the Mac stays quiet
            q.answered.wait(self._away if elsewhere else self._patience)
            self.waiting = None
            self._show(None)
            if elsewhere:
                elsewhere(None)
            return q.yes

    def answer(self, yes: bool) -> None:
        if q := self.waiting:
            q.yes = bool(yes)
            q.answered.set()

    def hear(self, text: str) -> bool | None:
        """True or False if you answered the question, or None if you said something else."""
        said = " ".join(re.sub(r"[^a-z ]", " ", text.lower()).split())
        verdict = True if _YES.fullmatch(said) else False if _NO.fullmatch(said) else None
        if self.waiting and verdict is not None:
            self.answer(verdict)
        return verdict
