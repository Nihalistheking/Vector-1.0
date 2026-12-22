"""Brings up what the second brain knows, just in time for a question."""
from __future__ import annotations

import re

from .find import words
from .mind import YOU, Mind
from .notes import Note

_ABOUT_ME = re.compile(r"\b(about me|who am i|know me|my life|describe me|what am i like|my interests|good at)\b", re.I)
SURE = 3.4   # below this, a match is probably a coincidence
MAYBE = 1.2  # good enough when a brain is searching on purpose


def _short(note: Note, asked: set[str], facts: int) -> str:
    """One note in a line or two, with the facts that fit the question first."""
    best = sorted(note.facts, key=lambda f: (-len(asked & set(words(f.text))), f.when), reverse=False)
    best = sorted(best[:facts], key=lambda f: f.when, reverse=True)
    said = " ".join(f"{f.text.rstrip('.')}{f' ({f.when})' if f.when else ''}." for f in best)
    near = ", ".join(list(note.links)[:5])
    return f"- {note.name}{f' ({note.branch})' if note.branch and note.branch != note.name else ''}: {note.about + ' ' if note.about else ''}{said}" + (f" Linked to {near}." if near else "") + (f" File: {note.file}" if note.file else "")


_MINE = re.compile(r"\b(i|my|me|mine|i'm|im|we|our|us)\b", re.I)


def recall(mind: Mind, asked: str, most: int = 5, room: int = 1900, sure: float = SURE) -> str:
    """The few notes a question needs, or "" if it doesn't need any."""
    if len(mind) == 0:
        return ""
    found = mind.search(asked, most * 2)
    top = max((s for _, s in found), default=0)
    chosen = [n for n, s in found if s >= sure and s >= top * .45 and n.kind != "me"][:most]
    if _ABOUT_ME.search(asked):
        you = mind.get(YOU)
        chosen = [*([you] if you and you.facts else []), *chosen][:most + 1]
        if not chosen:
            chosen = sorted((n for b in mind.branches() if (n := mind.get(b))), key=lambda n: -len(n.links))[:most]
    want, out, used = set(words(asked)), [], 0
    for n in chosen:
        line = _short(n, want, 6 if len(chosen) < 3 else 4)[:700]
        if used + len(line) > room:
            break
        out.append(line)
        used += len(line)
    if not out and (sure < SURE or _MINE.search(asked)):
        return f"(Nothing by those words. What's in it: {mind.overview()})"
    return "\n".join(out)
