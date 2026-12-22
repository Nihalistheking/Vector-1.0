"""What macOS lets Vector do, and asking for the rest one question at a time.

macOS asks in Vector's name, so this has to run inside Vector.app.
"""
from __future__ import annotations

import ctypes
import logging
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import Event, Thread

import AppKit as A
import ApplicationServices as AX
import AVFoundation as AV
import Contacts as CN
import EventKit as EK
import Foundation as F
import Quartz as Q

log = logging.getLogger("vector.permissions")
PANE = "x-apple.systempreferences:com.apple.preference.security?Privacy_"
APPS = {"com.apple.finder": "Finder", "com.apple.systemevents": "System Events", "com.google.Chrome": "Google Chrome",
        "com.spotify.client": "Spotify", "com.apple.Notes": "Notes", "com.apple.MobileSMS": "Messages"}
FULL = 3  # what macOS calls "allowed" for the microphone, calendars, reminders and contacts


class _Target(ctypes.Structure):
    _pack_ = 2
    _fields_ = [("kind", ctypes.c_uint32), ("data", ctypes.c_void_p)]


_EVENTS = ctypes.CDLL("/System/Library/Frameworks/CoreServices.framework/CoreServices")


def _code(four: bytes) -> ctypes.c_uint32:
    return ctypes.c_uint32(int.from_bytes(four, "big"))


def may_control(bundle: str, ask: bool = False) -> bool:
    """Whether Vector may work in another app. Asking waits for your answer, so never do it on the main thread.

    macOS never answers at all about an app that isn't open, so that counts as a no.
    """
    if not A.NSRunningApplication.runningApplicationsWithBundleIdentifier_(bundle):
        return False
    target, name = _Target(), bundle.encode()
    _EVENTS.AECreateDesc(_code(b"bund"), name, ctypes.c_long(len(name)), ctypes.byref(target))
    try:
        return _EVENTS.AEDeterminePermissionToAutomateTarget(ctypes.byref(target), _code(b"****"), _code(b"****"), ctypes.c_bool(ask)) == 0
    finally:
        _EVENTS.AEDisposeDesc(ctypes.byref(target))


def _can_read_protected_files() -> bool:
    try:
        with open(Path.home() / "Library/Messages/chat.db", "rb") as f:
            return bool(f.read(1))
    except OSError:
        return False


@dataclass
class Permission:
    id: str
    title: str
    why: str
    allowed: Callable[[], bool]
    ask: Callable[[Event], object]
    pane: str = ""  # a switch in System Settings, rather than a simple Allow button


def _wait(start: Callable) -> Callable[[Event], object]:
    return lambda done: start(lambda *_: done.set())  # set() returns nothing, which is what macOS needs


def _store():
    return EK.EKEventStore.alloc().init()


ALL = [
    Permission("mic", "Microphone", "To hear you while you hold to talk.",
               lambda: AV.AVCaptureDevice.authorizationStatusForMediaType_(AV.AVMediaTypeAudio) == FULL,
               _wait(lambda done: AV.AVCaptureDevice.requestAccessForMediaType_completionHandler_(AV.AVMediaTypeAudio, done)), ),
    Permission("calendar", "Calendar", "To show your day.",
               lambda: EK.EKEventStore.authorizationStatusForEntityType_(EK.EKEntityTypeEvent) == FULL,
               _wait(lambda done: _store().requestFullAccessToEventsWithCompletion_(done))),
    Permission("reminders", "Reminders", "To tell you about them and add new ones.",
               lambda: EK.EKEventStore.authorizationStatusForEntityType_(EK.EKEntityTypeReminder) == FULL,
               _wait(lambda done: _store().requestFullAccessToRemindersWithCompletion_(done))),
    Permission("contacts", "Contacts", "To match a phone number to a name on your alert list.",
               lambda: CN.CNContactStore.authorizationStatusForEntityType_(CN.CNEntityTypeContacts) == FULL,
               _wait(lambda done: CN.CNContactStore.alloc().init().requestAccessForEntityType_completionHandler_(CN.CNEntityTypeContacts, done))),
    Permission("control", "Accessibility", "To click and type in other apps for you.", AX.AXIsProcessTrusted,
               lambda _: AX.AXIsProcessTrustedWithOptions({AX.kAXTrustedCheckOptionPrompt: True}), "Accessibility"),
    Permission("keys", "Input Monitoring", "To notice the talk key in any app.", Q.CGPreflightListenEventAccess,
               lambda _: Q.CGRequestListenEventAccess(), "ListenEvent"),
    Permission("files", "Full Disk Access", "To read your texts for alerts. They stay on this Mac.", _can_read_protected_files,
               lambda _: _can_read_protected_files(), "AllFiles"),
    Permission("screen", "Screen Recording", "To see your screen when you ask about it.", Q.CGPreflightScreenCaptureAccess,
               lambda _: Q.CGRequestScreenCaptureAccess(), "ScreenCapture"),
]


def state() -> list[dict]:
    return [{"id": p.id, "title": p.title, "why": p.why, "on": bool(p.allowed())} for p in ALL]


def open_pane(pane: str) -> None:
    A.NSWorkspace.sharedWorkspace().openURL_(F.NSURL.URLWithString_(PANE + pane))


def ask_one(which: str) -> None:
    """One permission, because you pressed its button. Run it on its own thread."""
    p = next(p for p in ALL if p.id == which)
    p.ask(Event())
    if p.pane or not p.allowed():
        time.sleep(.6)
        open_pane(p.pane or {"calendar": "Calendars", "mic": "Microphone"}.get(p.id, p.id.capitalize()))


def ask_all(say: Callable[[str], None], changed: Callable[[], None], patience: float = 240) -> list[str]:
    """Goes through everything that isn't allowed yet, and returns what's still missing. Run it on its own thread."""
    for p in (p for p in ALL if not p.pane and not p.allowed()):
        say(f"Press Allow for {p.title}. {p.why}")
        done = Event()
        p.ask(done)
        done.wait(patience)
        log.info("%s allowed: %s", p.title, bool(p.allowed()))
        changed()
    for p in (p for p in ALL if p.pane and not p.allowed()):
        say(f"Turn on Vector under {p.title}. {p.why}")
        p.ask(Event())
        time.sleep(1.2)
        open_pane(p.pane)
        until = time.monotonic() + patience
        while time.monotonic() < until and not p.allowed():
            time.sleep(1)
        log.info("%s allowed: %s", p.title, bool(p.allowed()))
        changed()
    for bundle, name in APPS.items():
        if A.NSWorkspace.sharedWorkspace().URLForApplicationWithBundleIdentifier_(bundle) is None or may_control(bundle):
            continue
        running = A.NSRunningApplication.runningApplicationsWithBundleIdentifier_
        opened = not running(bundle)
        if opened:
            subprocess.run(["/usr/bin/open", "-g", "-j", "-b", bundle], check=False)
            until = time.monotonic() + 8
            while not running(bundle) and time.monotonic() < until:
                time.sleep(.5)
            time.sleep(1)
        if not running(bundle):
            log.info("%s didn't open, so macOS can't ask about it yet", name)
            continue
        say(f"Press Allow, so Vector can work in {name}.")
        answer = Thread(target=may_control, args=(bundle, True), daemon=True)
        answer.start()
        answer.join(60)
        log.info("May work in %s: %s", name, may_control(bundle))
        if opened:
            for app in running(bundle):
                app.terminate()
    return [p.title for p in ALL if not p.allowed()]
