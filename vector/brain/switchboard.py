"""Holds every brain in settings.toml, keeps one local model loaded, and swaps them safely."""
from __future__ import annotations

import logging
from threading import RLock

from ..core.memory import free_memory_gb
from ..core.registry import build
from .base import Brain, BrainError

log = logging.getLogger("vector.brain")


class Switchboard:
    def __init__(self, settings: dict, free_gb=free_memory_gb) -> None:
        self.brains: dict[str, Brain] = {name: build("brain", s) for name, s in settings["brains"].items()}
        self.active = settings["brain"]["active"]
        self._free_gb = free_gb
        self._lock = RLock()
        self._using_gb = 0.0  # what the loaded brain really took, measured

    @property
    def brain(self) -> Brain:
        return self.brains[self.active]

    def start(self) -> None:
        with self._lock:
            self._load(self.brain)

    def _load(self, brain: Brain) -> None:
        before = self._free_gb()
        brain.start()
        self._using_gb = max(0.0, before - self._free_gb())

    def switch(self, name: str) -> Brain:
        """Swap brains. If the new one can't run, the old one stays or comes back."""
        with self._lock:
            new, old, old_name = self.brains[name], self.brain, self.active
            if name == old_name:
                new.start()
                return new
            if reason := new.unavailable_reason():
                raise BrainError(reason)
            room = self._free_gb() + (self._using_gb if old.using_gb is None else old.using_gb)
            if new.needs_gb > room:
                short = max(1, round(new.needs_gb - room))
                raise BrainError(f"{new.label} needs about {short} more gigabytes of memory. "
                                 "Close some Chrome tabs or apps, then try again.")
            old.stop()
            try:
                self._load(new)
            except BrainError:
                self._load(old)
                raise
            self.active = name
            log.info("Switched from %s to %s", old.label, new.label)
            return new

    def retune(self, messages: list[dict]) -> str | None:
        """Lets the brain fit itself to the memory that's free now. Doesn't hold anything up."""
        return self.brain.retune(messages)

    def stop(self) -> None:
        with self._lock:
            for brain in self.brains.values():
                brain.stop()
