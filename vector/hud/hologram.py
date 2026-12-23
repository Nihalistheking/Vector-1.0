"""Vector's holographic screen: the orb in a corner, pop-ups over whatever you're doing, and the app window."""
from __future__ import annotations

import os

import AppKit as A
import Foundation as F

from .base import Hud
from .page import Page
from .popups import WORDS, Popups

QUIET = bool(os.environ.get("VECTOR_QUIET"))  # runs everything with nothing on screen, for testing at night
ORB = (520, 240)       # the orb's own small window, with room for words beside it
KEEP = {"state", "caption", "brain", "claude", "keys", "choices", "alerts", "mac", "today", "permissions", "memory", "messages", "routines", "music", "school", "school_says", "jobs", "google", "phone", "texts", "free", "call", "plugins", "mind_reading"}  # what a page needs to catch up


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
        self._level = -1.0
        self.screen = A.NSScreen.screens()[0]

        self.orb = floating(ORB)
        self.orb_page = self._page("orb.html", {"mode": "orb"}, ORB)
        self.orb.setContentView_(self.orb_page.view)
        self.place()
        if not QUIET:
            self.orb.orderFrontRegardless()

        self.pops = Popups(floating(self.screen.frame().size), lambda what, value: self.tell(what, value), QUIET)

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

    # What happens to Vector, shown wherever you're looking
    def hear(self, topic: str, value=None) -> None:
        if topic in KEEP:
            self.now[topic] = value
        if topic == "level":
            value = round(min(1.0, value * 7), 2)
            if value == self._level:
                return
            self._level = value
        if topic == "choices":
            self.place()
        if topic in ("ask", "alert", "target"):
            getattr(self, f"_{topic}")(value)
            return
        away = self.pop_ups and not self.in_front  # you're in another app, so what's said shows over it
        if away and (topic in WORDS or topic == "level"):
            if value == "listening" or (topic in ("heard", "step", "caption") and value):
                self._bring_up()
            self.pops.hear(topic, value)
        elif topic == "state":
            self.pops.hear(topic, value if value in ("stopped", "loading") else "idle")
        if topic != "caption" or not (away or self.in_front):  # the pop-ups and the window show those themselves
            self.orb_page.hear(topic, value)
        if topic != "level" or self.window.isVisible():
            self.window_page.hear(topic, value)

    # Pop-ups
    @property
    def pop_ups(self) -> bool:
        return bool(self.now["choices"].get("panels"))

    def pop(self, card: dict) -> None:
        """Shows one over whatever you're doing. With pop-ups off, only the ones that need you still come up."""
        if self.pop_ups or card.get("must") or card.get("warn"):
            self._bring_up()
            self.pops.hear("pop", card)

    def drop(self, id: str) -> None:
        self.pops.hear("drop", id)

    def clear(self) -> None:
        self.pops.hear("clear")

    def is_up(self, id: str) -> bool:
        return id in self.pops.up

    def keep(self) -> None:
        self.pops.hear("keep")

    def follow_mouse(self) -> None:
        self.pops.follow_mouse()

    def _bring_up(self) -> None:
        if not self.pops.up:  # the orb comes to the screen you're on, so its pop-ups are in front of you
            at = A.NSEvent.mouseLocation()
            here = next((x for x in A.NSScreen.screens() if F.NSPointInRect(at, x.frame())), self.screen)
            if here.frame() != self.screen.frame():
                self.screen = here
                self.place()
        self.pops.show(self.screen, self._spot(self.screen))

    def _target(self, spot: dict | None) -> None:
        """Marks what Vector is about to press, right where it is on your screen."""
        if not self.pop_ups:
            return
        if spot:
            self._bring_up()
            screen, tallest = self.screen.frame(), A.NSScreen.screens()[0].frame().size.height
            spot = {**spot, "x": spot["x"] - screen.origin.x, "y": spot["y"] - (tallest - screen.origin.y - screen.size.height)}
        self.pops.hear("target", spot)

    def _alert(self, alert: dict) -> None:
        """Someone got in touch."""
        if alert["how"] == "ignore":
            return
        if self.in_front:
            self.window_page.hear("alert", alert)
        elif self.pop_ups:
            self.orb_page.hear("pulse")
            self.pop({"id": f"from:{alert['who']}", "kind": "message", "title": alert["app"], "who": alert["who"], "text": alert["text"], "stay": 12, "talk": False, **alert.get("more", {})})
        else:
            self.orb_page.hear("alert", alert)

    def _ask(self, question: dict | None) -> None:
        """A yes-or-no question. It waits on screen until you answer."""
        self.window_page.hear("ask", question if self.in_front else None)
        if question and not self.in_front:
            self.pop({"id": "ask", "kind": "ask", "title": "Before I do that", "must": True, "stay": 0, **question})
        else:
            self.drop("ask")

    @property
    def in_front(self) -> bool:
        return bool(self.window.isKeyWindow())

    @property
    def showing(self) -> bool:
        return bool(self.window.isVisible()) and bool(self.window.occlusionState() & A.NSWindowOcclusionStateVisible)

    def open(self, screen: str | None = None) -> None:
        if QUIET:
            return
        A.NSApp.activateIgnoringOtherApps_(True)
        self.window.makeKeyAndOrderFront_(None)
        self.window.makeFirstResponder_(self.window_page.view)
        if screen:
            self.window_page.hear("screen", screen)

    def _corner(self) -> tuple[str, str]:
        return tuple(self.now["choices"].get("corner", "bottom_right").split("_"))

    def place(self) -> None:
        """Puts the orb in its corner of the screen you last used it on."""
        vertical, side = self._corner()
        self.screen = next((x for x in A.NSScreen.screens() if x.frame() == self.screen.frame()), A.NSScreen.screens()[0])  # it may have been unplugged
        area = self.screen.visibleFrame()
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
