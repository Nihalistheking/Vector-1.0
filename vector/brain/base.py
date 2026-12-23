"""What every brain must be able to do."""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from threading import Event
from typing import Iterator


class BrainError(Exception):
    """The message is written for the user and may be spoken aloud."""


class Brain(ABC):
    cloud = False          # True if what you say leaves this Mac
    trusted = True         # False if it must never be told anything about you, only what you ask
    shows_working = True   # True if it needs to write its working out first, which nobody hears

    def __init__(self, settings: dict) -> None:
        self.settings = settings
        self.label: str = settings.get("label", "Brain")
        self.needs_gb: float = float(settings.get("needs_gb", 0))
        self.report: Callable[[str], None] = lambda step: None  # told what it's doing, such as "Searching the web"

    def unavailable_reason(self) -> str | None:
        """Why this brain can't be used right now, or None if it can."""
        return None

    @property
    def ready(self) -> bool:
        """Whether it could start answering right now."""
        return True

    @property
    def slow(self) -> bool:
        """Whether something, such as too little memory, is holding it back."""
        return False

    def look_for_internet(self) -> None:
        """Optional, for brains that need it: called as you start talking."""

    def start(self) -> None:
        """Load the brain. Returns once it can answer."""

    def prepare(self, messages: list[dict]) -> None:
        """Optional: read the opening instructions early, so the first answer is quicker."""

    using_gb: float | None = None  # what it takes up now, if it knows

    def retune(self, messages: list[dict]) -> str | None:
        """Optional: use more or less memory as it comes and goes. Returns the new mode if it changed."""
        return None

    def stop(self) -> None:
        """Free everything it was using."""

    def abandon(self) -> None:
        """Vector is quitting. Like stop, but never waits for anything that's still loading."""
        self.stop()

    @abstractmethod
    def reply(self, messages: list[dict], cancel: Event, effort: str | None = None) -> Iterator[str]:
        """Yield the answer in pieces, and end quickly once cancel is set. `effort` is how hard to think, if it can choose."""
