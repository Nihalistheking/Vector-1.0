"""Reading and working the window in front, the way a screen reader does. It doesn't move your mouse."""
from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field

import AppKit as A
import ApplicationServices as AX
import Quartz as Q

from .mac import Trouble, front
from .safety import look

log = logging.getLogger("vector.screen")
PRESSABLE = {"AXButton", "AXLink", "AXMenuItem", "AXMenuButton", "AXPopUpButton", "AXCheckBox", "AXRadioButton", "AXTab", "AXDisclosureTriangle", "AXSwitch", "AXCell", "AXMenuBarItem"}
TYPABLE = {"AXTextField", "AXTextArea", "AXComboBox", "AXSearchField"}
KEYS = {"return": 36, "enter": 36, "tab": 48, "space": 49, "delete": 51, "backspace": 51, "escape": 53, "left": 123, "right": 124, "down": 125, "up": 126, "home": 115, "end": 119, "pageup": 116, "pagedown": 121,
        **{c: k for c, k in zip("asdfhgzxcv", range(10))}, "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "o": 31, "u": 32, "i": 34, "p": 35, "l": 37, "j": 38, "k": 40, "n": 45, "m": 46,
        "1": 18, "2": 19, "3": 20, "4": 21, "5": 23, "6": 22, "7": 26, "8": 28, "9": 25, "0": 29, ",": 43, ".": 47, "/": 44, "-": 27, "=": 24}
FLAGS = {"cmd": Q.kCGEventFlagMaskCommand, "command": Q.kCGEventFlagMaskCommand, "shift": Q.kCGEventFlagMaskShift, "alt": Q.kCGEventFlagMaskAlternate, "option": Q.kCGEventFlagMaskAlternate,
         "ctrl": Q.kCGEventFlagMaskControl, "control": Q.kCGEventFlagMaskControl}


@dataclass
class Thing:
    element: object
    role: str
    label: str
    secure: bool = False


@dataclass
class View:
    """One look at a window. Its numbers stay good until the next look."""
    app: str = ""
    pid: int = 0
    title: str = ""
    url: str = ""
    text: str = ""
    things: dict[int, Thing] = field(default_factory=dict)

    @property
    def place(self) -> str:
        return f"{self.title} {self.url}"


def _get(element, name: str):
    error, value = AX.AXUIElementCopyAttributeValue(element, name, None)
    return value if error == 0 else None


def _words(element) -> str:
    for name in ("AXTitle", "AXDescription", "AXValue", "AXPlaceholderValue", "AXHelp"):
        value = _get(element, name)
        if isinstance(value, str) and value.strip():
            return " ".join(value.split())
    return ""


def _window(app):
    """The app's front window. Some apps answer with themselves instead, so this checks that it really is a window."""
    for found in (_get(app, "AXFocusedWindow"), _get(app, "AXMainWindow"), *(_get(app, "AXWindows") or [])):
        if found is not None and _get(found, "AXRole") in ("AXWindow", "AXSheet"):
            return found
    return None


def peek(pid: int = 0) -> View:
    """Which window is in front, without reading what's in it. Enough for the safety check to decide first."""
    now = front() if not pid else {"app": str(A.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid).localizedName()), "pid": pid}
    view = View(app=now["app"], pid=now["pid"])
    if AX.AXIsProcessTrusted() and now["pid"]:
        window = _window(AX.AXUIElementCreateApplication(now["pid"]))
        if window is not None:
            view.title = str(_get(window, "AXTitle") or "")[:200]
            view.url = str(_get(window, "AXDocument") or "")[:300]
    return view


def read(most: int = 9_000, seconds: float = 4, pid: int = 0) -> View:
    """Everything a screen reader would say about the window in front, with a number for each thing you can press or type in."""
    if not AX.AXIsProcessTrusted():
        raise Trouble("I need the Accessibility permission to read the screen.")
    view = peek(pid)
    app = AX.AXUIElementCreateApplication(view.pid)
    if "Chrome" in view.app or "Edge" in view.app or "Arc" in view.app:
        AX.AXUIElementSetAttributeValue(app, "AXEnhancedUserInterface", True)  # Chrome only describes pages when asked
    window = _window(app)
    if window is None:
        raise Trouble(f"{view.app or 'That app'} has no window open.")
    lines: list[str] = []
    size, until, seen = 0, time.monotonic() + seconds, 0

    def walk(element, depth: int) -> None:
        nonlocal size, seen
        seen += 1
        if size > most or time.monotonic() > until or depth > 60 or seen > 6000:
            return
        role = str(_get(element, "AXRole") or "")
        if role == "AXWebArea" and not view.url.startswith("http"):
            view.url = str(_get(element, "AXURL") or view.url)[:300]
        line = ""
        if role in PRESSABLE or role in TYPABLE:
            secure = str(_get(element, "AXSubrole") or "") == "AXSecureTextField"
            label = _words(element) if role not in TYPABLE else " ".join(filter(None, (str(_get(element, n) or "") for n in ("AXTitle", "AXDescription", "AXPlaceholderValue"))))
            if role not in TYPABLE and not label:
                label = " ".join(filter(None, (_words(c) for c in (_get(element, "AXChildren") or [])[:4])))
            n = len(view.things) + 1
            view.things[n] = Thing(element, role, label[:120], secure)
            kind = "password field" if secure else re.sub(r"(?<!^)(?=[A-Z])", " ", role[2:]).lower()
            value = "" if secure or role not in TYPABLE else str(_get(element, "AXValue") or "")[:200]
            line = f"[{n}] {kind}: {label[:120]}" + (f" = “{value}”" if value else "")
        elif role in ("AXStaticText", "AXHeading"):
            line = _words(element)[:600]
        if line and (not lines or lines[-1] != line):
            lines.append(line)
            size += len(line) + 1
        if role in PRESSABLE and role != "AXCell":
            return
        for child in _get(element, "AXChildren") or []:
            walk(child, depth + 1)

    walk(window, 0)
    view.text = "\n".join(lines) + ("\n…(there's more below)" if size > most else "")
    return view


def where(thing: Thing) -> dict | None:
    """Where it is on the screen, measured from the top left of the main display."""
    place, size = _get(thing.element, "AXPosition"), _get(thing.element, "AXSize")
    if place is None or size is None:
        return None
    ok, point = AX.AXValueGetValue(place, AX.kAXValueCGPointType, None)
    fine, extent = AX.AXValueGetValue(size, AX.kAXValueCGSizeType, None)
    return {"x": point.x, "y": point.y, "w": extent.width, "h": extent.height} if ok and fine and extent.width > 1 else None


def selection(pid: int) -> str:
    """The words you've highlighted in that app, if any."""
    focused = _get(AX.AXUIElementCreateApplication(pid), "AXFocusedUIElement")
    return str(_get(focused, "AXSelectedText") or "").strip() if focused is not None else ""


def copied() -> str | None:
    """The words you last copied. Password managers mark what they copy as secret, and that's never read."""
    board = A.NSPasteboard.generalPasteboard()
    if any("Concealed" in str(t) or "password" in str(t).lower() for t in board.types() or []):
        return None
    return str(board.stringForType_(A.NSPasteboardTypeString) or "").strip()


def press(thing: Thing) -> None:
    error = AX.AXUIElementPerformAction(thing.element, "AXPress")
    if error:
        raise Trouble(f"“{thing.label or 'That'}” didn't respond.")


def type_into(thing: Thing, text: str, replace: bool = False) -> None:
    AX.AXUIElementSetAttributeValue(thing.element, "AXFocused", True)
    if replace and AX.AXUIElementSetAttributeValue(thing.element, "AXValue", text) == 0:
        return
    if AX.AXUIElementSetAttributeValue(thing.element, "AXSelectedText", text):
        raise Trouble("I couldn't type there.")


def keys(combo: str, pid: int) -> None:
    *mods, key = combo.lower().replace(" ", "").split("+")
    if key not in KEYS or any(m not in FLAGS for m in mods):
        raise Trouble(f"I don't know the keys {combo}.")
    flags = 0
    for m in mods:
        flags |= FLAGS[m]
    for down in (True, False):
        event = Q.CGEventCreateKeyboardEvent(None, KEYS[key], down)
        Q.CGEventSetFlags(event, flags)
        Q.CGEventPostToPid(pid, event)
        time.sleep(.02)


def picture(blocked: tuple[str, ...], width: int = 1400) -> bytes:
    """A picture of the screen you're on, as a JPEG, with blocked apps, bank pages and Vector itself left out."""
    import ScreenCaptureKit as SC
    from threading import Event
    if not Q.CGPreflightScreenCaptureAccess():
        raise Trouble("I need the Screen Recording permission to see the screen.")
    ready, found = Event(), []

    def listed(content, error) -> None:  # callbacks must return nothing, or macOS stops the whole app
        found.append((content, error))
        ready.set()

    SC.SCShareableContent.getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_(False, True, listed)
    if not ready.wait(8) or not found[0][0]:
        raise Trouble("I couldn't see the screen just now.")
    content = found[0][0]
    here = A.NSScreen.mainScreen().deviceDescription()["NSScreenNumber"]
    if not content.displays():
        raise Trouble("I can't see the screen while it's turned off.")
    display = next((d for d in content.displays() if d.displayID() == here), content.displays()[0])
    def private(window) -> bool:
        app = str(window.owningApplication().applicationName() or "") if window.owningApplication() else ""
        return app == "Vector" or not look(app, str(window.title() or ""), True, blocked)

    hidden = [w for w in content.windows() if private(w)]
    config = SC.SCStreamConfiguration.alloc().init()
    config.setWidth_(width)
    config.setHeight_(round(width * display.height() / display.width()))
    config.setShowsCursor_(False)
    what = SC.SCContentFilter.alloc().initWithDisplay_excludingWindows_(display, hidden)
    done, got = Event(), []

    def taken(image, error) -> None:
        got.append((image, error))
        done.set()

    SC.SCScreenshotManager.captureImageWithFilter_configuration_completionHandler_(what, config, taken)
    if not done.wait(8) or not got[0][0]:
        raise Trouble("I couldn't take that picture.")
    rep = A.NSBitmapImageRep.alloc().initWithCGImage_(got[0][0])
    return bytes(rep.representationUsingType_properties_(A.NSBitmapImageFileTypeJPEG, {A.NSImageCompressionFactor: .72}))
