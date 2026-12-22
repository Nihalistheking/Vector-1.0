"""The page your phone opens. It only listens on this Mac itself, and Tailscale carries it to your own devices, encrypted.

A phone has to be paired once, with a code shown on the Mac. After that it holds a long random key, and only that key gets in.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import time
from pathlib import Path
from threading import Lock, Thread

from ..core.choices import read_file, save_file
from .push import clean
from .talk import Chat, event

log = logging.getLogger("vector.phone")
PORT = int(os.environ.get("VECTOR_PHONE_PORT", 8740))
HERE, WEB = Path(__file__).with_name("web"), Path(__file__).parents[1] / "hud" / "web"
FILES = {**{name: HERE for name in ("phone.js", "phone.css", "ears.js", "sw.js", "manifest.json", "icon.png")}, **{name: WEB for name in ("core.js", "cards.js", "cards.css")}}
KINDS = {".js": "text/javascript", ".css": "text/css", ".json": "application/manifest+json", ".png": "image/png"}
LOOKS = {"Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
         "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-cache", "Permissions-Policy": "camera=(), geolocation=()"}
MOST = 256_000  # the biggest thing a phone may send at once: about eight seconds of sound


class Doorkeeper:
    """Decides which phones may come in."""
    GOOD_FOR, TRIES = 600, 5

    def __init__(self, file: Path, now=time.time) -> None:
        self._file, self._now, self._lock = file, now, Lock()
        self._code, self._good_until, self._tries = "", 0.0, 0
        self.phones: list[dict] = read_file(file, [])
        self.paired, self.changed = lambda name: None, lambda: None

    @staticmethod
    def mark(key: str) -> str:
        return hashlib.sha256(key.encode()).hexdigest()

    @property
    def code(self) -> str:
        return self._code if self._now() < self._good_until and self._tries < self.TRIES else ""

    def new_code(self) -> str:
        with self._lock:
            self._code, self._good_until, self._tries = f"{secrets.randbelow(10 ** 6):06}", self._now() + self.GOOD_FOR, 0
            return self._code

    def pair(self, code: str, name: str) -> str | None:
        """The phone's key, if the code is right. After five wrong tries, or ten minutes, it takes a new code from the Mac."""
        with self._lock:
            good = self.code
            self._tries += 1
            if not good or not hmac.compare_digest(str(code).encode(), good.encode()):
                return None
            self._code, key = "", secrets.token_urlsafe(32)
            self.phones = [*self.phones, {"key": self.mark(key), "name": re.sub(r"[^\w .'’-]", "", str(name))[:40] or "Phone", "since": time.strftime("%Y-%m-%d")}][-6:]
            save_file(self._file, self.phones)
        log.info("Paired a phone")
        self.paired(self.phones[-1]["name"])
        return key

    def knows(self, key: str) -> bool:
        mark = self.mark(key)
        return bool(key) and any(hmac.compare_digest(mark, p["key"]) for p in self.phones)

    def set_push(self, who: str, sub: dict | None) -> bool:
        """Where one phone's notifications go, or None to stop them. `who` is its key's mark, as kept in the file."""
        with self._lock:
            if not any(p["key"] == who for p in self.phones):
                return False
            self.phones = [{**{k: v for k, v in p.items() if k != "push"}, **({"push": sub} if sub else {})} if p["key"] == who else p for p in self.phones]
            save_file(self._file, self.phones)
        self.changed()
        return True

    def forget(self) -> None:
        with self._lock:
            self.phones, self._code = [], ""
            save_file(self._file, [])


class Line:
    """What's on its way to one phone. Anything on the Mac can add to it, from any thread."""
    def __init__(self) -> None:
        self._loop, self._items = asyncio.get_running_loop(), asyncio.Queue()

    def put(self, item) -> None:
        try:
            self._loop.call_soon_threadsafe(self._items.put_nowait, item)
        except RuntimeError:
            pass  # Vector is closing

    async def next(self, patience: float):
        return await asyncio.wait_for(self._items.get(), patience)


def allowed_host(host: str) -> bool:
    """Only the private address, or this Mac. Anything else is a trick."""
    return bool(re.fullmatch(r"(?:[a-z0-9-]+\.)+ts\.net(?::443)?|(?:127\.0\.0\.1|localhost)(?::\d+)?", host.lower()))


async def body(request) -> bytes:
    """What the phone sent, given up on the moment it's too big."""
    got = b""
    async for piece in request.stream():
        got += piece
        if len(got) > MOST:
            raise OverflowError
    return got


def build(chat: Chat, door: Doorkeeper, still_here: float = 15):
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
            try:
                return await do(request)
            except OverflowError:
                return Response("Too big", 413)
            except (ValueError, AttributeError, KeyError, TypeError):
                return Response("That made no sense", 400)
        return go

    async def page(request):
        return Response((HERE / "phone.html").read_bytes(), media_type="text/html", headers=LOOKS)

    async def file(request):
        name = request.path_params["name"]
        return Response((FILES[name] / name).read_bytes(), media_type=KINDS[Path(name).suffix], headers=LOOKS) if name in FILES else Response("Not here", 404)

    async def pair(request):
        given = json.loads(await body(request))
        await asyncio.sleep(.4)  # so guessing is slow
        key = door.pair(str(given.get("code", ""))[:12], str(given.get("name", "")))
        return JSONResponse({"key": key}) if key else Response("That code didn't work", 403)

    async def events(request):
        line, key = Line(), request.headers["authorization"].removeprefix("Bearer ")

        async def flow():
            yield b": " + b" " * 2048 + b"\n\n"  # Safari holds back the first little bit of a page until there's enough of it
            chat.connect(line)
            try:
                while door.knows(key):
                    try:
                        got = await line.next(still_here)
                    except asyncio.TimeoutError:
                        chat.check()
                        yield b": still here\n\n"
                        continue
                    if got is None:
                        return
                    yield event(*got)
            finally:
                chat.leave(line)
        return StreamingResponse(flow(), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no", "X-Content-Type-Options": "nosniff"})

    async def do(request):
        given = json.loads(await body(request))
        what = given.get("do")
        if what == "say":
            await asyncio.to_thread(chat.say, str(given.get("text", "")))
        elif what == "answer":
            chat.answer(given.get("yes") is True)
        elif what == "press":
            chat.press(str(given.get("id")), str(given.get("what")), given.get("value"))
        elif what == "got":
            chat.seen(int(given.get("n") or 0))
        elif what == "push":
            sub = clean(given.get("sub"))
            if given.get("sub") and not sub:
                return Response("That isn't somewhere I can send to", 400)
            door.set_push(door.mark(request.headers["authorization"].removeprefix("Bearer ")), sub)
            if sub and given.get("first"):
                chat.buzz("Notifications are on. I'll let you know here when something's ready.")
        elif what in ("stop", "start_call", "end_call"):
            await asyncio.to_thread(getattr(chat, what))
        return JSONResponse({})

    async def hear(request):
        sound = await body(request)
        if call := chat.call:
            await asyncio.to_thread(call.feed, sound, request.query_params.get("over") == "1")
        return Response(status_code=204)

    return Starlette(routes=[Route("/", guarded(page, True)), Route("/pair", guarded(pair, True), methods=["POST"]), Route("/events", guarded(events)), Route("/do", guarded(do), methods=["POST"]),
                             Route("/hear", guarded(hear), methods=["POST"]), Route("/{name}", guarded(file, True))])


def start(chat: Chat, door: Doorkeeper, port: int = PORT):
    import uvicorn
    server = uvicorn.Server(uvicorn.Config(build(chat, door), host="127.0.0.1", port=port, log_level="warning", access_log=False, server_header=False, timeout_graceful_shutdown=1))

    def run() -> None:
        try:
            server.run()
        except SystemExit:
            log.error("Something else on this Mac is using the phone page's place, %s", port)
    Thread(target=run, name="phone page", daemon=True).start()
    return server
