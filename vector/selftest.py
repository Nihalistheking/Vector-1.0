"""Checks what only works with Vector's own permissions, without opening its window. Results are yes, no and counts, never what anything says.

Only runs when VECTOR_SELFTEST holds the path of a file to write the results to.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
import traceback
from pathlib import Path


def run() -> None:
    import AppKit as A

    from .core import permissions
    from .hands import mac, safety, screen
    from .hands.day import Day
    from .hands.inbox import MESSAGES, WHATSAPP, Messages, Names, WhatsApp

    found: dict = {}

    def check(name: str, do) -> None:
        try:
            found[name] = do()
        except Exception as e:
            found[name] = f"{type(e).__name__}: {str(e)[:140]}"
        Path(os.environ["VECTOR_SELFTEST"]).write_text(json.dumps(found, indent=1))  # as it goes, so a check that hangs shows itself

    check("permissions", lambda: {p["title"]: p["on"] for p in permissions.state()})
    check("may work in", lambda: {name: permissions.may_control(bundle) for bundle, name in permissions.APPS.items()})
    check("finder answers", lambda: bool(mac.script('tell application "Finder" to get name of startup disk')))
    check("chrome windows", lambda: int(mac.script('tell application "Google Chrome" to count windows')) if A.NSRunningApplication.runningApplicationsWithBundleIdentifier_("com.google.Chrome") else "not open")
    check("volume", lambda: 0 <= int(mac.script("output volume of (get volume settings)")) <= 100)
    check("your week", lambda: len(Day().refresh() or []))
    check("contacts", lambda: len(Names()._read()))
    for source in (Messages(MESSAGES), WhatsApp(WHATSAPP)):
        check(f"{source.app} readable", lambda source=source: len(source.recent(3)))

    def with_app(name: str, bundle: str, do):
        """Opens an app behind everything, tries something in it, and closes it again if it wasn't open before."""
        running = A.NSRunningApplication.runningApplicationsWithBundleIdentifier_
        was_open = bool(running(bundle))
        if was_open:
            return "left alone, because it was already open"
        subprocess.run(["/usr/bin/open", "-g", "-a", name], check=False)
        until = time.monotonic() + 12
        while time.monotonic() < until and not (running(bundle) and screen.peek(running(bundle)[0].processIdentifier()).title):
            time.sleep(.5)
        try:
            return do(running(bundle)[0].processIdentifier())
        finally:
            running(bundle)[0].forceTerminate()  # nothing in it but the test

    def pressable(view, *names):
        return next((t for t in view.things.values() if t.label.lower() in names and safety.press(t.label, view.app, view.place)), None)

    def sums(pid: int) -> dict:
        for names in (("7", "seven"), ("add", "+", "plus"), ("8", "eight"), ("equals", "=", "equal")):
            button = pressable(screen.read(pid=pid), *names)
            if button is None:
                return {"found": False, "looking for": names[0], "labels": [t.label for t in screen.read(pid=pid).things.values()][:30]}
            screen.press(button)
            time.sleep(.2)
        return {"7 + 8 is 15": "15" in screen.read(pid=pid).text}

    def typing(pid: int) -> dict:
        new = pressable(screen.read(pid=pid), "new document")
        if new:
            screen.press(new)
            time.sleep(1.5)
        view = screen.read(pid=pid)
        page = next((t for t in view.things.values() if t.role == "AXTextArea"), None)
        if page is None:
            return {"pressed New Document": bool(new), "found the page": False}
        screen.type_into(page, "Typed by Vector.")
        time.sleep(.4)
        return {"pressed New Document": bool(new), "typed and read it back": "Typed by Vector." in screen.read(pid=pid).text}

    check("Calculator", lambda: with_app("Calculator", "com.apple.calculator", sums))
    check("TextEdit", lambda: with_app("TextEdit", "com.apple.TextEdit", typing))
    check("a picture of the screen", lambda: f"{len(screen.picture(safety.BLOCKED_APPS)) // 1000} KB")
    found["finished"] = True
    Path(os.environ["VECTOR_SELFTEST"]).write_text(json.dumps(found, indent=1))
    time.sleep(15)  # so whatever started this can read the results before starting it again


def main() -> None:
    import faulthandler
    notes = open(os.environ["VECTOR_SELFTEST"] + ".stuck", "a")
    faulthandler.enable(notes)
    faulthandler.dump_traceback_later(25, file=notes)
    try:
        run()
    except Exception:
        Path(os.environ["VECTOR_SELFTEST"]).write_text(json.dumps({"stopped": traceback.format_exc()[-900:]}))
