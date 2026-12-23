"""Qwen4's working hours. It takes a lot of memory, so it sleeps while you use your Mac, and works in the empty space: when you're away, the Mac is
plugged in, and there's memory to spare. It reads what's new, marks how Vector did, looks for ways to do better, then goes back to sleep.

Everything it works on stays on this Mac.
"""
from __future__ import annotations

import logging
import time
from collections.abc import Callable
from threading import Event, Thread

from .memory import free_memory_gb

log = logging.getLogger("vector.shift")
Ask = Callable[[list[dict], dict], "dict | None"]


class Shift:
    ROOM = 3.0          # gigabytes that have to be free before it wakes up. With under 8.5 it works in its slow, light mode, which is fine while you sleep
    TIGHT = 1.2         # with less than this left, it stops and gives its memory back
    LOOK_AGAIN = 900    # seconds until it looks for more once it's all caught up

    def __init__(self, brain, away: Callable[[], bool], ask: Callable[[list[dict], dict, Event], "dict | None"], on: Callable[[], bool] = lambda: True, stays: Callable[[], bool] = lambda: False,
                 wake: Callable[[], None] | None = None, told: Callable[[dict], None] = lambda state: None, room: Callable[[], float] = free_memory_gb) -> None:
        self.brain, self._away, self._ask, self._on, self._stays, self._told, self._room = brain, away, ask, on, stays, told, room
        self._wake = wake or brain.start
        self.jobs: list[tuple[str, Callable[[], bool], Callable[[Ask, Callable[[], bool]], int]]] = []  # (what it's called, whether there's any, doing it)
        self.now = ""
        self._memory = (-1e9, 0.0)

    def add(self, name: str, waiting: Callable[[], bool], do: Callable[[Ask, Callable[[], bool]], int]) -> None:
        self.jobs.append((name, waiting, do))

    def _free(self) -> float:
        if time.monotonic() - self._memory[0] > 5:
            self._memory = (time.monotonic(), self._room())
        return self._memory[1]

    def may(self) -> bool:
        """Whether it can carry on. False the moment you're back, or your apps need the memory."""
        return bool(self.now) and self._on() and self._away() and self._free() > self.TIGHT

    def ask(self, messages: list[dict], shape: dict) -> dict | None:
        """One question for Qwen4, dropped in the middle if you come back."""
        stop, over = Event(), Event()

        def watch() -> None:
            while not over.wait(.4):
                if not self.may():
                    stop.set()
                    return
        Thread(target=watch, name="shift watch", daemon=True).start()
        try:
            return self._ask(messages, shape, stop)
        finally:
            over.set()

    def once(self) -> int | None:
        """One shift. How many things it finished, or None if it didn't start."""
        if not (self._on() and self._away()):
            return None
        todo = [(name, do) for name, waiting, do in self.jobs if waiting()]
        if not todo:
            return 0
        if not self.brain.ready:
            self._memory = (-1e9, 0.0)
            if self._free() < self.ROOM:
                return None
        done = 0
        self.now = "Waking up"
        self._told(self.state())
        try:
            if not self.brain.ready:
                self._wake()
            for name, do in todo:
                if not self.may():
                    break
                self.now = name
                self._told(self.state())
                try:
                    done += do(self.ask, self.may)
                except Exception:
                    log.exception("%s went wrong", name)
        finally:
            self.now = ""
            if not self._stays():
                self.brain.stop()
            self._told(self.state())
        log.info("Qwen4 finished %d things while you were away", done)
        return done

    def state(self) -> dict:
        return {"now": self.now, "awake": bool(self.brain.ready)}

    def run(self) -> None:
        """Runs for as long as Vector does. Call it on its own thread."""
        while True:
            time.sleep(20)
            try:
                if self.once() == 0:
                    time.sleep(self.LOOK_AGAIN)
            except Exception:
                log.exception("Qwen4's shift hit a problem")
                time.sleep(300)
