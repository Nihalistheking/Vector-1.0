"""Timers. They live only while Vector is open."""
from __future__ import annotations

import time
from collections.abc import Callable
from datetime import datetime, timedelta
from threading import Lock, Timer


class Timers:
    def __init__(self, rang: Callable[[str], None], changed: Callable[[], None] = lambda: None) -> None:
        self._rang, self._changed = rang, changed
        self._lock = Lock()
        self._going: dict[int, tuple[str, float, Timer]] = {}
        self._next = 1
        self._lengths: dict[str, float] = {}  # how long each one was to begin with

    def start(self, seconds: float, name: str = "") -> str:
        label = name or f"{spoken(seconds)} timer"
        with self._lock:
            n, self._next = self._next, self._next + 1
            alarm = Timer(seconds, self._ring, (n,))
            alarm.daemon = True
            self._going[n] = (label, time.time() + seconds, alarm)
            self._lengths[label] = seconds
            alarm.start()
        self._changed()
        return label

    def _ring(self, n: int) -> None:
        with self._lock:
            going = self._going.pop(n, None)
        if going:
            self._changed()
            self._rang(going[0])

    def cancel(self, name: str = "") -> int:
        """Stops every timer, or just the one with that name."""
        with self._lock:
            chosen = [n for n, going in self._going.items() if not name or going[0].lower() == name.lower()]
            stopped = [self._going.pop(n) for n in chosen]
        for _, _, alarm in stopped:
            alarm.cancel()
        self._changed()
        return len(stopped)

    def going(self) -> list[tuple[str, float, float]]:
        """(name, how long it was, when it ends) for each."""
        with self._lock:
            return [(label, self._lengths.get(label, 60), end) for label, end, _ in self._going.values()]

    def left(self) -> list[tuple[str, float]]:
        with self._lock:
            return sorted(((label, max(0.0, end - time.time())) for label, end, _ in self._going.values()), key=lambda t: t[1])

    def for_day(self) -> list[dict]:
        now = datetime.now()
        return [{"what": label[:1].upper() + label[1:], "start": now + timedelta(seconds=left), "end": now + timedelta(seconds=left), "all_day": False, "kind": "timer", "where": ""}
                for label, left in self.left()]


def spoken(seconds: float) -> str:
    """"ten minute", for "your ten minute timer"."""
    s = round(seconds)
    for size, name in ((3600, "hour"), (60, "minute")):
        if s >= size and s % size == 0:
            return f"{s // size} {name}"
    return f"{s // 60} minute {s % 60} second" if s > 60 else f"{s} second"


def remaining(seconds: float) -> str:
    s = round(seconds)
    if s < 60:
        return f"{s} seconds"
    hours, minutes = divmod(round(s / 60), 60)
    parts = [f"{hours} hour{'s' * (hours != 1)}"] * bool(hours) + [f"{minutes} minute{'s' * (minutes != 1)}"] * bool(minutes)
    return " and ".join(parts)
