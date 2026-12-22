"""A stand-in for Vector, for testing parts. Nothing is spoken, sent or looked up, and there's no real data in it."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from threading import Event

from vector.mind.mind import Mind
from vector.parts import Host


class FakeHost(Host):
    def __init__(self, folder: Path, name: str = "test", now: datetime = datetime(2026, 12, 22, 16, 0), courses=(), assignments=(), answers=(), yes: bool = True) -> None:
        super().__init__(name, folder)
        self.clock, self._courses, self._assignments, self.yes, self.left = now, list(courses), list(assignments), yes, 80.0
        self.answers = list(answers)  # what claude() and qwen() give back, in order. Each can also be a function of the task
        self.said, self.shown, self.cards, self.gone, self.questions, self.opened, self.tasks, self.jobs, self.regular = [], [], [], [], [], [], [], [], []
        self.mind = Mind(folder / "brain")

    now = lambda self: self.clock
    courses, assignments = property(lambda self: self._courses), property(lambda self: self._assignments)
    say = lambda self, line: self.said.append(line)
    show = lambda self, data: self.shown.append(data)
    pop = lambda self, card: self.cards.append(card)
    drop = lambda self, id: self.gone.append(id)
    open = lambda self, target: self.opened.append(target)
    limit_left = lambda self: self.left
    every = lambda self, seconds, do: self.regular.append((seconds, do))

    def ask(self, text, detail=""):
        self.questions.append((text, detail))
        return self.yes

    def _next(self, task):
        answer = self.answers.pop(0) if self.answers else None
        return answer(task) if callable(answer) else answer

    def claude(self, task, **more):
        self.tasks.append((task, more))
        return self._next(task)

    def qwen(self, messages, shape, cancel=None):
        self.tasks.append((messages[-1]["content"], {"qwen": True}))
        return self._next(messages[-1]["content"])

    def background(self, title, job):
        """Runs at once, so a test can look at what it did."""
        steps: list[str] = []
        self.jobs.append((title, steps, job(steps.append, Event())))
