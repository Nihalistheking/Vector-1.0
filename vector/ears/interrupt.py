"""Lets you cut in while Vector is talking, by saying "stop" or its name. Anything else is ignored.

It listens to what's left once Vector's own voice is taken out (see echo.py). When something in there sounds like "stop" or
"Vector", it checks what Vector itself was saying just then. If that sounded anything like it, it doesn't count.
"""
from __future__ import annotations

import re
from collections import deque

import numpy as np

from ..voice.played import Played
from .base import SAMPLE_RATE
from .echo import EARLY, FRAME, Echo, offset

PER_SECOND = SAMPLE_RATE / FRAME
SETTLE = .4         # seconds of its own voice before it trusts what's left
_NAME = r"(?:vector|victor|vectors|vecter|vektor|vector's)"
_HELLO = r"(?:hey|hi|hello|yo|ok|okay|hay|oh|no|um|uh|please|just)"
CUT_IN = re.compile(rf"(?:^|[.!?] )\W*(?:{_HELLO}\W+){{0,2}}{_NAME}\b"
                    rf"|^\W*(?!the|my|this|that|your)\w{{1,4}}\W+{_NAME}\W*$", re.I)  # over other sounds, "hey" can come out as "K" or "say"
STOP = re.compile(rf"(?:^|[.!?] )\W*(?:(?:{_HELLO}|{_NAME})\W+){{0,3}}stop(?:\W+(?:it|that|this|now|please|talking|there|stop|speaking|okay|{_NAME}))*\W*$", re.I)
OWN = re.compile(r"st[aeou]+[pb]|\b(?:top|shop|drop)|[aeio]ck?t[oe]r|vect|vict", re.I)  # anything Vector might say that sounds like either


class Interrupt:
    """Give it every frame while Vector talks. It answers "stop", "name" or None."""
    def __init__(self, ears, played: Played) -> None:
        self._ears, self._played, self._echo = ears, played, Echo()
        self.new_speakers()

    def new_speakers(self) -> None:
        self._echo.reset()
        self._slip = 0.0  # the same, but tiny and different each time Vector starts talking
        self._late, self._guess = 0.0, None  # how much later the sound arrives than the Mac says it does
        self._heard: deque = deque(maxlen=int(2 * PER_SECOND))
        self._since_look = 0
        self._waiting = None
        self.start_over()

    def start_over(self) -> None:
        self._recent: deque = deque(maxlen=8)
        self.kept: list[np.ndarray] = []
        self._from = 0.0
        self._loud = self._silent = self._stops = 0
        self._next_check = 0.0
        self._ignoring = False

    # Taking Vector out
    def clean(self, frame: np.ndarray, when: float) -> np.ndarray:
        """The frame without Vector in it. Costs nothing once Vector has been quiet for a moment."""
        if not self._played.within(when, .7 + self._late):
            if not self._echo.rested:
                self._echo.rest()
                self._slip = 0.0
                self._heard.clear()
                self._waiting = None
            return frame
        waiting, self._waiting = self._waiting, (frame, when)
        if not waiting:
            return np.zeros_like(frame)
        frame, when = waiting  # one frame behind, so what was playing just then has been written down
        self._line_up(frame, when)
        if self._echo.frames >= 5:
            self._slip += .8 * self._echo.slip() / SAMPLE_RATE
        return self._echo(frame, self._played.at(when - self._late - self._slip + EARLY, FRAME))

    def _line_up(self, frame: np.ndarray, when: float) -> None:
        """Every second or so, checks how late the echo is. Wireless speakers can be a long way behind."""
        self._heard.append(frame)
        self._since_look += 1
        if len(self._heard) < self._heard.maxlen or self._since_look < PER_SECOND:
            return
        self._since_look = 0
        heard = np.concatenate(self._heard)
        start = when + FRAME / SAMPLE_RATE - len(heard) / SAMPLE_RATE
        behind, sure = offset(heard, self._played.at(start - .6, len(heard) + int(.7 * SAMPLE_RATE)))
        late = .6 - behind / SAMPLE_RATE
        if sure < 9 or -.012 < late - self._late < .06:  # not clear, or close enough already
            self._guess = None
        elif self._guess is not None and abs(self._guess - late) < .005:
            self._late, self._guess = late, None
            self._echo.reset()
        else:
            self._guess = late

    # Listening for the words
    def hear(self, frame: np.ndarray, when: float, talking) -> str | None:
        speech = talking(frame) > .5 and self._echo.clear and (self._echo.rested or self._echo.settled > SETTLE * PER_SECOND)
        self._silent = 0 if speech else self._silent + 1
        self._loud = self._loud + 1 if speech else max(0, self._loud - 1)
        if self._ignoring:
            if self._silent >= .3 * PER_SECOND:
                self.start_over()
            return None
        if not self.kept:
            self._recent.append(frame)
            if self._loud >= 3:
                self.kept, self._next_check = list(self._recent), .75
                self._from = when - (len(self.kept) + 1) * FRAME / SAMPLE_RATE
            return None
        self.kept.append(frame)
        long, over = len(self.kept) / PER_SECOND, self._silent >= .22 * PER_SECOND
        if not over and long < self._next_check:
            return None
        self._next_check = long + .3
        said = self._ears.transcribe(np.concatenate(self.kept))
        found = None
        if STOP.search(said):
            self._stops += 1
            found = "stop" if over or self._stops > 1 else None  # it could still turn into "stop by the shop"
        else:
            self._stops = 0
            found = "name" if CUT_IN.search(said) else None
        if found and self._own_words(when):
            found, over = None, True
        if not found and (over or long > 2.2):
            self._ignoring = True
        return found

    def _own_words(self, when: float) -> bool:
        """Whether Vector itself was saying something like it."""
        start = self._from - self._late - .35
        own = self._played.at(start, int((when - self._late + .1 - start) * SAMPLE_RATE))
        return bool(own.any() and OWN.search(self._ears.transcribe(own)))
