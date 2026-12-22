"""Quiet while you sleep. Say you're going to bed, and it saves everything for the morning, except timers and reminders you set."""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta


class Night:
    def __init__(self, now: Callable[[], datetime] = datetime.now) -> None:
        self._now = now
        self.since: datetime | None = None
        self.held: list[str] = []
        self.people: list[tuple[str, str]] = []

    @property
    def quiet(self) -> bool:
        return self.since is not None

    def sleep(self) -> None:
        self.since, self.held, self.people = self._now(), [], []

    def hold(self, line: str) -> None:
        if line not in self.held:
            self.held.append(line)

    def someone(self, who: str, app: str) -> None:
        self.people.append((who, app))

    def over(self) -> bool:
        """Whether talking to Vector now means you're up: it's morning, or hours have gone by."""
        now = self._now()
        return self.quiet and (now - self.since > timedelta(hours=4) or (now.hour >= 5 and now.date() > self.since.date()) or (self.since.hour < 5 <= now.hour))

    def wake(self) -> str:
        """Ends the quiet, and says what you missed, or nothing."""
        self.since = None
        said = []
        if self.people:
            counts = Counter(who for who, _ in self.people)
            names = [f"{n} from {who}" if n > 1 else who for who, n in counts.most_common(3)]
            more = len(counts) - len(names)
            said.append(f"You had {'a message' if len(self.people) == 1 else f'{len(self.people)} messages'} overnight: {_list(names + ([f'{more} more people'] if more > 1 else ['someone else'] if more else []))}.")
        said += self.held[:3]
        self.held, self.people = [], []
        return " ".join(said)


def _list(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
