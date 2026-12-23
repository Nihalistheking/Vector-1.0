"""Free models online, with your own keys: Groq for really easy questions, and Google for when Claude runs out. Each backs up the other.

Free comes at a price. There are only so many a day, and Google may keep what it's sent, and people there may read it. So they only ever get your
question and what you two just said. Never your name, your notes, your calendar, anything private, or anything Vector looked up about you.
"""
from __future__ import annotations

import http.client
import json
import logging
import re
import socket
import time
from collections import Counter
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from threading import Event, Thread
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from ..core.text import without
from .base import Brain, BrainError

log = logging.getLogger("vector.free")
PATIENCE = {"easy": 9, "strong": 30}   # seconds until the next one gets its turn
RESTS = (60, 300, 3600)                # how long to leave one alone, each time it says it's had too many
NO_KEY = "There's no key for the free models yet."


def now_there() -> datetime:
    """The time in California, where Google's day starts over."""
    return datetime.now(ZoneInfo("America/Los_Angeles"))


def seconds(text: str | None) -> float:
    """"2h30m5.5s", "340ms" or "7" in seconds."""
    found = re.findall(r"([\d.]+)(ms|h|m|s|$)", text or "")
    return sum(float(n) * {"h": 3600, "m": 60, "s": 1, "ms": .001, "": 1}[unit] for n, unit in found)


def spoken(model: str) -> str:
    """"openai/gpt-oss-120b" the way you'd say it: "GPT OSS 120B"."""
    return " ".join(w.upper() if re.fullmatch(r"gpt|oss|\d+b", w) else w[:1].upper() + w[1:] for w in model.split("/")[-1].split("-"))


class _Next(Exception):
    """This model can't right now, so the next one tries. `rest` is how many seconds to leave it alone."""
    def __init__(self, why: str, rest: float = 120) -> None:
        super().__init__(why)
        self.rest = rest


class FreeBrain(Brain):
    cloud, trusted, shows_working = True, False, True

    def __init__(self, settings: dict) -> None:
        super().__init__(settings)
        self.lists = {"easy": list(settings["easy"]), "strong": list(settings["strong"])}   # "service:model", best first
        self.names = {k: s["name"] for k, s in settings.items() if isinstance(s, dict)}
        self.keys: dict[str, str] = {}             # your own, out of the Keychain (see app.py)
        self.trouble: dict[str, str] = {}          # why a service can't be used until you do something
        self.left: dict[str, int] = {}             # questions left today, for a service that says
        self.changed: Callable[[], None] = lambda: None
        self._there: dict[str, set[str]] = {}      # what each service offers, once it has said
        self._tired: dict[str, float] = {}         # models that can't right now, and when to try them again
        self._again: Counter = Counter()           # how many times in a row each has had too many
        self._offline_at = -1e9

    # Whether they can be used
    def resting(self, model: str) -> float:
        return max(0.0, self._tired.get(model, 0) - time.time())

    def _mine(self, kind: str) -> list[str]:
        """The ones your keys can reach, best first."""
        out = []
        for one in self.lists[kind]:
            service, model = one.split(":", 1)
            if self.keys.get(service) and service not in self.trouble and model in self._there.get(service, {model}):
                out.append(one)
        return out

    def usable(self, kind: str) -> list[str]:
        return [one for one in self._mine(kind) if not self.resting(one)]

    def unavailable_reason(self, kind: str = "strong") -> str | None:
        if not any(self.keys.values()):
            return NO_KEY
        if time.monotonic() - self._offline_at < 20:
            return "You're offline."
        if not self._mine(kind):
            return next(iter(self.trouble.values()), NO_KEY)
        return None if self.usable(kind) else "The free models are used up for now."

    def spare(self) -> bool:
        """Whether one can take something really easy."""
        return not self.unavailable_reason("easy")

    def named(self, kind: str) -> str:
        return spoken(((self.usable(kind) or self._mine(kind) or self.lists[kind])[0]).split(":", 1)[1])

    # Your keys
    def forget(self, service: str) -> None:
        for kept in (self.keys, self.trouble, self.left, self._there):
            kept.pop(service, None)

    def state(self) -> list[dict]:
        """What Controls shows. Never the keys themselves."""
        out = []
        for service, name in self.names.items():
            job = next(kind for kind in ("strong", "easy") if self.lists[kind][0].startswith(f"{service}:"))
            first = next(one for one in [*self._mine(job), *self.lists[job]] if one.startswith(f"{service}:"))
            out.append({"id": service, "name": name, "job": job, "model": spoken(first.split(":", 1)[1]), "on": bool(self.keys.get(service)), "says": self.trouble.get(service, ""), "left": self.left.get(service)})
        return out

    def _refuse(self, service: str, said: str = "") -> str:
        name = self.names[service]
        self.trouble[service] = f"{name} wants you to verify your account first, on its own site." if "verif" in said.lower() else f"{name} didn't accept your key. Put in a new one under Controls."
        self.changed()
        return self.trouble[service]

    def check(self, service: str) -> str:
        """Whether a key works, by asking what's on offer. It costs nothing. Empty if all is well, or what's wrong."""
        import httpx
        if not self.keys.get(service):
            return NO_KEY
        try:
            r = httpx.get(self.settings[service]["address"] + "/models", headers={"Authorization": f"Bearer {self.keys[service]}"}, timeout=15)
            if r.status_code in (400, 401, 403):
                return self._refuse(service, r.text)
            r.raise_for_status()
            self._there[service] = {str(m["id"]).removeprefix("models/") for m in r.json()["data"]}
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return f"I couldn't reach {self.names[service]}. Try again in a moment."
        self.trouble.pop(service, None)
        self._tired = {one: until for one, until in self._tired.items() if not one.startswith(f"{service}:")}  # a new key, or a new list, so a fresh start
        self.changed()
        return ""

    def watch(self) -> None:
        """Looks twice a day at what's on offer. Runs on its own thread for as long as Vector is open."""
        while True:
            for service in list(self.keys):
                self.check(service)
            time.sleep(12 * 3600)

    # Answering
    def reply(self, messages: list[dict], cancel: Event, effort: str | None = None) -> Iterator[str]:
        kind = "easy" if effort == "easy" else "strong"
        if reason := self.unavailable_reason(kind):
            raise BrainError(reason)
        for one in self.usable(kind):
            service, model = one.split(":", 1)
            if service in self.trouble:
                continue  # its key was just turned down
            started = False
            try:
                for piece in without(self._ask(one, messages, cancel, PATIENCE[kind]), "think"):
                    started = started or bool(piece.strip())
                    yield piece
                if started or cancel.is_set():
                    self._again.pop(one, None)
                    return
                raise _Next("it said nothing")
            except _Next as e:
                self._tired[one] = time.time() + e.rest
                log.warning("%s couldn't answer: %s", one, e)
                self.changed()
                if started:
                    raise BrainError("I lost contact with the free model. Try that again.") from e
        raise BrainError(self.trouble and self.unavailable_reason(kind) or "The free models are busy right now.")

    def _ask(self, one: str, messages: list[dict], cancel: Event, patience: float, plain: bool = False) -> Iterator[str]:
        service, model = one.split(":", 1)
        at, key = urlsplit(self.settings[service]["address"]), self.keys[service]
        body = {"model": model, "messages": messages, "stream": True}
        if not plain:
            body.update(max_tokens=2400, **self.settings[service].get("think", {}).get(model, {}))  # how little to think before answering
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
            conn.request("POST", f"{at.path}/chat/completions", json.dumps(body), {"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
            r = conn.getresponse()
            if (left := r.getheader("x-ratelimit-remaining-requests") or "").isdigit():
                self.left[service] = int(left)
                self.changed()
            if r.status == 400 and not plain:  # some won't be told how to think
                done.set()
                if "api key" in (said := r.read(4000).decode("utf-8", "replace")).lower():  # how Google turns down a key
                    raise _Next(self._refuse(service, said), 0)
                yield from self._ask(one, messages, cancel, patience, plain=True)
                return
            if r.status != 200:
                self._refused(one, r)
            for line in r:
                if cancel.is_set():
                    return
                line = line.decode("utf-8", "replace").strip()
                if not line.startswith("data:") or (data := line[5:].strip()) == "[DONE]":
                    continue
                event = json.loads(data)
                if event.get("error"):
                    raise _Next(str(event["error"])[:120])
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

    def _refused(self, one: str, r) -> None:
        """What each refusal means. Always raises."""
        service, said = one.split(":", 1)[0], r.read(4000).decode("utf-8", "replace")
        if r.status in (401, 403):
            raise _Next(self._refuse(service, said), 0)
        if r.status != 429:
            raise _Next(str(r.status), 6 * 3600 if r.status in (400, 404) else 120)
        self._again[one] += 1
        if r.getheader("x-ratelimit-remaining-requests") == "0":
            raise _Next("used up for today", seconds(r.getheader("x-ratelimit-reset-requests")) or 3600)
        if "perday" in said.lower().replace(" ", ""):
            now = now_there()
            midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
            raise _Next("used up for today", (midnight - now).total_seconds())
        raise _Next("too many at once", seconds(r.getheader("retry-after")) or RESTS[min(self._again[one], len(RESTS)) - 1])
