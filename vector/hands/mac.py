"""Everyday things on this Mac: apps, volume, dark mode and music."""
from __future__ import annotations

import difflib
import json
import logging
import re
import ctypes
import subprocess
import time
from pathlib import Path

import AppKit as A
import Foundation as F
import objc

log = logging.getLogger("vector.mac")
PLACES = ("/Applications", "/Applications/Utilities", "/System/Applications", "/System/Applications/Utilities", str(Path.home() / "Applications"))
NICKNAMES = {"chrome": "google chrome", "settings": "system settings", "system preferences": "system settings", "word": "microsoft word", "excel": "microsoft excel",
             "powerpoint": "microsoft powerpoint", "outlook": "microsoft outlook", "teams": "microsoft teams", "files": "finder", "texts": "messages", "imessage": "messages",
             "vs code": "visual studio code", "vscode": "visual studio code", "browser": "google chrome", "acrobat": "adobe acrobat", "one note": "microsoft onenote", "zoom": "zoom.us", "whats app": "whatsapp", "onenote": "microsoft onenote"}
SITES = {"youtube": "https://www.youtube.com", "gmail": "https://mail.google.com", "google docs": "https://docs.google.com", "docs": "https://docs.google.com", "google drive": "https://drive.google.com",
         "drive": "https://drive.google.com", "google": "https://www.google.com", "github": "https://github.com", "google calendar": "https://calendar.google.com", "khan academy": "https://www.khanacademy.org",
         "claude": "https://claude.ai", "wikipedia": "https://www.wikipedia.org", "google classroom": "https://classroom.google.com", "google slides": "https://slides.google.com", "google sheets": "https://sheets.google.com"}


class Trouble(Exception):
    """Something didn't work. The message is written for you."""


def script(source: str) -> str:
    """Runs a line of AppleScript. macOS asks for permission in Vector's name, because Vector started it."""
    try:
        done = subprocess.run(["/usr/bin/osascript", "-e", source], capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired as e:
        raise Trouble("That app didn't answer.") from e
    if done.returncode:
        log.warning("AppleScript: %s", done.stderr.strip()[-160:])
        raise Trouble("macOS hasn't let me control that app yet. You can turn it on in System Settings, under Privacy and Automation." if "-1743" in done.stderr else "That app didn't do what I asked.")
    return done.stdout.rstrip("\n")


def quoted(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def apps() -> dict[str, Path]:
    found = {"finder": Path("/System/Library/CoreServices/Finder.app")}
    for place in map(Path, PLACES):
        for app in place.glob("*.app") if place.is_dir() else []:
            found.setdefault(app.stem.lower(), app)
    return found


def find_app(name: str) -> Path | None:
    wanted = re.sub(r"\b(?:the|my|app|application)\b", " ", name.lower())
    wanted = " ".join(re.sub(r"[^\w\s]", " ", wanted).split())
    wanted = NICKNAMES.get(wanted, wanted)
    have = apps()
    if wanted in have:
        return have[wanted]
    starts = [n for n in have if n.startswith(wanted + " ") or wanted.startswith(n + " ")]
    close = starts or difflib.get_close_matches(wanted, have, n=1, cutoff=.84)
    return have[close[0]] if close else None


def open_app(name: str) -> str:
    app = find_app(name)
    if not app:
        raise Trouble(f"I can't find an app called {name}.")
    subprocess.run(["/usr/bin/open", str(app)], check=False, timeout=15)
    return f"Opened {app.stem}."


def quit_app(name: str) -> str:
    app = find_app(name)
    running = [a for a in A.NSWorkspace.sharedWorkspace().runningApplications() if app and a.bundleURL() and Path(str(a.bundleURL().path())) == app]
    if not running:
        raise Trouble(f"{app.stem if app else name} isn't open.")
    running[0].terminate()  # asks the app to close, so it can still offer to save your work
    return f"Closing {app.stem}."


def chrome_accounts() -> list[dict]:
    """Your Chrome accounts: what each is called and which folder it's in. The email is only used to match "my school account"."""
    try:
        found = json.loads((Path.home() / "Library/Application Support/Google/Chrome/Local State").read_text())["profile"]["info_cache"]
        return [{"name": str(v.get("name") or folder), "folder": folder, "email": str(v.get("user_name") or "")} for folder, v in found.items()]
    except (OSError, KeyError, ValueError, AttributeError):
        return []


def find_account(said: str) -> dict:
    """The one account that fits. It never guesses between two."""
    accounts = chrome_accounts()
    words = [w for w in re.sub(r"[^\w ]", " ", said.lower()).split() if w not in ("my", "the", "account", "chrome", "profile", "google")]
    exact = [a for a in accounts if a["name"].lower() == " ".join(words)]
    match = exact or [a for a in accounts if words and all(w in f"{a['name']} {a['email']}".lower() for w in words)]
    if not match and "school" in words:
        match = [a for a in accounts if re.search(r"\.edu$|\.k12\.|student|school", a["email"].lower())]
    if len(match) != 1:
        names = ", ".join(a["name"] for a in accounts) or "none"
        raise Trouble(f"I can't tell which Chrome account you mean. You have: {names}.")
    return match[0]


def open_site(url: str, account: str = "") -> str:
    if account:
        who = find_account(account)
        subprocess.run(["/usr/bin/open", "-na", "Google Chrome", "--args", f"--profile-directory={who['folder']}", url], check=False, timeout=15)
        return f"Opened {re.sub(r'^https?://(?:www[.])?', '', url).split('/')[0]} as {who['name']}."
    A.NSWorkspace.sharedWorkspace().openURL_(F.NSURL.URLWithString_(url))
    return f"Opened {re.sub(r'^https?://(?:www[.])?', '', url).split('/')[0]}."


ME = "local.vector.assistant"
_before_me: list = []  # the app you were in before Vector's own window


def watch_front() -> None:
    """Remembers which app you were in, so "what's on my screen" means that one, even when you ask from Vector's window."""
    def switched(note) -> None:
        app = note.userInfo()[A.NSWorkspaceApplicationKey]
        if str(app.bundleIdentifier() or "") != ME:
            _before_me[:] = [app]
    A.NSWorkspace.sharedWorkspace().notificationCenter().addObserverForName_object_queue_usingBlock_(A.NSWorkspaceDidActivateApplicationNotification, None, None, switched)


def front() -> dict:
    app = A.NSWorkspace.sharedWorkspace().frontmostApplication()
    if app and str(app.bundleIdentifier() or "") == ME and _before_me and not _before_me[0].isTerminated():
        app = _before_me[0]
    return {"app": str(app.localizedName() or ""), "pid": app.processIdentifier(), "bundle": str(app.bundleIdentifier() or "")} if app else {"app": "", "pid": 0, "bundle": ""}


_power = ctypes.CDLL("/System/Library/Frameworks/IOKit.framework/IOKit")
_power.IOPSGetTimeRemainingEstimate.restype = ctypes.c_double
_power.IOPMCopyAssertionsStatus.argtypes, _power.IOPMCopyAssertionsStatus.restype = [ctypes.POINTER(ctypes.c_void_p)], ctypes.c_int
_core = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
_core.CFRelease.argtypes, _core.CFRelease.restype = [ctypes.c_void_p], None


def plugged_in() -> bool:
    return _power.IOPSGetTimeRemainingEstimate() == -2.0  # what macOS says when it isn't running on the battery


def screen_held_on() -> bool:
    """Whether an app is keeping the screen awake, the way a video, a call or a slideshow does."""
    found = ctypes.c_void_p()
    if _power.IOPMCopyAssertionsStatus(ctypes.byref(found)) != 0 or not found.value:
        return False
    try:
        held = objc.objc_object(c_void_p=found.value)
        return any(int(held.get(kind) or 0) for kind in ("PreventUserIdleDisplaySleep", "NoDisplaySleepAssertion"))
    finally:
        _core.CFRelease(found)


# Volume and looks
def volume(change: str | int) -> str:
    """A number from 0 to 100, or up, down, mute or unmute."""
    if change in ("mute", "unmute"):
        script(f"set volume output muted {'true' if change == 'mute' else 'false'}")
        return "Muted." if change == "mute" else "Sound's back on."
    now = int(script("output volume of (get volume settings)") or 50)
    level = max(0, min(100, now + {"up": 12, "down": -12}[change] if isinstance(change, str) else int(change)))
    script(f"set volume output volume {level}")
    return f"Volume's at {level} percent."


def dark_mode(on: bool) -> str:
    script(f'tell application "System Events" to tell appearance preferences to set dark mode to {str(bool(on)).lower()}')
    return "Dark mode is on." if on else "Dark mode is off."


# Music, in Spotify
def spotify_open() -> bool:
    return bool(A.NSRunningApplication.runningApplicationsWithBundleIdentifier_("com.spotify.client"))


def music(action: str) -> str:
    """play, pause, next, back or what."""
    if not spotify_open():
        if action != "play":
            raise Trouble("Spotify isn't open.")
        subprocess.run(["/usr/bin/open", "-g", "-b", "com.spotify.client"], check=False, timeout=15)
    tell = 'tell application "Spotify" to '
    if action == "what":
        playing = now_playing()
        return f"This is {playing['title']}, by {playing['by']}." if playing else "Nothing's playing."
    script(tell + {"play": "play", "pause": "pause", "next": "next track", "back": "previous track"}[action])
    return {"play": "Playing.", "pause": "Paused.", "next": "Next one.", "back": "Going back."}[action]


def play(link: str) -> str:
    """Plays one song, album, artist or playlist in Spotify."""
    m = re.search(r"(track|album|artist|playlist)[:/]([A-Za-z0-9]{10,40})", link)
    if not m:
        raise Trouble("That isn't a Spotify song, album, artist or playlist.")
    if not spotify_open():
        subprocess.run(["/usr/bin/open", "-g", "-b", "com.spotify.client"], check=False, timeout=15)
        until = time.monotonic() + 12
        while not spotify_open() and time.monotonic() < until:
            time.sleep(.4)
        time.sleep(2)
    script(f'tell application "Spotify" to play track "spotify:{m[1]}:{m[2]}"')
    return "Playing."


def now_playing() -> dict | None:
    """What's on, or None. It never opens Spotify just to look."""
    if not spotify_open():
        return None
    parts = script('tell application "Spotify" to if player state is playing then return (name of current track) & "\\n" & (artist of current track) & "\\n" & '
                   '(round ((player position) * 100000 / (duration of current track)))').split("\n")
    return {"title": parts[0], "by": parts[1], "done": min(100, int(parts[2] or 0))} if len(parts) == 3 else None
