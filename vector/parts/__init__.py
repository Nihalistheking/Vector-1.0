"""Vector's big features, each in a folder of its own: grades, study, work (assignments) and people (style and messages).

A part never reaches into app.py. It subclasses `Part`, and uses the `Host` it's given for everything outside its folder.
app.py loads every folder here that has a `part` in it. If one is broken, it's left out and everything else still works.

    vector/parts/study/__init__.py        part = Study          <- a subclass of Part
    vector/hud/web/parts/study.js, .css   how its screen looks  <- see README.md in this folder
    tests/test_study.py                   uses tests/fake_host.py, never real data
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from threading import Event

from ..core.choices import read_file, save_file

log = logging.getLogger("vector.parts")


class Part:
    """One feature. Override what you need; everything has a harmless default."""
    name = ""          # the folder's name, and its screen's name
    rule = ""          # a short paragraph for Claude's instructions: what this can do and when to use its tools
    about = None       # a compiled pattern. When what you said matches, notes() is added to the question

    def __init__(self, host: Host) -> None:
        self.host = host

    def start(self) -> None:
        """Vector is open and ready. Start anything that runs on its own with host.every or host.background."""

    def tools(self) -> list:
        """What Claude can do with this, as vector.hands.toolbox.Tool. Anything that sends, submits, buys or deletes must judge() as ASK or NEVER."""
        return []

    def answer(self, text: str) -> str | None:
        """Said at once, without a brain, for clear commands such as "quiz me on chapter 9". None if it isn't one of yours. Must return within 0.2 seconds."""
        return None

    def wants(self, text: str) -> bool:
        """True if what was just said is for you, although the answer takes thought, such as a reply to your quiz question. Then reply() is called."""
        return False

    def reply(self, text: str) -> str:
        """Said out loud. It may take a few seconds. "Thinking" shows on screen meanwhile."""
        return ""

    def notes(self, text: str, cloud: bool) -> str:
        """Facts a brain needs for a question that matched `about`. `cloud` is True when Claude will see them."""
        return ""

    def cards(self, text: str) -> list[dict]:
        """Pop-ups that fit what was just said (see vector/hud/cards.py for what a card is)."""
        return []

    def told(self, what: str, value) -> None:
        """Something was pressed on its screen or on one of its pop-ups. On the main thread, so hand slow work to a thread."""

    def data(self) -> dict | None:
        """Everything its screen shows, as plain JSON. None if there's nothing yet. Send changes later with host.show()."""
        return None


class Host:
    """What a part can use. All of it can be called from any thread."""
    def __init__(self, name: str, data: Path) -> None:
        self.name, self.data = name, data / name
        self.log = logging.getLogger(f"vector.{name}")
        self.mind = self.day = self.inbox = self.browser = self.choices = self.timers = None  # Vector's own (see vector/mind, vector/hands)

    def now(self) -> datetime:
        return datetime.now()

    @property
    def courses(self) -> list:
        """StudentVUE classes with their scores (hands/school.py Course), or an empty list."""
        return []

    @property
    def assignments(self) -> list:
        """What's due on Schoology's calendar (hands/school.py Work), or an empty list."""
        return []

    # The part's own files, in data/<name>
    def save(self, name: str, what) -> None:
        save_file(self.data / f"{name}.json", what)

    def load(self, name: str, otherwise=None):
        return read_file(self.data / f"{name}.json", otherwise)

    # Telling the user
    def say(self, line: str) -> None:
        """Out loud, in the next gap. It never talks over a conversation."""

    def show(self, data: dict | None) -> None:
        """Sends new data to this part's screen."""

    def pop(self, card: dict) -> None:
        """A pop-up over whatever they're doing. A button on it comes back through told()."""

    def drop(self, id: str) -> None:
        """Takes one away."""

    def ask(self, text: str, detail: str = "") -> bool:
        """A yes-or-no question, on screen and out loud. Waits for the answer; no answer is a no. Never call it on the main thread."""
        return False

    def open(self, target: str) -> None:
        """Opens a file, a folder or an https page on their screen."""

    # Thinking
    def claude(self, task: str, system: str = "", effort: str = "medium", model: str = "", shape: dict | None = None, web: bool = False, google: tuple[str, ...] = (),
               pictures: tuple[bytes, ...] = (), report: Callable[[str], None] | None = None, cancel: Event | None = None, limit: float = 600) -> str | dict | None:
        """One job for Claude, apart from the conversation. Returns its text, or a dictionary if you give a JSON Schema as `shape`. None if it couldn't.

        `web` lets it search and read pages. `google` names what else it may use, such as "docs", "drive" or "gmail_read". `model` "haiku" or "sonnet" costs less.
        Whatever goes in `task` is sent to Claude, so never put a password in it, and check choices before including texts."""
        return None

    def qwen(self, messages: list[dict], shape: dict, cancel: Event | None = None) -> dict | None:
        """The brain on this Mac, for private or simple things. Slow (about a minute), so only in the background."""
        return None

    def limit_left(self) -> float | None:
        """How much of the Claude limit is left, in percent. None if it isn't known."""
        return None

    # Running on its own
    def every(self, seconds: float, do: Callable[[], None]) -> None:
        """Runs `do` again and again on a thread of its own. An error in it is logged and doesn't stop it."""

    def background(self, title: str, job: Callable[[Callable[[str], None], Event], str | None]) -> None:
        """A long job the user can see and stop. `job(report, cancel)` tells `report` each step, looks at `cancel` often, and returns what to say when it's done."""
