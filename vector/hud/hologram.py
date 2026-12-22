"""Vector's holographic screen: the orb in a corner, the panels over your desktop, and the app window."""
from __future__ import annotations

import os

import AppKit as A
import Foundation as F

from .base import Hud
from .page import Page

QUIET = bool(os.environ.get("VECTOR_QUIET"))  # runs everything with nothing on screen, for testing at night
ORB = (520, 240)       # the orb's own small window, with room for words beside it
KEEP = {"state", "caption", "brain", "claude", "keys", "choices", "alerts", "mac", "today", "permissions", "memory", "messages", "routines", "music", "school", "school_says", "plugins", "mind_reading"}  # what a page needs to catch up
TALKING = {"listening", "thinking", "speaking"}


def after(seconds: float, do) -> F.NSTimer:
    def tick(timer) -> None:
        do()
    return F.NSTimer.scheduledTimerWithTimeInterval_repeats_block_(seconds, False, tick)


def floating(size) -> A.NSPanel:
    """A see-through window above every app that clicks pass straight through."""
    panel = A.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
        F.NSMakeRect(0, 0, *size), A.NSWindowStyleMaskBorderless | A.NSWindowStyleMaskNonactivatingPanel,
        A.NSBackingStoreBuffered, False)
    panel.setOpaque_(False)
    panel.setBackgroundColor_(A.NSColor.clearColor())
    panel.setHasShadow_(False)
    panel.setLevel_(A.NSStatusWindowLevel)
    panel.setIgnoresMouseEvents_(True)
    panel.setHidesOnDeactivate_(False)
    panel.setAnimationBehavior_(A.NSWindowAnimationBehaviorNone)
    panel.setCollectionBehavior_(A.NSWindowCollectionBehaviorCanJoinAllSpaces
                                 | A.NSWindowCollectionBehaviorFullScreenAuxiliary
                                 | A.NSWindowCollectionBehaviorStationary)
    return panel


class DragStrip(A.NSView):
    """The top of the app window, which has no title bar, still moves it like any other window."""
    def mouseDown_(self, event):
        window = self.window()
        window.performZoom_(None) if event.clickCount() == 2 else window.performWindowDragWithEvent_(event)


class Hologram(Hud):
    def start(self) -> None:
        self.now: dict = {"state": "loading", "size": self.settings.get("size", 92),
                          "captions": bool(self.settings.get("captions", True)),
                          "choices": {"panels": True, "corner": self.settings.get("corner", "bottom_right")}}
        self._timer: F.NSTimer | None = None
        self.panels_open = False
        self._level = -1.0

        self.orb = floating(ORB)
        self.orb_page = self._page("orb.html", {"mode": "orb"}, ORB)
        self.orb.setContentView_(self.orb_page.view)
        self.place()
        if not QUIET:
            self.orb.orderFrontRegardless()

        size = A.NSScreen.mainScreen().frame().size
        self.panels = floating(size)
        self.panels_page = self._page("index.html", {"mode": "overlay"}, size)
        self.panels.setContentView_(self.panels_page.view)

        self.window_page = self._page("index.html", {"mode": "window", "mac": True}, (1360, 860))
        self.window = self._make_window(self.window_page.view)

    def _page(self, file: str, about: dict, size) -> Page:
        return Page(file, about, tuple(size), lambda what, value: self.tell(what, value),
                    lambda: {**{k: v for k, v in self.now.items() if k != "state"}, "state": self.now["state"]})

    def _make_window(self, view) -> A.NSWindow:
        style = (A.NSWindowStyleMaskTitled | A.NSWindowStyleMaskClosable | A.NSWindowStyleMaskMiniaturizable
                 | A.NSWindowStyleMaskResizable | A.NSWindowStyleMaskFullSizeContentView)
        window = A.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            F.NSMakeRect(0, 0, 1360, 860), style, A.NSBackingStoreBuffered, False)
        window.setTitle_("Vector")
        window.setTitleVisibility_(A.NSWindowTitleHidden)
        window.setTitlebarAppearsTransparent_(True)
        window.setReleasedWhenClosed_(False)
        window.setContentMinSize_(F.NSMakeSize(760, 620))
        window.setAppearance_(A.NSAppearance.appearanceNamed_(A.NSAppearanceNameDarkAqua))
        window.setBackgroundColor_(A.NSColor.colorWithSRGBRed_green_blue_alpha_(.004, .024, .04, 1))
        window.setCollectionBehavior_(A.NSWindowCollectionBehaviorFullScreenPrimary)
        whole = window.contentView()
        view.setFrame_(whole.bounds())
        view.setAutoresizingMask_(A.NSViewWidthSizable | A.NSViewHeightSizable)
        whole.addSubview_(view)
        strip = DragStrip.alloc().initWithFrame_(F.NSMakeRect(0, whole.bounds().size.height - 66, whole.bounds().size.width, 66))
        strip.setAutoresizingMask_(A.NSViewWidthSizable | A.NSViewMinYMargin)
        whole.addSubview_(strip)
        window.center()
        window.setFrameAutosaveName_("Vector")
        return window

    # What happens to Vector, shown on whichever of the three is in view.
    def hear(self, topic: str, value=None) -> None:
        if topic in KEEP:
            self.now[topic] = value
        if topic == "level":
            value = round(min(1.0, value * 7), 2)
            if value == self._level:
                return
            self._level = value
        if topic == "state":
            self._follow(value)
        if topic == "choices":
            self.place()
            if not value.get("panels") and self.panels_open:
                self._close()
        if topic == "ask":
            self._ask(value)
            return
        if topic == "target":
            self._target(value)
            return
        if topic == "alert":  # shown once, wherever you're looking
            page = self.window_page if self.in_front else self.panels_page if self.panels_open else self.orb_page
            page.hear(topic, value)
            return
        if topic != "caption" or not self.in_front:  # the window shows those itself
            self.orb_page.hear(topic, value)
        self.panels_page.hear(topic, value)
        if topic != "level" or self.window.isVisible():
            self.window_page.hear(topic, value)

    def _target(self, spot: dict | None) -> None:
        """Marks what Vector is about to press, on the panels that lie over your screen."""
        if spot and self.panels_open and self.panels.screen():
            screen, tallest = self.panels.screen().frame(), A.NSScreen.screens()[0].frame().size.height
            spot = {**spot, "x": spot["x"] - screen.origin.x, "y": spot["y"] - (tallest - screen.origin.y - screen.size.height)}
        self.panels_page.hear("target", spot if self.panels_open else None)

    def _ask(self, question: dict | None) -> None:
        """A yes-or-no question. The orb's window takes clicks only while one is showing."""
        if question and self.in_front:
            self.window_page.hear("ask", question)
            return
        self.window_page.hear("ask", None)
        self.orb.setIgnoresMouseEvents_(question is None)
        self.orb.setAlphaValue_(1 if question or not self.panels_open else 0)
        self.orb_page.hear("ask", question)

    @property
    def in_front(self) -> bool:
        return bool(self.window.isKeyWindow())

    @property
    def showing(self) -> bool:
        seen = bool(self.window.isVisible()) and bool(self.window.occlusionState() & A.NSWindowOcclusionStateVisible)
        return seen or self.panels_open

    def open(self, screen: str | None = None) -> None:
        if QUIET:
            return
        A.NSApp.activateIgnoringOtherApps_(True)
        self.window.makeKeyAndOrderFront_(None)
        self.window.makeFirstResponder_(self.window_page.view)
        if screen:
            self.window_page.hear("screen", screen)

    # The orb flies out into the panels when you talk, and back to its corner afterwards.
    def _follow(self, state: str) -> None:
        wants = self.now["choices"].get("panels") and not self.in_front
        if state in ("listening", "thinking") and wants and not self.panels_open:
            self._open()
        if self._timer:
            self._timer.invalidate()
            self._timer = None
        if self.panels_open and state not in TALKING:
            self._timer = after(1.4 if state == "stopped" else 5, self._close)

    def _open(self) -> None:
        self.panels_open = True
        screen = A.NSScreen.mainScreen()  # the one you're working on
        self.panels.setFrame_display_(screen.frame(), False)
        self.panels_page.hear("open", self._spot(screen))
        self.panels.orderFrontRegardless()
        after(.12, self._orb_away)

    def _orb_away(self) -> None:
        if self.panels_open and self.orb.ignoresMouseEvents():
            self.orb.setAlphaValue_(0)
            self.orb_page.hear("show", False)

    def _close(self) -> None:
        self._timer = None
        self.panels_open = False
        self.panels_page.hear("close", self._spot(self.panels.screen() or A.NSScreen.mainScreen()))
        after(.8, self._orb_back)

    def _orb_back(self) -> None:
        if not self.panels_open:
            self.orb_page.hear("show", True)
            self.orb.setAlphaValue_(1)
            after(.1, self._panels_away)

    def _panels_away(self) -> None:
        if not self.panels_open:
            self.panels.orderOut_(None)
            self.panels_page.hear("rest")

    def _corner(self) -> tuple[str, str]:
        return tuple(self.now["choices"].get("corner", "bottom_right").split("_"))

    def place(self) -> None:
        """Puts the orb in its corner of the main screen."""
        vertical, side = self._corner()
        area = A.NSScreen.screens()[0].visibleFrame()
        self.orb.setFrameOrigin_(F.NSMakePoint(area.origin.x + (area.size.width - ORB[0] if side == "right" else 0),
                                               area.origin.y + (area.size.height - ORB[1] if vertical == "top" else 0)))

    def _spot(self, screen) -> dict:
        """The orb's place, measured from the top left of a screen, the way its page counts."""
        vertical, side = self._corner()
        whole, area, inset = screen.frame(), screen.visibleFrame(), 84
        above = whole.origin.y + whole.size.height - area.origin.y - area.size.height
        left = area.origin.x - whole.origin.x
        return {"x": left + (area.size.width - inset if side == "right" else inset),
                "y": above + (area.size.height - inset if vertical == "bottom" else inset), "r": self.now["size"] / 2}
