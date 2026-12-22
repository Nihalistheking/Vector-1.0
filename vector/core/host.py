"""What each part really gets when Vector is running. See vector/parts for what each of these does."""
from __future__ import annotations

import importlib
import logging
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from threading import Event, Thread

import AppKit as A
import Foundation as F
from PyObjCTools import AppHelper

from ..parts import Host, Part
from . import config

log = logging.getLogger("vector.parts")


class LiveHost(Host):
    def __init__(self, name: str, app) -> None:
        super().__init__(name, config.DATA)
        self._app = app
        self.mind, self.day, self.inbox, self.timers, self.choices, self.browser = app.mind, app.day, app.inbox, app.timers, app.choices, app.hands.browser

    courses = property(lambda self: self._app.courses or [])
    assignments = property(lambda self: self._app.assignments or [])

    def say(self, line: str) -> None:
        self._app.speak(line)

    def show(self, data: dict | None) -> None:
        AppHelper.callAfter(self._app.hud.hear, "part", {"name": self.name, "data": data})

    def pop(self, card: dict) -> None:
        if card.get("kind") == "message":
            self.drop(f"from:{card.get('who')}")  # this one has replies on it, so it takes the plain one's place
        AppHelper.callAfter(self._app.hud.pop, {**card, "part": self.name})  # so its buttons come back to this part

    def drop(self, id: str) -> None:
        AppHelper.callAfter(self._app.hud.drop, id)

    def send(self, **what) -> str | bool:
        return self._app.links.send(**what)

    def limit_back(self) -> datetime | None:
        cloud = self._app.brains.cloud
        tight = cloud.tightest() if cloud else None
        resets = [w.get("resetsAt") or 0 for w in (cloud.limits or {}).values() if tight and w.get("utilization") and round(100 - 100 * w["utilization"]) <= tight["left"] + 1] if cloud else []
        return datetime.fromtimestamp(max(resets)) if resets and max(resets) > time.time() else None

    def ask(self, text: str, detail: str = "") -> bool:
        return self._app.approvals.ask(text, detail)

    def open(self, target: str) -> None:
        def go() -> None:
            if str(target).startswith("https://"):
                A.NSWorkspace.sharedWorkspace().openURL_(F.NSURL.URLWithString_(target))
            else:
                self._app.hands.now("open_file", path=str(target))
        Thread(target=go, daemon=True).start()

    def claude(self, task: str, **more) -> str | dict | None:
        cloud = self._app.brains.cloud
        return cloud.job(task, **more) if cloud and cloud.signed_in and not cloud.unavailable_reason() else None

    def qwen(self, messages: list[dict], shape: dict, cancel: Event | None = None) -> dict | None:
        brain = self._app.brains.brain
        return None if brain.cloud or not brain.ready else self._app.askLocal(messages, shape, cancel or Event())

    def limit_left(self) -> float | None:
        cloud = self._app.brains.cloud
        tight = cloud.tightest() if cloud else None
        return tight and tight["left"]

    def every(self, seconds: float, do: Callable[[], None]) -> None:
        def go() -> None:
            while True:
                try:
                    do()
                except Exception:
                    log.exception("%s hit a problem", self.name)
                time.sleep(seconds)
        Thread(target=go, name=self.name, daemon=True).start()

    def background(self, title: str, job) -> None:
        self._app.jobs.start(title, job)


def load(app) -> tuple[dict[str, Part], list[str]]:
    """Every part there is. A broken one is left out and named, and stops nothing else."""
    found, broken = {}, []
    for folder in sorted((Path(__file__).parents[1] / "parts").iterdir()):
        if not (folder / "__init__.py").exists():
            continue
        try:
            kind = getattr(importlib.import_module(f"vector.parts.{folder.name}"), "part", None)
            if kind:
                found[folder.name] = kind(LiveHost(folder.name, app))
        except Exception:
            log.exception("The %s part couldn't load", folder.name)
            broken.append(folder.name)
    return found, broken
