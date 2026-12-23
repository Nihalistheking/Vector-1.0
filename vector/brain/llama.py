"""Runs a local model with llama.cpp. Nothing leaves this Mac."""
from __future__ import annotations

import http.client
import json
import logging
import os
import re
import secrets
import signal
import socket
import subprocess
import time
from threading import Event, Lock, Thread
from typing import Iterator

from ..core.config import ROOT, resolve
from ..core.memory import free_memory_gb
from .base import Brain, BrainError

log = logging.getLogger("vector.brain")
SERVER = ROOT / "tools/llama/llama-server"
PIDS = ROOT / "logs/llama.pids"  # one empty file per running model, named after its process


# How a model with memory = "auto" can run. "full" is quickest and "low" leaves nearly all memory to your apps.
# Measured on this Mac with Qwen4: the balanced mode takes about 3.8 GB plus its cache.
FULL, BALANCED, LOW = "full", "balanced", "low"
ORDER = [LOW, BALANCED, FULL]
SQUEEZED_GB = 1.5     # less than this left means your apps need memory back
CALM_SECONDS = 600    # after giving memory back, wait this long before taking more


def choose_mode(available_gb: float, full_gb: float) -> tuple[str, int]:
    """The quickest mode that leaves your apps about 3 GB of room, and its cache size in MiB."""
    if available_gb >= full_gb + 1:
        return FULL, 0
    if available_gb >= 10.5:
        return BALANCED, 4096
    if available_gb >= 8.5:
        return BALANCED, 2048
    return LOW, 0


class _Server:
    """One running copy of the model."""

    def __init__(self, command: list[str], label: str, mode: str, using_gb: float) -> None:
        self.label, self.mode, self.using_gb = label, mode, using_gb
        self.key = secrets.token_hex(16)
        self.users = 0
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        (ROOT / "logs").mkdir(exist_ok=True)
        with open(ROOT / "logs/llama.log", "ab") as out:
            out.write(f"\n==== {label}, {mode} mode\n".encode())
            out.flush()
            self.process = subprocess.Popen([*command, "--port", str(self.port)], stdout=out, stderr=out,
                                            stdin=subprocess.DEVNULL, env={**os.environ, "LLAMA_API_KEY": self.key})
        PIDS.mkdir(parents=True, exist_ok=True)
        (PIDS / str(self.process.pid)).touch()

    def alive(self) -> bool:
        return self.process.poll() is None

    def wait_until_ready(self) -> None:
        started = time.monotonic()
        while time.monotonic() - started < 180:
            if not self.alive():
                self.end()
                raise BrainError(f"{self.label} couldn't start. The details are in logs/llama.log.")
            if self._healthy():
                log.info("%s ready in %.1fs, %s mode", self.label, time.monotonic() - started, self.mode)
                return
            time.sleep(0.1)
        self.end()
        raise BrainError(f"{self.label} took too long to start.")

    def _healthy(self) -> bool:
        try:
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=1)
            c.request("GET", "/health")
            ok = c.getresponse().status == 200
            c.close()
            return ok
        except OSError:
            return False

    def end(self, patience: float = 5) -> None:
        if self.alive():
            self.process.terminate()
            try:
                self.process.wait(patience)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        (PIDS / str(self.process.pid)).unlink(missing_ok=True)


def _mend(answer: str) -> dict | None:
    """What can be saved of an answer that ran out of room in the middle of its last list: everything up to the last whole item."""
    for end in [m.end() for m in re.finditer(r"\}", answer)][-40:][::-1]:
        try:
            return json.loads(answer[:end] + "]}")
        except ValueError:
            continue
    return None


class LlamaBrain(Brain):
    def __init__(self, settings: dict, free_gb=free_memory_gb) -> None:
        super().__init__(settings)
        self._free_gb = free_gb
        self._server: _Server | None = None
        self._next: _Server | None = None  # a new mode warming up while the current one keeps answering
        self._up = False  # it has read its instructions and can answer straight away
        self._lock = Lock()
        self._wanted: str | None = None
        self._calm_until = 0.0
        self.auto = settings.get("memory") == "auto"
        self.full_gb = self.needs_gb
        if self.auto:
            self.needs_gb = 1.0  # it can always fall back to low mode

    @property
    def mode(self) -> str | None:
        return self._server.mode if self._server else None

    @property
    def ready(self) -> bool:
        return self._up and self._server is not None and self._server.alive()

    @property
    def slow(self) -> bool:
        return self.mode == LOW

    @property
    def using_gb(self) -> float | None:
        return self._server.using_gb if self._server and self.auto else None

    def unavailable_reason(self) -> str | None:
        if not resolve(self.settings["model"]).exists():
            return f"{self.label} hasn't finished downloading."
        return None

    def command(self, mode: str = FULL, cache: int = 0) -> list[str]:
        s = self.settings
        cmd = [str(SERVER), "-m", str(resolve(s["model"])), "--host", "127.0.0.1",
               "-c", str(s.get("context", 8192)), "--parallel", "1", "--cache-ram", "0", "--no-webui"]
        cmd += {FULL: ["-ngl", "99"], LOW: ["-ngl", "0", "--device", "none", "-t", "8"],
                BALANCED: ["-ngl", "99", "--cpu-moe", "-t", "8", "--moe-cache-mib", str(cache)]}[mode]
        if s.get("guess_ahead") and mode != LOW:
            cmd += ["--spec-type", "draft-mtp", "--spec-draft-n-max", str(s["guess_ahead"])]
        thinking = s.get("thinking", "off")
        cmd += ["--reasoning", "off"] if thinking == "off" else ["--reasoning", "on", "--reasoning-effort", thinking]
        if s.get("use_vision"):
            cmd += ["--mmproj", str(resolve(s["vision"]))]
        return cmd

    def _launch(self, mode: str, cache: int) -> _Server:
        using = {FULL: self.full_gb, BALANCED: 3.8 + cache * 1.05 / 1000, LOW: 0.3}[mode]
        return _Server(self.command(mode, cache), self.label, mode, using)

    def start(self) -> None:
        with self._lock:
            if self._server and self._server.alive():
                return
            if reason := self.unavailable_reason():
                raise BrainError(reason)
            _stop_leftovers()
            (ROOT / "logs/llama.log").unlink(missing_ok=True)
            mode, cache = choose_mode(self._free_gb(), self.full_gb) if self.auto else (FULL, 0)
            self._server = self._launch(mode, cache)
            try:
                self._server.wait_until_ready()
            except BrainError:
                self._server = None
                raise

    def abandon(self) -> None:
        for server in (self._server, self._next):  # no lock, because loading may be holding it
            if server:
                server.end(patience=1.5)

    def stop(self) -> None:
        with self._lock:
            servers, self._server, self._next, self._up = (self._server, self._next), None, None, False
        for server in servers:
            if server:
                server.end()

    def retune(self, messages: list[dict]) -> str | None:
        """Moves to a better mode if memory has changed. Returns the new mode, or None if it stayed put.

        The new copy loads and catches up on the conversation while the old one keeps answering.
        """
        current = self._server
        if not (self.auto and current and self._next is None):
            return None
        free, now = self._free_gb(), time.monotonic()
        if free < SQUEEZED_GB and current.mode != LOW:
            target, self._calm_until = (LOW, 0), now + CALM_SECONDS
        else:
            target = choose_mode(free + current.using_gb, self.full_gb)
            if ORDER.index(target[0]) <= ORDER.index(current.mode) or now < self._calm_until:
                self._wanted = None
                return None
            if self._wanted != target[0]:  # only move once the memory has stayed free for two checks
                self._wanted = target[0]
                return None
            if target[0] == FULL and current.mode == BALANCED:
                target = (LOW, 0)  # both copies wouldn't fit together, so step down first and up next time
        with self._lock:
            if self._server is not current:
                return None
            new = self._next = self._launch(*target)
        try:
            new.wait_until_ready()
            self._get_ready(new, messages)
        except BrainError:
            log.warning("Stayed in %s mode, because %s mode didn't start", current.mode, target[0])
            self._calm_until = now + CALM_SECONDS
            with self._lock:
                self._next = None
            new.end()
            return None
        with self._lock:
            if self._next is not new:  # Vector was closed or switched brains meanwhile
                stale = new
            else:
                self._server, self._next, stale = new, None, current
        patience = time.monotonic() + 120
        while stale is current and current.users and time.monotonic() < patience:
            time.sleep(0.1)
        stale.end()
        if stale is new:
            return None
        log.info("%s moved from %s to %s mode, %.1f GB was free", self.label, current.mode, new.mode, free)
        return new.mode

    def prepare(self, messages: list[dict]) -> None:
        self.start()
        self._get_ready(self._server, messages)
        self._up = True

    def _get_ready(self, server: _Server, messages: list[dict]) -> None:
        for _ in self._ask(server, messages, Event(), 1):
            pass

    def fill_in(self, messages: list[dict], shape: dict, cancel: Event, max_tokens: int = 1400) -> dict | None:
        """An answer in a fixed shape (JSON Schema), or None if it was stopped or didn't come out right."""
        answer = "".join(self.reply(messages, cancel, max_tokens=max_tokens, more={"response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": shape}}, "temperature": .1}))
        if cancel.is_set():
            return None
        try:
            found = json.loads(answer)
        except ValueError:
            found = _mend(answer)
        return found if isinstance(found, dict) else None

    def reply(self, messages: list[dict], cancel: Event, effort: str | None = None, max_tokens: int = 1024, more: dict | None = None) -> Iterator[str]:
        self.start()
        with self._lock:
            server = self._server
            if server is None:
                raise BrainError(f"{self.label} was closed.")
            server.users += 1
        try:
            yield from self._ask(server, messages, cancel, max_tokens, more)
        finally:
            with self._lock:
                server.users -= 1

    def _ask(self, server: _Server, messages: list[dict], cancel: Event, max_tokens: int, more: dict | None = None) -> Iterator[str]:
        body = json.dumps({"messages": messages, "stream": True, "max_tokens": max_tokens,
                           "temperature": self.settings.get("temperature", 0.3), "top_p": 0.9, "top_k": 20, **(more or {})})
        conn = http.client.HTTPConnection("127.0.0.1", server.port, timeout=1200 if server.mode == LOW else 120)  # its light mode reads about ten words a second before it says anything
        done = Event()
        try:
            conn.connect()
            sock = conn.sock

            def watch() -> None:
                # Closing the socket is what makes a silent, still-thinking model stop at once.
                while not done.wait(0.03):
                    if cancel.is_set():
                        try:
                            sock.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass
                        return

            Thread(target=watch, daemon=True).start()
            conn.request("POST", "/v1/chat/completions", body,
                         {"Content-Type": "application/json", "Authorization": f"Bearer {server.key}"})
            r = conn.getresponse()
            if r.status != 200:
                log.error("Brain answered %s: %s", r.status, r.read(2000))
                raise BrainError(f"{self.label} ran into a problem with that one.")
            for raw in r:
                if cancel.is_set():
                    return
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    return
                event = json.loads(data)
                if "error" in event:
                    log.error("Brain error: %s", event["error"])
                    raise BrainError(f"{self.label} ran into a problem with that one.")
                for choice in event.get("choices", []):
                    if piece := choice.get("delta", {}).get("content"):
                        yield piece
        except (OSError, http.client.HTTPException, ValueError) as e:
            if cancel.is_set():
                return
            log.exception("Lost the brain")
            raise BrainError(f"I lost contact with {self.label}. Try that again.") from e
        finally:
            done.set()
            conn.close()


def _stop_leftovers() -> None:
    """If Vector crashed earlier, its model may still be running and holding memory.

    Only models whose Vector is gone are stopped, so a second Vector never hurts the first.
    """
    for file in PIDS.glob("*") if PIDS.is_dir() else []:
        out = subprocess.run(["ps", "-p", file.name, "-o", "ppid=,command="], capture_output=True, text=True).stdout.split(None, 1)
        if len(out) == 2 and str(SERVER) in out[1]:
            if out[0] != "1":
                continue
            os.kill(int(file.name), signal.SIGTERM)
        file.unlink(missing_ok=True)
