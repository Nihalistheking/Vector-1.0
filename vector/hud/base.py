"""What anything that shows Vector on screen must be able to do. Always called on the main thread."""
from __future__ import annotations

from collections.abc import Callable


class Hud:
    """`hear` gets everything that happens: state, caption, heard, said, level, brain,
    mac, keys, choices, alerts and alert.

    `tell` is what it calls when you press or type something: talk, ask, stop, choice, alerts, try and open_keys.
    """
    showing = False  # True while someone can see live numbers

    def __init__(self, settings: dict) -> None:
        self.settings = settings
        self.tell: Callable[[str, object], None] = lambda what, value: None

    def start(self) -> None: ...
    def hear(self, topic: str, value=None) -> None: ...
    def open(self, screen: str | None = None) -> None: ...


class NoHud(Hud):
    """Runs Vector with nothing on screen."""
