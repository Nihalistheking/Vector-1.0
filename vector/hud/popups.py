"""Pop-ups that draw themselves over whatever you're doing, out of the orb.

They live in one see-through window as big as your screen. Clicks go straight through it, except where a pop-up is.
"""
from __future__ import annotations

from collections.abc import Callable

import AppKit as A
import Foundation as F

from .page import Page

WORDS = {"state", "heard", "step", "voice", "caption"}  # what's shown beside the orb while you talk


class Popups:
    def __init__(self, window, tell: Callable, quiet: bool) -> None:
        self.window, self._tell, self._quiet = window, tell, quiet
        size = A.NSScreen.screens()[0].frame().size
        self.page = Page("popups.html", {"mode": "popups"}, (size.width, size.height), self._told, dict)
        window.setContentView_(self.page.view)
        self.up: set[str] = set()
        self._places: list[list[float]] = []
        self._mouse = None

    def _told(self, what: str, value) -> None:
        if what == "pop_rects":
            self._places = value
        elif what == "pop_up":
            self.up.add(value)
            self._tell(what, value)
        elif what == "pop_gone":
            self.up.discard(value)
        elif what == "pop_none":
            self._places = []
            self._leave()
        else:
            self._tell(what, value)

    def show(self, screen, orb: dict) -> None:
        """Brings the window up, empty, on the screen the orb is on."""
        if self.window.isVisible() and self.up:
            return
        self.window.setFrame_display_(screen.frame(), False)
        self.page.hear("orb", orb)
        if not self._quiet:
            self.window.orderFrontRegardless()
            F.NSTimer.scheduledTimerWithTimeInterval_repeats_block_(4, False, self._check)

    def _check(self, timer) -> None:
        self._leave()

    def _leave(self) -> None:
        """With nothing on it, the window goes away completely, so it costs nothing."""
        if not self.up:
            self.window.setIgnoresMouseEvents_(True)
            self.window.orderOut_(None)

    def hear(self, topic: str, value=None) -> None:
        self.page.hear(topic, value)

    def follow_mouse(self) -> None:
        """Called many times a second. Takes the mouse only while it's on a pop-up, and tilts them as it moves."""
        if not self.up:
            return
        spot, frame = A.NSEvent.mouseLocation(), self.window.frame()
        x, y = spot.x - frame.origin.x, frame.size.height - (spot.y - frame.origin.y)
        if (x, y) == self._mouse:
            return
        self._mouse = (x, y)
        if not A.NSEvent.pressedMouseButtons():  # never let go of one in the middle of a drag
            on = any(left <= x <= left + wide and top <= y <= top + high for left, top, wide, high in self._places)
            if on == bool(self.window.ignoresMouseEvents()):
                self.window.setIgnoresMouseEvents_(not on)
        self.page.hear("mouse", [round(x), round(y)])
