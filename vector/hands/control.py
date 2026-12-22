"""The rest of what you can do on a Mac: menus, windows, tabs, scrolling, clicking on what's in a picture, settings, Notes and Shortcuts.

Everything here is judged by the same rules as pressing a button. When it can't tell what it's about to click on a page where that matters, it asks.
"""
from __future__ import annotations

import re
import subprocess
import time

import AppKit as A
import ApplicationServices as AX
import Quartz as Q

from . import safety, screen
from .mac import Trouble, quoted, script
from .safety import ASK, NEVER, OK, Verdict

CAREFUL = re.compile(r"schoology|classroom\.google|canvas|studentvue|turnitin|college ?board|mail|messages|whatsapp|discord|instagram|cart|checkout|amazon|shop|store|pay|order|settings", re.I)
SPLIT = re.compile(r"\s*(?:>|→|›|»)\s*")


def _apps():
    """Every ordinary app with a window, asked fresh each time, so one that just opened counts too."""
    pids = dict.fromkeys(int(w["kCGWindowOwnerPID"]) for w in Q.CGWindowListCopyWindowInfo(Q.kCGWindowListExcludeDesktopElements, 0) or [] if w.get("kCGWindowLayer") == 0)
    found = [A.NSRunningApplication.runningApplicationWithProcessIdentifier_(p) for p in pids]
    return [a for a in found if a and a.activationPolicy() == A.NSApplicationActivationPolicyRegular and a.localizedName()]


def _app(pid: int):
    return AX.AXUIElementCreateApplication(pid)


# Menus
def same(title: str, wanted: str) -> bool:
    plain = lambda s: re.sub(r"[^a-z0-9 ]", "", s.lower().replace("…", "")).strip()
    return bool(plain(wanted)) and plain(title) == plain(wanted)


def _item(pid: int, path: str):
    parts, here = [p for p in SPLIT.split(path.strip()) if p], screen._get(_app(pid), "AXMenuBar")
    for n, part in enumerate(parts):
        items = list(screen._get(here, "AXChildren") or [])
        found = next((i for i in items if same(str(screen._get(i, "AXTitle") or ""), part)), None)
        if found is None:
            names = [t for i in items if (t := str(screen._get(i, "AXTitle") or ""))]
            raise Trouble(f"There's no “{part}” there. It has: {', '.join(names[:40])}.")
        if n == len(parts) - 1:
            return found
        here = next(iter(screen._get(found, "AXChildren") or []), found)
    raise Trouble("Say which menu, such as File > Export.")


def menu(path: str, pid: int = 0) -> str:
    item = _item(pid or screen.peek().pid, path)
    if screen._get(item, "AXEnabled") is False:
        raise Trouble(f"“{path}” is greyed out right now.")
    if AX.AXUIElementPerformAction(item, "AXPress") != 0:
        raise Trouble(f"“{path}” didn't work.")
    return f"Chose {path}."


# Windows
def _windows(app) -> list:
    """An app's windows. macOS only lists the ones on the desktop you're looking at, so its main window is added in case it's on another."""
    it = _app(app.processIdentifier())
    found = list(screen._get(it, "AXWindows") or [])
    main = screen._window(it)
    return found if main is None or any(main == w for w in found) else [*found, main]


def windows() -> str:
    out = []
    for a in _apps():
        for w in _windows(a):
            if title := str(screen._get(w, "AXTitle") or ""):
                out.append(f"{a.localizedName()}: {title[:90]}{' (minimised)' if screen._get(w, 'AXMinimized') else ''}")
    return "\n".join(out[:60]) or "No windows are open."


def _find(words: str):
    want = set(re.findall(r"\w+", words.lower()))
    best = (0, None, None)
    for a in _apps():
        for w in [None, *_windows(a)]:
            name = f"{a.localizedName()} {screen._get(w, 'AXTitle') if w is not None else ''}".lower()
            score = len(want & set(re.findall(r"\w+", name))) - (.1 if w is None else 0)
            best = max(best, (score, a, w), key=lambda x: x[0])
    if best[0] < 1 or best[1] is None:
        raise Trouble(f"I can't find a window for “{words}”.")
    return best[1], best[2]


def switch(words: str) -> str:
    app, window = _find(words)
    if window is not None:
        AX.AXUIElementSetAttributeValue(window, "AXMinimized", False)
        AX.AXUIElementPerformAction(window, "AXRaise")
    app.activateWithOptions_(A.NSApplicationActivateIgnoringOtherApps)
    return f"{app.localizedName()} is in front."


def arrange(how: str, pid: int = 0) -> str:
    window = screen._window(_app(pid or screen.peek().pid))
    if window is None:
        raise Trouble("There's no window in front.")
    if how == "close":
        button = screen._get(window, "AXCloseButton")
        if button is None or AX.AXUIElementPerformAction(button, "AXPress") != 0:
            raise Trouble("That window won't close.")
        return "Closed."
    if how in ("minimise", "full screen", "leave full screen"):
        AX.AXUIElementSetAttributeValue(window, "AXMinimized" if how == "minimise" else "AXFullScreen", how != "leave full screen")
        return "Done."
    area, tall = A.NSScreen.mainScreen().visibleFrame(), A.NSScreen.screens()[0].frame().size.height
    x, y, w, h = area.origin.x, tall - area.origin.y - area.size.height, area.size.width, area.size.height
    x, w = (x + (w / 2 if how == "right half" else 0), w / 2) if "half" in how else (x, w)
    for name, kind, value in (("AXPosition", 1, (x, y)), ("AXSize", 2, (w, h)), ("AXPosition", 1, (x, y))):
        AX.AXUIElementSetAttributeValue(window, name, AX.AXValueCreate(kind, value))
    return "Done."


# The mouse, only when nothing else works. It goes back to where you had it
def _spot(x: float, y: float) -> tuple[float, float]:
    """From a place in the last picture of the screen, which is 1400 wide, to the screen itself."""
    whole, tall = A.NSScreen.mainScreen().frame(), A.NSScreen.screens()[0].frame().size.height
    scale = whole.size.width / 1400
    if not (0 <= x <= 1400 and 0 <= y * scale <= whole.size.height):
        raise Trouble("That's off the screen. Look at the screen again first.")
    return whole.origin.x + x * scale, tall - whole.origin.y - whole.size.height + y * scale


def _under(x: float, y: float) -> str:
    """What's written on whatever is there, if the app says."""
    failed, thing = AX.AXUIElementCopyElementAtPosition(AX.AXUIElementCreateSystemWide(), x, y, None)
    for _ in range(3):
        if failed or thing is None:
            return ""
        if words := next((str(v) for n in ("AXTitle", "AXDescription", "AXValue", "AXHelp") if (v := screen._get(thing, n)) and isinstance(v, str)), ""):
            return words[:80]
        thing = screen._get(thing, "AXParent")
    return ""


def _mouse(kind: int, spot, button: int = 0, count: int = 1) -> None:
    event = Q.CGEventCreateMouseEvent(None, kind, spot, button)
    Q.CGEventSetIntegerValueField(event, Q.kCGMouseEventClickState, count)
    Q.CGEventPost(Q.kCGHIDEventTap, event)
    time.sleep(.03)


def click(x: float, y: float, kind: str = "click", to_x: float | None = None, to_y: float | None = None) -> str:
    spot, was = _spot(x, y), Q.CGEventGetLocation(Q.CGEventCreate(None))
    down, up, button = (Q.kCGEventRightMouseDown, Q.kCGEventRightMouseUp, 1) if kind == "right click" else (Q.kCGEventLeftMouseDown, Q.kCGEventLeftMouseUp, 0)
    _mouse(Q.kCGEventMouseMoved, spot)
    if kind == "drag":
        end = _spot(to_x, to_y)
        _mouse(down, spot)
        for i in range(1, 13):
            _mouse(Q.kCGEventLeftMouseDragged, (spot[0] + (end[0] - spot[0]) * i / 12, spot[1] + (end[1] - spot[1]) * i / 12))
        _mouse(up, end)
    else:
        for n in (1, 2) if kind == "double click" else (1,):
            _mouse(down, spot, button, n)
            _mouse(up, spot, button, n)
    Q.CGWarpMouseCursorPosition(was)
    return "Done. Look again to see what changed."


def may_click(x: float, y: float, kind: str = "click", cloud: bool = True, **_) -> Verdict:
    front, label = screen.peek(), _under(*_spot(x, y))
    if not label and safety.press("Next", front.app, front.place).what != NEVER:  # a place where even a harmless button is off limits stays that way
        return Verdict(ASK, "I can't tell what that button is") if CAREFUL.search(f"{front.app} {front.place}") else OK
    return safety.press(label, front.app, front.place)


def scroll(direction: str, screens: float = .8) -> str:
    front = screen.peek()
    lines = int(max(1, min(60, 30 * screens))) * (1 if direction in ("up", "left") else -1)
    across = direction in ("left", "right")
    for _ in range(3):
        Q.CGEventPostToPid(front.pid, Q.CGEventCreateScrollWheelEvent(None, Q.kCGScrollEventUnitLine, 2, 0 if across else lines // 3 or lines, lines // 3 or lines if across else 0))
        time.sleep(.04)
    return f"Scrolled {direction}. Look again to see what's there."


# Your own Chrome, with every account that's signed in there
def tabs() -> str:
    found = script('set out to ""\ntell application "Google Chrome"\nrepeat with w from 1 to count of windows\nrepeat with t from 1 to count of tabs of window w\nset out to out & w & "." & t & tab & (title of tab t of window w) & tab & (URL of tab t of window w) & linefeed\nend repeat\nend repeat\nend tell\nreturn out')
    lines = [line.split("\t") for line in found.splitlines() if line.count("\t") == 2]
    return "\n".join(f"{n}: {title[:80]} ({re.sub(r'^https?://(www[.])?', '', url)[:60]})" for n, title, url in lines if not safety.is_bank(f"{title} {url}")) or "Chrome has no tabs open."


def tab(number: str, close: bool = False) -> str:
    if not (m := re.fullmatch(r"(\d+)\.(\d+)", number.strip())):
        raise Trouble("Use a number from the list of tabs, such as 1.3.")
    w, t = m[1], m[2]
    script(f'tell application "Google Chrome"\n' + (f"close tab {t} of window {w}" if close else f"set active tab index of window {w} to {t}\nset index of window {w} to 1\nactivate") + "\nend tell")
    return "Closed that tab." if close else "It's in front."


# Settings, Notes and Shortcuts
def setting(what: str, on: bool = True) -> str:
    if what == "wifi":
        port = re.search(r"Wi-Fi\nDevice: (\w+)", subprocess.run(["/usr/sbin/networksetup", "-listallhardwareports"], capture_output=True, text=True, timeout=10).stdout)
        subprocess.run(["/usr/sbin/networksetup", "-setairportpower", port[1] if port else "en0", "on" if on else "off"], check=True, timeout=15)
        return f"Wi-Fi is {'on' if on else 'off'}."
    if what in ("lock", "sleep the screen"):
        subprocess.run(["/usr/bin/pmset", "displaysleepnow"], check=True, timeout=10)
        return "The screen is off. It asks for your password if you've set it to."
    subprocess.run(["/usr/bin/open", f"x-apple.systempreferences:{ {'bluetooth': 'com.apple.BluetoothSettings', 'displays': 'com.apple.Displays-Settings.extension', 'notifications': 'com.apple.Notifications-Settings.extension', 'sound': 'com.apple.Sound-Settings.extension', 'focus': 'com.apple.Focus-Settings.extension', 'battery': 'com.apple.Battery-Settings.extension'}.get(what, 'com.apple.systempreferences.GeneralSettings')}"], check=True, timeout=10)
    return f"System Settings is open at {what}."


def note(title: str, words: str) -> str:
    body = "<div><b>" + title.replace("<", "&lt;") + "</b></div>" + "".join(f"<div>{line.replace('<', '&lt;') or '<br>'}</div>" for line in words.splitlines())
    script(f'tell application "Notes" to make new note with properties {{body:{quoted(body)}}}')
    return f"Saved “{title}” in Notes."


def notes(words: str) -> str:
    found = script(f'set out to ""\ntell application "Notes"\nrepeat with n in (notes whose plaintext contains {quoted(words)})\nset out to out & (name of n) & ": " & (plaintext of n) & linefeed & "---" & linefeed\nif length of out > 12000 then exit repeat\nend repeat\nend tell\nreturn out')
    return found[:12_000] or f"No notes mention “{words}”."


def shortcuts() -> str:
    return subprocess.run(["/usr/bin/shortcuts", "list"], capture_output=True, text=True, timeout=20).stdout.strip()[:4000] or "There are no shortcuts."


def shortcut(name: str) -> str:
    done = subprocess.run(["/usr/bin/shortcuts", "run", name], capture_output=True, text=True, timeout=120)
    if done.returncode:
        raise Trouble(f"The shortcut “{name}” didn't work.")
    return f"Ran {name}. {done.stdout.strip()[:1500]}".strip()


def tools(hands) -> list:
    from .toolbox import Tool, text
    here = lambda: screen.peek()
    look = lambda **given: safety.look(here().app, here().place, given.get("cloud", True), hands.blocked())
    choose = lambda path, cloud=True: safety.press(SPLIT.split(path.strip())[-1], here().app, here().place)
    pick = lambda about, *options: {"type": "string", "enum": list(options), "description": about}
    number = lambda about: {"type": "number", "description": about}
    return [
        Tool("choose_menu", "Choose something from the menu bar of the app in front. Often the surest way to do a thing.", {"path": text("The way there, such as File > Export as PDF")}, menu, choose, lambda path: f"Shall I choose {path}?", lambda path: f"Choosing {path}"),
        Tool("scroll", "Scroll the window in front, to see more of it.", {"direction": pick("Which way", "down", "up", "left", "right"), "screens": number("How far, in screenfuls. Usually 0.8")}, scroll, look, steps=lambda **_: "Scrolling", optional=("screens",)),
        Tool("click_at", "Use the mouse on a place in the last picture from see_screen, counted from its top left. Only when press can't reach something, such as a drawing, a game or a page that's one big picture.",
             {"x": number("Across"), "y": number("Down"), "kind": pick("What to do", "click", "double click", "right click", "drag"), "to_x": number("For drag: where to"), "to_y": number("For drag: where to")}, click, may_click,
             lambda **_: "Shall I click there? I can't tell what that button is.", lambda kind="click", **_: "Using the mouse", ("kind", "to_x", "to_y")),
        Tool("open_windows", "List every window that's open, in every app.", {}, windows),
        Tool("switch_to", "Bring an app or one of its windows to the front.", {"window": text("Words from the app or the window's title")}, lambda window: switch(window), steps=lambda window: f"Switching to {window}"),
        Tool("arrange_window", "Move, size or close the window in front.", {"how": pick("What to do", "left half", "right half", "fill", "full screen", "leave full screen", "minimise", "close")}, arrange),
        Tool("chrome_tabs", "List the tabs open in the user's own Chrome, in all their accounts.", {}, tabs, steps=lambda **_: "Looking at your tabs"),
        Tool("chrome_tab", "Go to one of those tabs, or close it. Then read it with look_at_window.", {"number": text("Its number in the list, such as 1.3"), "close": {"type": "boolean"}}, tab, optional=("close",)),
        Tool("mac_setting", "Turn Wi-Fi on or off, lock the screen, or open a page of System Settings.", {"what": pick("Which", "wifi", "lock", "bluetooth", "displays", "notifications", "sound", "focus", "battery", "general"), "on": {"type": "boolean"}}, setting, optional=("on",)),
        Tool("new_note", "Save something in the user's Notes app.", {"title": text("A short title"), "words": text("What it says")}, note, lambda title, words, cloud=True: Verdict(NEVER, "I never write down passwords or card details") if safety.looks_secret(f"{title} {words}") else OK),
        Tool("search_notes", "Search the user's Notes app and read what's found.", {"words": text("A word or phrase that's in the note")}, notes, steps=lambda words: f"Searching your notes for “{words}”"),
        Tool("list_shortcuts", "List the user's shortcuts from the Shortcuts app.", {}, shortcuts),
        Tool("run_shortcut", "Run one of the user's shortcuts by name.", {"name": text("Its exact name")}, shortcut, lambda name, cloud=True: Verdict(ASK, "a shortcut can do almost anything"), lambda name: f"Shall I run your shortcut {name}?")]


RULE = ("You can control this whole Mac as the user would: any app, window, menu, tab or setting. For a job with several steps, keep going until it's really done: look, act, then look again to check, and try another way if something doesn't work. "
        "Prefer press and choose_menu, and use the mouse only when they can't reach something. Say a few words as you go on longer jobs.")
