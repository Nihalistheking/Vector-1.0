"""Long work that carries on by itself while you do something else. As many at once as you ask for."""
from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from threading import Event, Lock, Thread

log = logging.getLogger("vector.jobs")
Work = Callable[[Callable[[str], None], Event], "str | None"]


@dataclass
class Job:
    id: int
    title: str
    steps: list[str] = field(default_factory=list)
    started: float = field(default_factory=time.time)
    cancel: Event = field(default_factory=Event)
    ended: float = 0.0
    how: str = "going"   # going, done, stopped or failed
    says: str = ""

    def for_screen(self) -> dict:
        return {"id": self.id, "title": self.title, "steps": self.steps[-6:], "started": self.started, "ended": self.ended, "how": self.how, "says": self.says}


class Jobs:
    """`changed` is told whenever something about a job changes, and `finished` once, when it's over."""
    def __init__(self, changed: Callable[[Job], None] = lambda job: None, finished: Callable[[Job], None] = lambda job: None) -> None:
        self._changed, self._finished = changed, finished
        self._lock, self._next = Lock(), 1
        self.all: list[Job] = []

    def start(self, title: str, work: Work) -> Job:
        with self._lock:
            job = Job(self._next, title)
            self._next += 1
            self.all = [*self.all[-30:], job]
        Thread(target=self._run, args=(job, work), name=f"job {job.id}", daemon=True).start()
        self._changed(job)
        return job

    def _run(self, job: Job, work: Work) -> None:
        def report(step: str) -> None:
            if step and not job.cancel.is_set() and (not job.steps or job.steps[-1] != step):
                job.steps.append(step)
                self._changed(job)
        try:
            said = work(report, job.cancel)
            job.how, job.says = ("stopped", "") if job.cancel.is_set() else ("done", said or "")
        except Exception:
            log.exception("A job failed")
            job.how, job.says = ("stopped", "") if job.cancel.is_set() else ("failed", f"I ran into a problem with {job.title[:1].lower()}{job.title[1:]}.")
        job.ended = time.time()
        self._changed(job)
        self._finished(job)

    def going(self) -> list[Job]:
        return [j for j in self.all if j.how == "going"]

    def stop(self, which: str = "") -> list[str]:
        """Stops the one whose title fits best, or all of them. Returns the titles."""
        words = set(which.lower().split())
        chosen = [j for j in self.going() if not words or words & set(j.title.lower().split())]
        for j in chosen:
            j.cancel.set()
        return [j.title for j in chosen]
