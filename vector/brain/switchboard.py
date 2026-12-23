"""Holds every brain in settings.toml, keeps one local model loaded, swaps them safely, and picks one for each question."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from threading import Event, RLock, Thread

from ..core.memory import free_memory_gb
from ..core.registry import build
from . import picker
from .base import Brain, BrainError

log = logging.getLogger("vector.brain")
AUTO = "auto"


@dataclass(frozen=True)
class Pick:
    brain: Brain
    label: str
    effort: str | None = None
    why: str = ""
    notice: str = ""  # something you should hear about, such as Claude running low


class Switchboard:
    def __init__(self, settings: dict, free_gb=free_memory_gb) -> None:
        self.brains: dict[str, Brain] = {name: build("brain", s) for name, s in settings["brains"].items()}
        wanted = settings["brain"]["active"]
        self.auto = wanted == AUTO
        self.active = next(n for n, b in self.brains.items() if not b.cloud) if self.auto else wanted
        self.cloud: Brain | None = next((b for b in self.brains.values() if b.cloud and b.trusted), None)
        self.free: Brain | None = next((b for b in self.brains.values() if b.cloud and not b.trusted), None)  # for easy things, and when Claude runs out
        self._free_gb = free_gb
        self._lock = RLock()
        self._using_gb = 0.0  # what the loaded brain really took, measured
        self._told: str | None = None
        self._greeted = Event()
        self.nap = False  # True lets the local brain sleep, and free its memory, until it's needed

    @property
    def brain(self) -> Brain:
        return self.brains[self.active]

    @property
    def mode(self) -> str:
        return AUTO if self.auto else self.active

    def start(self) -> None:
        with self._lock:
            self._load(self.brain)

    def greet_cloud(self, messages: list[dict]) -> None:
        """Opens a conversation with Claude ahead of time, without holding anything up."""
        def go() -> None:
            try:
                self.cloud.prepare(messages)
                self.cloud.on_limits(self.cloud.tightest())
            except Exception:
                log.exception("Claude isn't ready")
            finally:
                self._greeted.set()
        if self.cloud and self.auto:
            Thread(target=go, name="greet", daemon=True).start()
        else:
            self._greeted.set()

    def cloud_can_cover(self, wait: float = 0) -> bool:
        """Whether someone else can answer while the local brain is asleep or waking up."""
        self._greeted.wait(wait)
        return bool(self.auto and (self.cloud and self.cloud.signed_in and not self.cloud.unavailable_reason() or self.free and not self.free.unavailable_reason()))

    def _load(self, brain: Brain) -> None:
        before = self._free_gb()
        brain.start()
        self._using_gb = max(0.0, before - self._free_gb())

    # Which brain answers this one?
    def pick(self, text: str) -> Pick:
        if not self.auto or self.cloud is None:
            return Pick(self.brain, self.brain.label)
        if picker.stays(text):
            return Pick(self.brain, self.brain.label, why="You asked for it to stay on this Mac.")
        need = picker.need(text)
        easy = need == picker.EASY
        if easy and self.free and self.free.spare():
            return Pick(self.free, self.free.named("easy"), "easy", why="Really easy, so a free model can do it.")
        if easy and self.brain.ready and not self.brain.slow:
            return Pick(self.brain, self.brain.label, why="Really easy, so it stays on this Mac.")
        if reason := self.cloud.unavailable_reason():
            return self.instead(reason)
        self._told = None
        effort = picker.EFFORT.get(need, "medium")
        local = self.brain.label.split()[0]
        return Pick(self.cloud, f"{self.cloud.label}, {effort}", effort, {
            picker.EASY: f"Really easy, but {local} is {'short on memory' if self.brain.ready else 'asleep' if self.nap else 'still waking up'}, so Claude is quicker.",
            picker.SOME: "A simple question, so medium is plenty.", picker.MORE: "Medium would do, so it gets high.",
            picker.MOST: "A big one, so it gets everything."}[need])

    def instead(self, reason: str, but: Brain | None = None) -> Pick:
        """The best free model stands in for Claude, or else the brain on this Mac. It says why the first time."""
        free = self.free if self.free and self.free is not but and not self.free.unavailable_reason() else None
        label = free.named("strong") if free else self.brain.label
        notice = "" if reason == self._told else f"{reason} I'll use {label.split()[0]} for now."
        self._told = reason
        return Pick(free or self.brain, label, "strong" if free else None, why=reason, notice=notice)

    def after(self, pick: Pick, reason: str) -> Pick | None:
        """Who tries next when that one couldn't answer. None if nobody's left."""
        if not self.auto or not pick.brain.cloud:
            return None
        if pick.brain is self.cloud:
            return self.instead(reason)
        if pick.effort == "easy" and self.cloud and not self.cloud.unavailable_reason():
            return Pick(self.cloud, f"{self.cloud.label}, medium", "medium", why="The free model didn't answer.")
        return self.instead(reason, but=self.free)

    def switch(self, name: str) -> Brain:
        """Swap brains. If the new one can't run, the old one stays or comes back."""
        with self._lock:
            if name == AUTO:
                if self.brain.cloud:
                    self.switch(next(n for n, b in self.brains.items() if not b.cloud))
                self.auto = True
                return self.brain
            new, old, old_name = self.brains[name], self.brain, self.active
            if name == old_name:
                new.start()
                self.auto = False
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
            self.active, self.auto = name, False
            log.info("Switched from %s to %s", old.label, new.label)
            return new

    def retune(self, messages: list[dict]) -> str | None:
        """Lets the brain fit itself to the memory that's free now. Doesn't hold anything up."""
        return self.brain.retune(messages)

    def quit(self) -> None:
        """Vector is closing, so don't wait for a brain that's still waking up."""
        for brain in self.brains.values():
            try:
                brain.abandon()
            except Exception:
                log.exception("%s didn't close cleanly", brain.label)

    def stop(self) -> None:
        with self._lock:
            for brain in self.brains.values():
                brain.stop()
