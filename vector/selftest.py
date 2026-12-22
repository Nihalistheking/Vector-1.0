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
from threading import Event, Thread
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

    def controls(pid: int) -> tuple[bool, str]:
        """Menus and windows, in TextEdit behind everything else."""
        from .hands import control
        control.menu("File > New", pid)
        time.sleep(1.2)
        listed = "TextEdit: " in control.windows()
        control.arrange("left half", pid)
        time.sleep(.4)
        window = screen._window(control._app(pid))
        ok, size = control.AX.AXValueGetValue(screen._get(window, "AXSize"), 2, None)
        half = A.NSScreen.mainScreen().visibleFrame().size.width / 2
        return listed and abs(size.width - half) < 40, f"Used a menu, {'saw' if listed else 'missed'} the window, and made it {round(size.width)} wide, where half the screen is {round(half)}"

    def voice() -> tuple[bool, str]:
        """Says one line out loud and listens for it with the microphone, so it's sure the sound really came out."""
        import numpy as np
        import sounddevice as sd

        from .core.registry import build
        from .voice.player import Player
        from .voice.speakers import speakers
        settings = config.load()["voice"]
        speaker = build("voice", settings)
        speaker.start()
        said, heard, now = speaker.speak("Hello. My voice is working now, and I'm talking through your MacBook."), [], speakers()
        with sd.InputStream(samplerate=16_000, channels=1, dtype="float32", callback=lambda data, *_: heard.append(data[:, 0].copy())):
            time.sleep(.6)
            before = len(heard)
            player = Player()
            busy = Event()
            Thread(target=keep_busy, args=(busy,), daemon=True).start()  # a voice that only works when nothing else is going on isn't good enough
            player.play(said)
            player.wait()
            busy.set()
            time.sleep(.5)
            player.close()
        room, talk = np.concatenate(heard[:before]), np.concatenate(heard[before:])
        want = np.interp(np.arange(0, len(said), 1.5), np.arange(len(said)), said)
        n = 2 ** int(np.ceil(np.log2(len(talk) + len(want))))
        a, b = np.fft.rfft(talk, n), np.fft.rfft(want, n)
        across = np.fft.irfft(a * np.conj(b) / (np.abs(a * b) + 1e-9), n)[:12_000]  # how well they line up, up to three quarters of a second late
        match = float(across.max() / (across.std() + 1e-12))
        louder = 20 * np.log10((np.sqrt(np.mean(talk ** 2)) + 1e-9) / (np.sqrt(np.mean(room ** 2)) + 1e-9))
        found, late = match > 9, int(across.argmax())
        loud = lambda x: np.sqrt(np.mean(x[:len(x) // 160 * 160].reshape(-1, 160) ** 2, axis=1))  # a hundredth of a second at a time
        spoken, back = loud(want), loud(talk[late:late + len(want)])
        n = min(len(spoken), len(back))
        steady = np.array([spoken[max(0, i - 1):i + 2].min() for i in range(n)]) > .05  # moments when it was clearly talking
        usual = np.median(back[:n][steady] / spoken[:n][steady]) if steady.any() else 1
        gaps = int((back[:n][steady] < .12 * usual * spoken[:n][steady]).sum())
        found = found and gaps <= steady.sum() * .01
        return found, f"{gaps} gaps in {steady.sum()} moments of speech. Said a line through {now.name} at {round(100 * (now.volume or 0))}% and {'heard it back' if found else 'did not hear it back'} (match {match:.0f}, {louder:+.0f} dB, {across.argmax() / 16:.0f} ms)"

    def at_start() -> tuple[bool, str]:
        """Whether macOS will open Vector when it starts. It only looks."""
        from .core import startup
        service = startup._service()
        return service is not None and service.status() == 1, {0: "Not switched on yet", 1: "macOS opens it when your Mac starts", 2: "Waiting for you to allow it in System Settings, under General, Login Items", 3: "macOS can't find Vector's app"}.get(service.status() if service is not None else -1, "macOS didn't offer it")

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
                     ("Menus and windows", lambda: with_app("TextEdit", "com.apple.TextEdit", controls)), ("Sees your screen", seeing), ("Reads texts", texts), ("Voice", voice), ("Opens with your Mac", at_start), ("Second brain", brain), ("Works in Finder", lambda: (bool(mac.script('tell application "Finder" to get name of startup disk')), "Finder answered"))):
        if only in ("", what):
            yield attempt(what, do)


def keep_busy(stop) -> None:
    """The kind of work that used to make the voice crackle."""
    from .mind.taste import never
    while not stop.is_set():
        never("Priya said the poster is due Friday and we should meet at five in the library with the data. " * 6)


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
