"""The slot for Claude. It gets connected when Vector can do multi-step tasks."""
from __future__ import annotations

from .base import Brain, BrainError


class ClaudeBrain(Brain):
    def unavailable_reason(self) -> str | None:
        return "Claude isn't connected yet. That comes in a later phase."

    def reply(self, messages, cancel):
        raise BrainError(self.unavailable_reason())
        yield
