"""Decides what a key press means. No macOS code here, so it can be tested on its own."""
from __future__ import annotations

from typing import Callable

# key code, and the flag bit that says this exact key (not its left twin) is down
TALK_KEYS = {"right_option": (61, 0x40), "right_command": (54, 0x10), "right_control": (62, 0x2000)}
KEY_CODES = {"escape": 53, "space": 49, "delete": 51, "f5": 96, "f6": 97}
MODIFIERS = {"control": 1 << 18, "option": 1 << 19, "command": 1 << 20, "shift": 1 << 17}


class KeyLogic:
    def __init__(self, talk: str, stop: str, down: Callable, up: Callable, abort: Callable, stop_all: Callable) -> None:
        if talk not in TALK_KEYS:
            raise ValueError(f"talk must be one of: {', '.join(TALK_KEYS)}")
        *mods, key = stop.lower().replace(" ", "").split("+")
        if key not in KEY_CODES or any(m not in MODIFIERS for m in mods):
            raise ValueError(f"I don't understand the stop key {stop!r}. Try control+escape.")
        self._talk, self._bit = TALK_KEYS[talk]
        self._stop, self._mods = KEY_CODES[key], sum(MODIFIERS[m] for m in mods)
        self._down, self._up, self._abort, self._stop_all = down, up, abort, stop_all
        self.held = False

    def modifier(self, code: int, flags: int) -> None:
        if code != self._talk:
            return
        pressed = bool(flags & self._bit)
        if pressed and not self.held:
            self.held = True
            self._down()
        elif not pressed and self.held:
            self.held = False
            self._up()

    def key(self, code: int, flags: int) -> None:
        if code == self._stop and flags & self._mods == self._mods:
            self.held = False
            self._stop_all()
        elif self.held:
            # You're typing a symbol like Option-E, not talking.
            self.held = False
            self._abort()
