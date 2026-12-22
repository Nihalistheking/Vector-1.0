"""Plays speech, and can go silent instantly.

Each sentence goes to macOS whole (see speaker_queue.py), and plays by itself from there. This keeps track of what's being heard when, for the
words on screen, the orb, and telling Vector's own voice apart from yours.
"""
from __future__ import annotations

import logging
import time
from collections import deque
from threading import Condition, Thread
from typing import Callable

import numpy as np

from .base import SAMPLE_RATE
from .played import Played
from .speaker_queue import NoSpeakers, SpeakerQueue
from .speakers import uid

log = logging.getLogger("vector.player")
CHUNK = SAMPLE_RATE // 25  # 40 thousandths of a second at a time


class Player:
    def __init__(self) -> None:
        self._change = Condition()
        self._speakers: SpeakerQueue | None = None
        self._until = 0.0            # when the last of it will have been heard
        self._round = 0              # goes up each time it's silenced, so what was still to come is forgotten
        self._levels: deque[tuple[float, float]] = deque()  # (when it's heard, how loud)
        self._level = 0.0
        self.played = Played()       # so its own voice can be taken out of what the microphone hears

    @property
    def level(self) -> float:
        """How loud it is right now, for the orb."""
        now = time.monotonic()
        while self._levels and self._levels[0][0] <= now:
            self._level = self._levels.popleft()[1]
        return self._level if now < self._until else 0.0

    def play(self, audio: np.ndarray, on_start: Callable | None = None, wanted: Callable[[], bool] = lambda: True) -> None:
        with self._change:
            if not len(audio) or not wanted():
                return
            try:
                self._speakers = self._speakers or SpeakerQueue(uid())
                starts = self._speakers.say(audio)
            except NoSpeakers:  # they just went away, so try again with whatever there is now
                self._let_go()
                try:
                    self._speakers = SpeakerQueue(uid())
                    starts = self._speakers.say(audio)
                except NoSpeakers:
                    log.warning("There are no speakers to talk through")
                    return
            starts = max(starts, self._until if self._until > time.monotonic() else starts)
            self._until = starts + len(audio) / SAMPLE_RATE
            Thread(target=self._follow, args=(audio, starts, on_start, self._round), name="player", daemon=True).start()

    def _follow(self, audio: np.ndarray, starts: float, on_start: Callable | None, turn: int) -> None:
        """Goes along with a sentence as it's heard. Being a little late here is harmless, because the sound doesn't wait for it."""
        for i in range(0, len(audio), CHUNK):
            when = starts + i / SAMPLE_RATE
            if (early := when - time.monotonic() - .12) > 0:
                time.sleep(early)
            if turn != self._round:
                return
            piece = audio[i:i + CHUNK]
            self._levels.append((when, float(np.sqrt(np.mean(piece ** 2)))))
            self.played.add(piece, when)
            if i == 0 and on_start:
                time.sleep(max(0.0, when - time.monotonic()))
                if turn == self._round:
                    on_start()

    def wait(self) -> None:
        """Returns when everything has been heard, or was silenced."""
        with self._change:
            while (left := self._until - time.monotonic()) > 0:
                self._change.wait(left + .01)

    def _let_go(self) -> None:
        speakers, self._speakers = self._speakers, None
        self._round += 1
        self._until = 0.0
        self._levels.clear()
        if speakers:
            speakers.close()
        self._change.notify_all()

    def silence(self) -> None:
        """Stops at once, in the middle of a word if need be."""
        with self._change:
            self._let_go()

    close = silence
