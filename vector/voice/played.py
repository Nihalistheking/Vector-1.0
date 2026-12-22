"""A short record of what just came out of the speakers, and exactly when. It's only ever kept in memory."""
from __future__ import annotations

from threading import Lock

import numpy as np

from .base import SAMPLE_RATE

HEARD_RATE = 16000  # what the ears work in
_STEP = SAMPLE_RATE / HEARD_RATE
_TAPS = np.arange(-15, 17)


class Clock:
    """Sound arrives in pieces, each stamped with a slightly shaky time. This smooths them, and notices real gaps."""
    def __init__(self, rate: int) -> None:
        self._rate, self._next, self._seen = rate, None, 0

    def __call__(self, when: float, count: int) -> float:
        off = 0.0 if self._next is None else when - self._next
        if self._next is None or abs(off) > .03:
            self._seen, at = 1, when
        else:  # an average at first, and then only slow changes, because two clocks drift apart
            self._seen += 1
            at = self._next + max(1 / self._seen, .003) * off
        self._next = at + count / self._rate
        return at


class Played:
    """The last few seconds that came out of the speakers, and when. It's only kept in memory."""
    def __init__(self, seconds: float = 4) -> None:
        self._ring = np.zeros(int(seconds * SAMPLE_RATE), dtype=np.float32)
        self._lock = Lock()
        self._zero = -1e9       # when the very first sample played, by the Mac's clock
        self._seen = 0
        self._end = 0           # how many samples there have been
        self._last_loud = -1e9  # when something other than silence was last played

    def add(self, sound: np.ndarray, when: float) -> None:
        with self._lock:
            n, size = len(sound), len(self._ring)
            off = when - (self._zero + self._end / SAMPLE_RATE)
            if abs(off) < .03:
                self._seen += 1
                self._zero += max(1 / self._seen, .003) * off  # the stamps are a little shaky, and clocks drift apart
            elif 0 < off < 2:  # nothing was playing for a moment
                gap = round(off * SAMPLE_RATE)
                self._ring[np.arange(self._end, self._end + gap) % size] = 0
                self._end += gap
            else:
                self._ring[:] = 0
                self._zero, self._seen = when - self._end / SAMPLE_RATE, 1
            self._ring[np.arange(self._end, self._end + n) % size] = sound
            self._end += n
            if sound.any():
                self._last_loud = when + n / SAMPLE_RATE

    def within(self, when: float, seconds: float) -> bool:
        """Whether anything was played in the `seconds` before `when`, or is about to be."""
        return when - self._last_loud < seconds

    def at(self, when: float, count: int) -> np.ndarray:
        """`count` samples at 16 kHz of what was playing from `when` on. Anything it doesn't have is silence."""
        first = (when - self._zero) * SAMPLE_RATE
        whole = int(np.floor(first))
        where = first - whole + np.arange(count) * _STEP
        base = np.floor(where).astype(int)
        with self._lock:
            size = len(self._ring)
            spots = np.arange(whole + _TAPS[0], whole + base[-1] + _TAPS[-1] + 1)
            raw = np.where((spots < self._end) & (spots >= self._end - size), self._ring[spots % size], 0)
        out = np.empty(count, dtype=np.float32)
        for odd in (0, 1):  # every second sample falls at the same place between two others
            t = where[odd] - base[odd] - _TAPS
            shape = np.sinc(t * .64) * .64 * np.cos(np.pi * t / 34) ** 2
            out[odd::2] = np.lib.stride_tricks.sliding_window_view(raw, len(_TAPS))[base[odd::2]] @ shape
        return out
