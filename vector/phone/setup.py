"""Setting up your phone, and what Controls shows about it. You install Tailscale and sign in. Vector does the rest."""
from __future__ import annotations

import base64
import logging
import os
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from threading import Thread

from . import link, server
from .push import Push
from .server import Doorkeeper
from .talk import Chat

log = logging.getLogger("vector.phone")


def qr(text: str) -> str:
    """A picture of the address, for your phone's camera. Drawn by macOS itself."""
    import AppKit as A
    import Quartz as Q
    made = Q.CIFilter.filterWithName_("CIQRCodeGenerator")
    made.setValue_forKey_(text.encode(), "inputMessage")
    made.setValue_forKey_("M", "inputCorrectionLevel")
    image = A.NSBitmapImageRep.alloc().initWithCIImage_(made.outputImage().imageByApplyingTransform_(Q.CGAffineTransformMakeScale(8, 8)))
    return "data:image/png;base64," + base64.b64encode(bytes(image.representationUsingType_properties_(A.NSBitmapImageFileTypePNG, {}))).decode()


class Phone:
    def __init__(self, chat: Chat, folder: Path, show: Callable[[dict], None], awake: Callable[[], bool] = lambda: True, say: Callable[[str], None] = lambda line: None) -> None:
        self.chat, self.door, self._show, self._stay_awake, self._say = chat, Doorkeeper(folder / "phones.json"), show, awake, say
        self.on, self.also = False, lambda: False  # `also` is whether something else needs the server, such as texting
        self.link: dict = {"step": "install", "url": ""}
        self.help, self.busy, self._qr = "", False, ("", "")
        self._server = self._awake = self._watching = None
        self.door.paired, self.door.changed = self._paired, self.tell
        self.push = Push(folder / "push.pem", self.door, lambda: self.link["url"])
        chat.buzz, chat.can_buzz, chat.push_key = self.push.send, lambda: self.on and self.push.on, lambda: self.push.public

    # What Controls shows
    def state(self) -> dict:
        url = self.link["url"] if self.on else ""
        if url and self._qr[0] != url:
            try:
                self._qr = (url, qr(url))
            except Exception:
                log.exception("Couldn't draw the code for the camera")
        return {"on": self.on, **self.link, "qr": self._qr[1] if url and self.link["step"] == "ready" else "", "help": self.help, "busy": self.busy, "code": self.door.code,
                "phones": [{"name": p["name"], "since": p["since"], "buzz": bool(p.get("push"))} for p in self.door.phones], "here": len(self.chat.lines), "call": bool(self.chat.call)}

    def tell(self) -> None:
        self._show(self.state())

    def _paired(self, name: str) -> None:
        self.tell()
        self._say(f"{name} is paired. You can text or call me from it now.")

    # On and off
    def start(self) -> None:
        if self.on:
            return
        self.on = True
        self.serve()
        self.look()

    def serve(self) -> None:
        """Your phone's page and Vector's own Messages helper both come in through here."""
        if not self._server:
            self._server = server.start(self.chat, self.door)
        self.keep_awake()

    def unserve(self) -> None:
        if self._server and not self.on and not self.also():
            self._server.should_exit, self._server = True, None
        self.keep_awake()

    def look(self) -> None:
        self.link = link.status()
        self.tell()

    def keep_awake(self) -> None:
        """While it's plugged in, the Mac doesn't doze off, so your phone can always reach it. The screen still sleeps."""
        want = (self.on or self.also()) and self._stay_awake()
        if want and not self._awake:
            self._awake = subprocess.Popen(["/usr/bin/caffeinate", "-s", "-w", str(os.getpid())])
        elif not want and self._awake:
            self._awake.terminate()
            self._awake = None

    def stop(self) -> None:
        """Turns it off, and takes the page away. Your phones stay paired for next time."""
        self.on = False
        self.chat.let_go()
        self.unserve()
        if link.app():
            link.off()
        self.tell()

    def close(self) -> None:
        if self._awake:
            self._awake.terminate()

    # Setting up
    def set_up(self) -> None:
        """Turns it on, then watches for you to finish each step in Tailscale."""
        self.start()
        if not (self._watching and self._watching.is_alive()):
            self._watching = Thread(target=self._watch, name="phone setup", daemon=True)
            self._watching.start()

    def _watch(self, patience: float = 1800, every: float = 2.5) -> None:
        ends = time.monotonic() + patience
        while self.on and self.link["step"] != "ready" and time.monotonic() < ends:
            time.sleep(every)
            now = link.status()
            if now != self.link and not self.busy:
                self.link = now
                self.tell()
        if self.on and self.link["step"] == "ready" and not self.door.phones:
            self.new_code()

    def connect(self) -> None:
        """The last step. Names this Mac plainly first, then carries the page to your phone."""
        if self.busy or not link.app():
            return
        self.busy, self.help = True, ""
        self.tell()
        try:
            link.rename()
            ends = time.monotonic() + 600
            while self.on and time.monotonic() < ends:
                time.sleep(1.5)
                if (now := link.status())["step"] == "ready":
                    self.link, self.help = now, ""
                    break
                wants = link.serve()
                self.link = link.status()
                if self.link["step"] == "ready":
                    self.help = ""
                    break
                if wants != self.help:
                    self.help = wants
                    self.tell()
                if not wants:
                    break  # it didn't work, and didn't say why
        finally:
            self.busy = False
        if self.link["step"] == "ready" and not self.door.phones:
            self.door.new_code()
        self.tell()

    def new_code(self) -> None:
        self.door.new_code()
        self.tell()
        Thread(target=self._expire, daemon=True).start()

    def _expire(self) -> None:
        time.sleep(self.door.GOOD_FOR + 1)
        self.tell()

    def forget(self) -> None:
        """Every phone has to be paired again."""
        self.door.forget()
        self.chat.let_go()
        self.tell()
