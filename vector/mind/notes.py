"""One Markdown file per note, linked with [[double brackets]], in data/brain.

Any notes app that reads Markdown can open the folder. Change a file there and Vector picks it up.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

KINDS = ("me", "branch", "topic", "person", "class", "project", "note", "event", "file", "page", "talk")
_BAD = re.compile(r'[\\/:*?"<>|#^\[\]\x00-\x1f]+')


def tidy_name(name: str) -> str:
    """A name that works as a file name everywhere, and as a link."""
    name = " ".join(_BAD.sub(" ", str(name)).split()).strip(" .")
    return (name[:77] + "…" if len(name) > 78 else name) or "Untitled"


def key(name: str) -> str:
    return " ".join(re.sub(r"[^\w ]", " ", tidy_name(name).lower()).split())


@dataclass
class Fact:
    text: str
    when: str = ""       # the day it's from, like 2026-12-22
    source: str = "said"  # said, mac, texts, mail, calendar, school, web or drive


@dataclass
class Note:
    name: str
    kind: str = "note"
    branch: str = ""
    about: str = ""
    facts: list[Fact] = field(default_factory=list)
    links: dict[str, str] = field(default_factory=dict)  # name: how they're connected
    also: list[str] = field(default_factory=list)         # other names for it
    made: str = ""
    seen: str = ""                                        # when it last came up
    file: str = ""                                        # the file or page it's about
    about_from: str = ""                                  # where the line at the top came from, like a fact's source

    def text(self) -> str:
        head = [f"kind: {self.kind}", f"branch: {self.branch}", f"made: {self.made}", f"seen: {self.seen}"]
        head += [f"also: {', '.join(self.also)}"] * bool(self.also) + [f"file: {self.file}"] * bool(self.file) + [f"about from: {self.about_from}"] * bool(self.about_from and self.about)
        parts = ["---\n" + "\n".join(head) + "\n---", f"# {self.name}"]
        parts += [self.about] * bool(self.about)
        if self.facts:
            parts.append("## What I know\n\n" + "\n".join(f"- {f.text} ({f.when or 'some day'}, {f.source})" for f in self.facts))
        if self.links:
            parts.append("## Linked\n\n" + "\n".join(f"- [[{n}]]{f', {how}' if how else ''}" for n, how in self.links.items()))
        return "\n\n".join(parts) + "\n"


_FACT = re.compile(r"^- (.*?)(?: \((\d{4}-\d{2}-\d{2}|some day), (\w+)\))?$")
_LINK = re.compile(r"^- \[\[([^\]|]+)(?:\|[^\]]*)?\]\](?:, (.*))?$")


def parse(text: str, name: str) -> Note:
    """Reads a note back, including ones you've changed by hand."""
    note, body = Note(name), text
    if text.startswith("---\n") and "\n---" in text[4:]:
        head, body = text[4:].split("\n---", 1)
        for line in head.splitlines():
            k, _, v = line.partition(":")
            k, v = k.strip(), v.strip().strip('"')
            if k in ("kind", "branch", "made", "seen", "file"):
                setattr(note, k, v)
            elif k == "about from":
                note.about_from = v
            elif k == "also":
                note.also = [a.strip() for a in v.strip("[]").split(",") if a.strip()]
    if note.kind not in KINDS:
        note.kind = "note"
    part, about = "about", []
    for line in body.splitlines():
        line = line.rstrip()
        if line.startswith("# "):
            continue
        if line.startswith("## "):
            part = {"what i know": "facts", "linked": "links"}.get(line[3:].strip().lower(), "about")
        elif part == "links" and (m := _LINK.match(line)):
            note.links[tidy_name(m[1])] = m[2] or ""
        elif part == "facts" and line.startswith("- "):
            m = _FACT.match(line)
            note.facts.append(Fact(m[1].strip(), "" if m[2] in (None, "some day") else m[2], m[3] or "said"))
        elif line.strip() and part == "about":
            about.append(line.strip())
    note.about = " ".join(about)
    return note


class Shelf:
    """The folder of notes. Everything is written whole or not at all, and only you can read it."""
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        os.chmod(folder, 0o700)

    def path(self, note: Note) -> Path:
        return self.folder / f"{note.name}.md" if note.kind == "me" else self.folder / (tidy_name(note.branch) if note.branch else "Loose ends") / f"{note.name}.md"

    def write(self, note: Note, was: Path | None = None) -> Path:
        p = self.path(note)
        p.parent.mkdir(parents=True, exist_ok=True)
        fresh = p.with_name(f".{p.name}.new")
        fresh.write_text(note.text())
        os.chmod(fresh, 0o600)
        fresh.replace(p)
        if was and was != p and was.exists():
            was.unlink()  # it moved to another branch
        return p

    def stamps(self) -> dict[Path, float]:
        """Every note's file and when it last changed, without opening any."""
        found, folders = {}, [str(self.folder)]
        while folders:
            try:
                inside = list(os.scandir(folders.pop()))
            except OSError:
                continue
            for e in inside:
                if e.name.startswith("."):
                    continue
                if e.is_dir(follow_symlinks=False):
                    folders.append(e.path)
                elif e.name.endswith(".md"):
                    found[Path(e.path)] = e.stat().st_mtime
        return found


def today() -> str:
    return date.today().isoformat()
