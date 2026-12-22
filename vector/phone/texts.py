"""Vector's own contact in Messages, so you can text it like anyone else.

Messages allows one account for each Mac user, and yours is taken. So Vector has a Mac user of its own, signed in to Messages with its own Apple account.
A small helper there (launcher/texts) hands over new texts and sends the answers. Only your number counts, and you prove it's yours by texting a code.
"""
from __future__ import annotations

import base64
import logging
import os
import re
import subprocess
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path
from threading import Lock

from ..core.choices import read_file, save_file
from ..core.config import ROOT
from .server import Code
from .setup import Phone

log = logging.getLogger("vector.phone")
HELPER, SHARED = "Vector Texts.app", Path("/Users/Shared")
MAC_USER = Path("/Users/vector")


def who(handle: str) -> str:
    """One way of writing each number or address."""
    return handle.strip().lower() if "@" in handle else re.sub(r"[^+0-9]", "", handle)


def written(text: str) -> str:
    """Without the marks that only look right on a web page."""
    text = re.sub(r"```\w*\n?|`", "", text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r"\1: \2", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"^\s*#{1,6}\s+", "", text, flags=re.M)
    return re.sub(r"^\s*[-*]\s+", "• ", text, flags=re.M).strip()


def bubbles(text: str, most: int = 3, longest: int = 1600) -> list[str]:
    """How a person would send it: a new message for each paragraph, but never a pile of them."""
    parts = [p.strip() for p in re.split(r"\n\s*\n", written(text)) if p.strip()]
    if len(parts) > most:
        parts = [*parts[:most - 1], "\n\n".join(parts[most - 1:])]
    out = []
    for part in parts:
        while len(part) > longest:
            cut = max(part.rfind("\n", 0, longest), part.rfind(". ", 0, longest) + 1, longest // 2)
            out.append(part[:cut].strip())
            part = part[cut:].strip()
        out.append(part)
    return out


class Texts:
    GONE = 45           # seconds without a word from the helper before it counts as gone
    OLD = 6 * 3600      # an answer that couldn't be sent for this long isn't worth sending

    def __init__(self, chat, phone: Phone, folder: Path, show: Callable[[dict], None], say: Callable[[str], None] = lambda line: None) -> None:
        self.chat, self.phone, self._folder, self._show, self._say = chat, phone, folder, show, say
        self._file = folder / "texts.json"
        self.mine: list[str] = read_file(self._file, {}).get("mine", [])
        self.on, self.ready, self._asked, self._was = False, False, -1e9, None
        self.hello = Code()  # what you text it once, so it knows your number
        self._out: deque = deque(maxlen=60)
        self._lock, self._last = Lock(), 0
        self._to = self.mine[-1] if self.mine else ""
        self._until = 0.0   # codes renew by themselves until then, so they don't run out in the middle of setting up
        chat.text, chat.texts, phone.also = self.send, self, lambda: self.on
        phone.door.joined = self.tell

    # On and off
    def start(self) -> None:
        self.on = True
        self.phone.serve()
        self.tell()

    def set_up(self) -> None:
        self.install()
        self.start()
        self._until = time.monotonic() + 2 * 3600
        if not self.here:
            self.phone.door.new_code()
        self.new_hello()

    def new_hello(self) -> None:
        if not self.phone.door.code and not self.here:
            self.phone.door.new_code()
        if not self.hello.now or self.mine:
            self.hello.new()
        self.tell()

    def stop(self) -> None:
        """Vector stops answering texts. The helper and its Mac user stay as they are."""
        self.on = False
        self.phone.unserve()
        self.tell()

    def install(self) -> Path:
        """Puts the helper where every user on this Mac can open it."""
        built, there = self._folder / "helper.noindex" / HELPER, SHARED / HELPER  # that folder's name keeps it out of Spotlight, so you don't open it by mistake
        if not built.exists():
            subprocess.run([str(ROOT / "launcher/texts/build.sh"), str(built)], check=True, capture_output=True, timeout=120)
        if not there.exists():
            subprocess.run(["/usr/bin/ditto", str(built), str(there)], check=True, capture_output=True, timeout=60)
        return there

    @property
    def here(self) -> bool:
        return time.monotonic() - self._asked < self.GONE

    def state(self) -> dict:
        return {"on": self.on, "here": self.here, "ready": self.ready, "mine": self.mine, "user": MAC_USER.exists(), "code": "" if self.here else self.phone.door.code, "hello": self.hello.now}

    def tell(self) -> None:
        self._was = (self.here, self.ready)
        self._show(self.state())

    def tick(self) -> None:
        """Every so often, so Controls notices when the helper comes or goes."""
        if self.on and not self.mine and time.monotonic() < self._until and not (self.hello.now and (self.here or self.phone.door.code)):
            self.new_hello()
        if self.on and self._was != (self.here, self.ready):
            self.tell()

    # To you
    def send(self, text: str) -> bool:
        """Texts you. False if the helper isn't running, though it still goes out if it's back soon."""
        if not self.on or not self._to:
            return False
        with self._lock:
            for part in bubbles(text):
                self._last = max(self._last + 1, int(time.time() * 1000))  # keeps going up, even after Vector restarts
                self._out.append({"id": self._last, "to": self._to, "text": part, "at": time.time()})
        return self.here

    # The helper asks this over and over. `after` is the last one it sent
    def waiting(self, after: int, ready: bool) -> list[dict]:
        self._asked, self.ready = time.monotonic(), ready
        with self._lock:
            while self._out and (self._out[0]["id"] <= after or time.time() - self._out[0]["at"] > self.OLD):
                self._out.popleft()
            return [{k: x[k] for k in ("id", "to", "text")} for x in self._out]

    def _keep(self, files: list[dict]) -> list[str]:
        """Photos and documents you texted, kept here for two days so Vector can look at them."""
        folder, out = self._folder / "texted", []
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.iterdir():
            if time.time() - old.stat().st_mtime > 2 * 86400:
                old.unlink()
        for f in files:
            name = re.sub(r"[^\w .-]", "", Path(str(f["name"])).name).lstrip(".")[-80:] or "file"
            path = folder / f"{time.time_ns()}-{name}"
            with open(os.open(path, os.O_WRONLY | os.O_CREAT, 0o600), "wb") as out_file:
                out_file.write(base64.b64decode(f["data"]))
            out.append(str(path))
        return out

    def got(self, handle: str, text: str, files: list[dict] = (), other: int = 0) -> None:
        """A text to Vector's address, from anyone. Strangers get no answer, and nothing they say goes any further."""
        handle = who(handle)
        if handle in self.mine:
            self._to = handle
            if text or files:
                pictures = all(str(f["name"]).lower().endswith(".jpg") for f in files)
                self.chat.say(text or ("Here's a picture. Take a look." if pictures else "Here's a file. Take a look."), "messages", files=self._keep(files))
            elif other:
                self.send("I can't open that kind of thing here yet. Photos, PDFs and documents work.")
        elif self.hello.fits(re.sub(r"\D", "", text)):
            self.mine = [*self.mine, handle]
            save_file(self._file, {"mine": self.mine})
            self._to = handle
            log.info("Linked a number for texting")
            self.send("Got it, that's you. Text me anything you'd ask at your Mac.")
            self.tell()
            self._say("Your number is linked. You can text me now.")
        else:
            log.info("A text came from a number that isn't yours, so it was ignored")

    def forget(self) -> None:
        """No number counts until you text a new code."""
        self.mine, self._to = [], ""
        save_file(self._file, {"mine": []})
        self._out.clear()
        self.tell()
