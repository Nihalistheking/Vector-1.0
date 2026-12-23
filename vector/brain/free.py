"""The best free models online, through OpenRouter. They take the really easy questions, and stand in when Claude runs out.

Free comes at a price: there are only so many a day, and whoever runs the model may keep what it's sent. So it only ever gets your question and
what you two just said. It never gets your name, your notes, your calendar, anything private, or anything Vector looked up about you.
"""
from __future__ import annotations

import http.client
import json
import logging
import socket
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from threading import Event, Thread
from urllib.parse import urlsplit

from ..core.choices import read_file, save_file
from ..core.config import DATA
from ..core.text import without
from .base import Brain, BrainError

log = logging.getLogger("vector.free")
LIST = DATA / "free_models.json"     # what's on offer, looked up once a day. Free models come and go
ANY = "openrouter/free"              # OpenRouter's own pick, for when none of ours are left
NO_KEY = "There's no key for the free models yet."


class _Next(Exception):
    """This model can't right now, so try the next one. `rest` is how many seconds to leave it alone."""
    def __init__(self, why: str, rest: float = 120) -> None:
        super().__init__(why)
        self.rest = rest


class FreeBrain(Brain):
    cloud, trusted, shows_working = True, False, True

    def __init__(self, settings: dict) -> None:
        super().__init__(settings)
        self.address = settings.get("address", "https://openrouter.ai/api/v1")
        self.wanted = {"easy": list(settings.get("quick", [])), "strong": list(settings.get("strong", []))}
        self.keep_back = int(settings.get("keep_back", 15))
        self.key: Callable[[], str] = lambda: ""   # your own, out of the Keychain (see app.py)
        self.changed: Callable[[], None] = lambda: None
        self.left: int | None = None               # free questions left today, once OpenRouter has said
        self.limit: int | None = None
        self.trouble = ""                          # why it can't be used until you do something
        self._until, self._offline_at = 0.0, -1e9  # used up until then, and when the internet was last missing
        self._tired: dict[str, float] = {}         # models that just failed, and when to try them again
        self._there: dict[str, dict] = read_file(LIST, {}).get("models", {})

    # Whether it can be used
    def unavailable_reason(self) -> str | None:
        if not self.key():
            return NO_KEY
        if self.trouble:
            return self.trouble
        if time.time() < self._until or self.left == 0:
            return "The free models are used up for today."
        if time.monotonic() - self._offline_at < 20:
            return "You're offline."
        return None

    def spare(self) -> bool:
        """Whether there's enough left today to spend one on something easy, and still have some for when Claude runs out."""
        return not self.unavailable_reason() and (self.left is None or self.left > self.keep_back)

    # Which model
    def models(self, effort: str) -> list[str]:
        """The ones to try, best first: still on offer, and not one that just failed."""
        kind = "easy" if effort == "easy" else "strong"
        there = [m for m in self.wanted[kind] if not self._there or m in self._there] or [ANY]
        return [m for m in there if self._tired.get(m, 0) < time.time()] or there[:1]

    def named(self, effort: str) -> str:
        model = self.models(effort)[0]
        known = (self._there.get(model) or {}).get("name") or model.split("/")[-1].split(":")[0].replace("-", " ").title()
        return known.split(": ")[-1].replace(" (free)", "") if model != ANY else "a free model"

    # Looking after itself
    def _get(self, path: str, key: bool = True) -> tuple[int, dict]:
        import httpx
        r = httpx.get(self.address + path, headers={"Authorization": f"Bearer {self.key()}"} if key else {}, timeout=15)
        try:
            return r.status_code, r.json()
        except ValueError:
            return r.status_code, {}

    def check(self) -> str:
        """Whether your key works, and what's left today. Empty if all is well, or what's wrong."""
        if not self.key():
            return NO_KEY
        try:
            code, said = self._get("/key")
        except Exception:
            return "I couldn't reach OpenRouter. Check your internet."
        self.trouble = "OpenRouter didn't accept your key. Put in a new one under Controls." if code in (401, 403) else ""
        today = (said.get("data") or {}).get("free_model_daily_requests") or {}
        if isinstance(today.get("remaining"), (int, float)):
            self.left, self.limit = max(0, int(today["remaining"])), int(today.get("limit") or 0) or None
            self._until = 0.0
        self.changed()
        return self.trouble or ("" if code == 200 else "OpenRouter had a problem. Try again in a moment.")

    def refresh(self) -> None:
        """Looks up which free models there are today. Needs no key, and says nothing about you."""
        try:
            code, said = self._get("/models", key=False)
        except Exception:
            return
        today = time.strftime("%Y-%m-%d")
        found = {m["id"]: {"name": m.get("name", ""), "thinks": bool((m.get("reasoning") or {}).get("mandatory"))} for m in said.get("data") or []
                 if str(m.get("id", "")).endswith(":free") and not (m.get("expiration_date") and str(m["expiration_date"])[:10] <= today)}
        if code == 200 and found:
            before, self._there = self.models("strong")[:1], found
            save_file(LIST, {"day": today, "models": found})
            if self.models("strong")[:1] != before:
                log.info("The best free model is now %s", self.named("strong"))
            self.changed()

    def watch(self) -> None:
        """Runs on its own thread for as long as Vector is open."""
        while True:
            if self.key():
                if read_file(LIST, {}).get("day") != time.strftime("%Y-%m-%d"):
                    self.refresh()
                self.check()
            time.sleep(1800)

    # Answering
    def reply(self, messages: list[dict], cancel: Event, effort: str | None = None) -> Iterator[str]:
        if reason := self.unavailable_reason():
            raise BrainError(reason)
        problem = ""
        for model in self.models(effort or "strong"):
            started = False
            try:
                for piece in without(self._ask(model, messages, cancel, 9 if effort == "easy" else 30), "think"):
                    started = started or bool(piece.strip())
                    yield piece
                if started or cancel.is_set():
                    if self.left:
                        self.left -= 1
                        self.changed()
                    return
                problem = "it said nothing"
                self._tired[model] = time.time() + 120
            except _Next as e:
                problem = str(e)
                self._tired[model] = time.time() + e.rest
                if started:
                    raise BrainError("I lost contact with the free model. Try that again.") from e
            log.warning("%s couldn't answer: %s", model, problem)
        raise BrainError("The free models are busy right now.")

    def _ask(self, model: str, messages: list[dict], cancel: Event, patience: float, plain: bool = False) -> Iterator[str]:
        thinks = (self._there.get(model) or {}).get("thinks", "glm" in model)
        body = {"model": model, "messages": messages, "stream": True, "max_tokens": 2400 if thinks else 900, "temperature": self.settings.get("temperature", .5)}
        if not plain:
            body["reasoning"] = {"effort": "low", "exclude": True} if thinks else {"enabled": False}
        at = urlsplit(self.address)
        conn = (http.client.HTTPSConnection if at.scheme == "https" else http.client.HTTPConnection)(at.netloc, timeout=60)
        done, late, began = Event(), Event(), Event()
        try:
            conn.connect()
            sock, ends = conn.sock, time.monotonic() + patience

            def watch() -> None:  # closing the line is what stops a model that's still thinking
                while not done.wait(.03):
                    if not began.is_set() and time.monotonic() > ends:
                        late.set()
                    if cancel.is_set() or late.is_set():
                        try:
                            sock.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass
                        return
            Thread(target=watch, daemon=True).start()
            conn.request("POST", f"{at.path}/chat/completions", json.dumps(body), {"Content-Type": "application/json", "Authorization": f"Bearer {self.key()}"})
            r = conn.getresponse()
            if r.status != 200:
                if r.status == 400 and not plain:  # some models won't be told how to think
                    done.set()
                    r.read()
                    yield from self._ask(model, messages, cancel, patience, plain=True)
                    return
                self._refused(r)
            for line in r:
                if cancel.is_set():
                    return
                line = line.decode("utf-8", "replace").strip()
                if not line.startswith("data:") or (data := line[5:].strip()) == "[DONE]":
                    continue  # it also sends little notes to keep the line open
                event = json.loads(data)
                if event.get("error"):
                    raise _Next(str((event["error"] or {}).get("message", "a problem"))[:120])
                for choice in event.get("choices") or []:
                    if piece := (choice.get("delta") or {}).get("content"):
                        began.set()
                        yield piece
        except (OSError, http.client.HTTPException, ValueError) as e:
            if cancel.is_set():
                return
            if late.is_set():
                raise _Next("it took too long") from e
            if isinstance(e, (socket.gaierror, ConnectionError)) and not began.is_set():
                self._offline_at = time.monotonic()
                raise BrainError("You're offline.") from e
            raise _Next(type(e).__name__) from e
        finally:
            done.set()
            conn.close()

    def _refused(self, r) -> None:
        """What each refusal means. Always raises."""
        try:
            error = json.loads(r.read(4000)).get("error") or {}
        except (ValueError, AttributeError):
            error = {}
        log.warning("OpenRouter said %s: %s", r.status, str(error.get("message", ""))[:160])
        if r.status == 401:
            self.trouble = "OpenRouter didn't accept your key. Put in a new one under Controls."
        elif r.status == 402:
            self._until = time.time() + 3600
            raise BrainError("OpenRouter says that account is out of credit.")
        elif r.status == 429 and r.getheader("X-RateLimit-Remaining") == "0" and "day" in str(error.get("message", "")).lower():
            back = float(r.getheader("X-RateLimit-Reset") or 0) / 1000
            self.left, self._until = 0, back if back > time.time() else time.time() + 3600
        if reason := self.unavailable_reason():
            self.changed()
            raise BrainError(reason)
        raise _Next(f"{r.status}", {400: 6 * 3600, 404: 6 * 3600, 429: 60, 403: 0}.get(r.status, 120))
