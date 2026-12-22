"""Checks that everything really works on this Mac, using only what it opens itself.

The app runs it when you press "Check everything" under Controls. With VECTOR_SELFTEST set to a file, it runs on its own
with nothing on screen and writes the results there. Results are yes, no and counts, never what anything says.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
import traceback
from collections.abc import Callable, Iterator
from pathlib import Path


def checks(only: str = "") -> Iterator[tuple[str, bool, str]]:
    """(what, whether it works, a few words) for each thing, as it finishes. `only` runs just the one with that name."""
    import AppKit as A

    from .core import config, permissions
    from .hands import mac, safety, screen
    from .hands.day import Day
    from .hands.inbox import MESSAGES, WHATSAPP, Messages, WhatsApp

    def attempt(what: str, do: Callable[[], tuple[bool, str]]) -> tuple[str, bool, str]:
        try:
            return what, *do()
        except (mac.Trouble, OSError) as e:
            return what, False, str(e)
        except Exception as e:
            return what, False, f"{type(e).__name__}: {str(e)[:100]}"

    running = A.NSRunningApplication.runningApplicationsWithBundleIdentifier_

    def with_app(name: str, bundle: str, do: Callable[[int], tuple[bool, str]]) -> tuple[bool, str]:
        """Opens an app behind everything, tries something in it, and closes it again."""
        if running(bundle):
            return False, f"{name} was already open, so I left it alone. Close it and check again."
        subprocess.run(["/usr/bin/open", "-g", "-a", name], check=False)
        until = time.monotonic() + 12
        while time.monotonic() < until and not (running(bundle) and screen.peek(running(bundle)[0].processIdentifier()).title):
            time.sleep(.4)
        try:
            return do(running(bundle)[0].processIdentifier())
        finally:
            if running(bundle):
                running(bundle)[0].forceTerminate()  # nothing in it but the test

    def button(view, *names):
        return next((t for t in view.things.values() if t.label.lower() in names and safety.press(t.label, view.app, view.place)), None)

    def sums(pid: int) -> tuple[bool, str]:
        for names in (("7", "seven"), ("add", "+", "plus"), ("8", "eight"), ("equals", "=", "equal")):
            found = button(screen.read(pid=pid), *names)
            if found is None:
                return False, f"I couldn't find the {names[0]} button"
            screen.press(found)
            time.sleep(.2)
        return ("15" in screen.read(pid=pid).text), "7 + 8 made 15 in Calculator"

    def typing(pid: int) -> tuple[bool, str]:
        if new := button(screen.read(pid=pid), "new document"):
            screen.press(new)
            time.sleep(1.5)
        page = next((t for t in screen.read(pid=pid).things.values() if t.role == "AXTextArea"), None)
        if page is None:
            return False, "I couldn't find a page to type on"
        screen.type_into(page, "Typed by Vector.")
        time.sleep(.4)
        return "Typed by Vector." in screen.read(pid=pid).text, "Typed a line in TextEdit and read it back"

    def week() -> tuple[bool, str]:
        items = Day().refresh()
        return items is not None, f"{len(items or [])} things this week"

    def texts() -> tuple[bool, str]:
        able = []
        for source in (Messages(MESSAGES), WhatsApp(WHATSAPP)):
            try:
                source.recent(1)
                able.append(source.app)
            except Exception:
                continue
        return bool(able), " and ".join(able) or "Turn on Full Disk Access first"

    def seeing() -> tuple[bool, str]:
        return len(screen.picture(safety.BLOCKED_APPS)) > 5000, "Took a picture of the screen, then threw it away"

    def brain() -> tuple[bool, str]:
        """What the second brain can reach. It only counts: nothing is opened, and nothing is saved."""
        from .mind.sources import MacFiles, YourCalendar, YourTexts
        start = time.monotonic()
        files = sum(1 for _ in MacFiles(Path.home(), permissions.can_read_protected_files, (config.ROOT,)).pieces())
        months, talks = sum(1 for _ in YourCalendar(Day()).pieces()), sum(1 for _ in YourTexts(Messages(MESSAGES)).pieces())
        return files > 0, f"{files:,} files, {months} months of calendar and {talks:,} stretches of texts to read, found in {time.monotonic() - start:.1f} seconds"

    if not only:
        yield "Allowed", True, ", ".join(p["title"] for p in permissions.state() if p["on"])
    for what, do in (("Calendar and reminders", week), ("Presses buttons", lambda: with_app("Calculator", "com.apple.calculator", sums)), ("Types", lambda: with_app("TextEdit", "com.apple.TextEdit", typing)),
                     ("Sees your screen", seeing), ("Reads texts", texts), ("Second brain", brain), ("Works in Finder", lambda: (bool(mac.script('tell application "Finder" to get name of startup disk')), "Finder answered"))):
        if only in ("", what):
            yield attempt(what, do)


def main() -> None:
    import faulthandler
    out = Path(os.environ["VECTOR_SELFTEST"])
    faulthandler.enable(open(f"{out}.stuck", "a"))
    found = []
    try:
        for what, works, words in checks(os.environ.get("VECTOR_SELFTEST_ONLY", "")):
            found.append({"what": what, "works": works, "words": words})
            out.write_text(json.dumps(found, indent=1))
        found.append({"what": "finished"})
    except Exception:
        found.append({"stopped": traceback.format_exc()[-900:]})
    out.write_text(json.dumps(found, indent=1))
    time.sleep(15)  # so whatever started this can read the results before starting it again
