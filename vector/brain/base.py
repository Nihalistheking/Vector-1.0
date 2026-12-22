"""What every brain must be able to do."""
from __future__ import annotations

from abc import ABC, abstractmethod
from threading import Event
from typing import Iterator


class BrainError(Exception):
    """The message is written for the user and may be spoken aloud."""


class Brain(ABC):
    def __init__(self, settings: dict) -> None:
        self.settings = settings
        self.label: str = settings.get("label", "Brain")
        self.needs_gb: float = float(settings.get("needs_gb", 0))

    def unavailable_reason(self) -> str | None:
        """Why this brain can't be used right now, or None if it can."""
        return None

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

    @abstractmethod
    def reply(self, messages: list[dict], cancel: Event) -> Iterator[str]:
        """Yield the answer in pieces, and end quickly once cancel is set."""
