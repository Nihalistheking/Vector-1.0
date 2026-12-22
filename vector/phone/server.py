"""The page your phone opens. It only listens on this Mac itself, and Tailscale carries it to your own devices, encrypted.

A phone has to be paired once, with a code shown on the Mac. After that it holds a long random key, and only that key gets in.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import re
import secrets
import time
from pathlib import Path
from queue import Empty
from threading import Lock, Thread

from ..core.choices import read_file, save_file
from .talk import PhoneTalk, event

log = logging.getLogger("vector.phone")
PORT = 8740
HERE, WEB = Path(__file__).with_name("web"), Path(__file__).parents[1] / "hud" / "web"
FILES = {"phone.js": HERE, "phone.css": HERE, "manifest.json": HERE, "core.js": WEB, "popups.js": WEB, "popups.css": WEB}
KINDS = {".js": "text/javascript", ".css": "text/css", ".json": "application/manifest+json"}
LOOKS = {"Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; media-src blob:; worker-src blob:; script-src 'self' blob:; frame-ancestors 'none'", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-cache"}


class Doorkeeper:
    """Decides which phones may come in."""
    def __init__(self, file: Path, now=time.time) -> None:
        self._file, self._now, self._lock = file, now, Lock()
        self._code, self._good_until, self._tries = "", 0.0, 0

    @staticmethod
    def _mark(key: str) -> str:
        return hashlib.sha256(key.encode()).hexdigest()

    @property
    def phones(self) -> list[dict]:
        return read_file(self._file, [])

    def new_code(self) -> str:
        with self._lock:
            self._code, self._good_until, self._tries = f"{secrets.randbelow(10 ** 6):06}", self._now() + 600, 0
            return self._code

    def pair(self, code: str, name: str) -> str | None:
        """The phone's key, if the code is right. Five wrong tries, or ten minutes, and it needs a new code from the Mac."""
        with self._lock:
            self._tries += 1
            if not self._code or self._tries > 5 or self._now() > self._good_until or not hmac.compare_digest(str(code).encode(), self._code.encode()):
                return None
            self._code = ""
            key = secrets.token_urlsafe(32)
            save_file(self._file, [*self.phones, {"key": self._mark(key), "name": re.sub(r"[^\w .'’-]", "", str(name))[:40] or "Phone", "since": time.strftime("%Y-%m-%d")}])
            return key

    def knows(self, key: str) -> bool:
        mark = self._mark(key)
        return bool(key) and any(hmac.compare_digest(mark, p["key"]) for p in self.phones)

    def forget(self) -> None:
        save_file(self._file, [])


def allowed_host(host: str) -> bool:
    """Only the private address, or this Mac. Anything else is a trick."""
    return bool(re.fullmatch(r"(?:[a-z0-9-]+\.)+ts\.net(?::443)?|(?:127\.0\.0\.1|localhost)(?::\d+)?", host.lower()))


def build(talk: PhoneTalk, door: Doorkeeper, icon: bytes = b""):
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse, Response, StreamingResponse
    from starlette.routing import Route

    def guarded(do, open_to_all: bool = False):
        async def go(request):
            host, came_from = request.headers.get("host", ""), request.headers.get("origin", "")
            if not allowed_host(host) or (came_from and came_from.split("://")[-1] != host):
                return Response("No", 403)
            if not open_to_all and not door.knows(request.headers.get("authorization", "").removeprefix("Bearer ")):
                return Response("Pair this phone first", 401)
            return await do(request)
        return go

    async def page(request):
        return Response((HERE / "phone.html").read_bytes(), media_type="text/html", headers=LOOKS)

    async def file(request):
        name = request.path_params["name"]
        if name == "icon.png":
            return Response(icon, media_type="image/png")
        return Response((FILES[name] / name).read_bytes(), media_type=KINDS[Path(name).suffix], headers=LOOKS) if name in FILES else Response("Not here", 404)

    async def pair(request):
        given = await request.json()
        await asyncio.sleep(.4)  # so guessing is slow
        key = door.pair(given.get("code", ""), given.get("name", ""))
        return JSONResponse({"key": key}) if key else Response("That code didn't work", 403)

    async def events(request):
        line = talk.connect()

        async def flow():
            quiet = 0
            while talk.line is line:
                try:
                    got = line.get_nowait()
                except Empty:
                    await asyncio.sleep(.02)
                    quiet += 1
                    if quiet % 750 == 0:
                        yield b": still here\n\n"
                    continue
                quiet = 0
                if got is None:
                    return
                yield event(*got)
        return StreamingResponse(flow(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    async def do(request):
        given = await request.json()
        what = given.get("do")
        if what == "say":
            talk.say(str(given.get("text", "")))
        elif what == "answer":
            talk.answer(given.get("yes") is True)
        elif what in ("stop", "start_call", "end_call"):
            await asyncio.to_thread(getattr(talk, what))
        return JSONResponse({})

    async def hear(request):
        sound = await request.body()
        if talk.call and len(sound) < 200_000:
            await asyncio.to_thread(talk.call.feed, sound)
        return Response(status_code=204)

    return Starlette(routes=[Route("/", guarded(page, True)), Route("/pair", guarded(pair, True), methods=["POST"]), Route("/events", guarded(events)), Route("/do", guarded(do), methods=["POST"]), Route("/hear", guarded(hear), methods=["POST"]), Route("/{name}", guarded(file, True))])


def start(talk: PhoneTalk, door: Doorkeeper, icon: bytes = b"", port: int = PORT):
    import uvicorn
    server = uvicorn.Server(uvicorn.Config(build(talk, door, icon), host="127.0.0.1", port=port, log_level="warning", access_log=False, server_header=False))
    Thread(target=server.run, name="phone page", daemon=True).start()
    return server
