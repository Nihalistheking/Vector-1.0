"""What Vector remembers about you: one fact per line, in data/memory.md. You can open and edit it like any note."""
from __future__ import annotations

import os
import re
from pathlib import Path

TITLE = "# What Vector remembers\n\nOne fact per line. Change or remove anything you like.\n\n"


class Notebook:
    def __init__(self, path: Path, most: int = 120) -> None:
        self._path, self._most = path, most

    def facts(self) -> list[str]:
        try:
            lines = self._path.read_text().splitlines()
        except OSError:
            return []
        return [line[2:].strip() for line in lines if line.startswith("- ") and line[2:].strip()]

    def _save(self, facts: list[str]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fresh = self._path.with_suffix(".new")
        fresh.write_text(TITLE + "".join(f"- {f}\n" for f in facts))
        os.chmod(fresh, 0o600)
        fresh.replace(self._path)

    def make(self) -> None:
        """So there's something to open, even before it remembers anything."""
        if not self._path.exists():
            self._save([])

    def add(self, fact: str) -> str:
        fact = " ".join(fact.split()).strip(" -")[:240]
        facts = self.facts()
        if fact and _plain(fact) not in map(_plain, facts):
            self._save([*facts, fact[:1].upper() + fact[1:]][-self._most:])
        return f"Remembered: {fact}"

    def forget(self, about: str) -> list[str]:
        """Drops every fact that has all of these words in it."""
        words = set(_plain(about).split()) - {"that", "i", "my", "me", "the", "a", "about", "am", "is", "to"}
        facts = self.facts()
        gone = [f for f in facts if words and words <= set(_plain(f).split())]
        if gone:
            self._save([f for f in facts if f not in gone])
        return gone

    def for_brain(self) -> str:
        facts = self.facts()
        return "What you remember about the user (use it naturally, and don't recite it):\n" + "\n".join(f"- {f}" for f in facts) if facts else ""


def _plain(text: str) -> str:
    return " ".join(re.sub(r"[^\w ]", " ", text.lower()).split())
