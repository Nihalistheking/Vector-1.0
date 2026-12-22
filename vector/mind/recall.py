"""Brings up what the second brain knows, just in time for a question."""
from __future__ import annotations

import re
from dataclasses import replace

from .find import Finder, alike, words
from .mind import YOU, Mind
from .notes import Fact, Note

_ABOUT_ME = re.compile(r"\b(about me|who am i|know me|my life|describe me|what am i like|my (?:interests|goals?|dreams?|hobbies|favou?rites?|strengths|personality)|good at|want to (?:be|do)|do i (?:like|love|enjoy|hate|want))\b", re.I)
_ORDER = re.compile(r"\b(?:tell|give|show|write|draw|make|get|help|teach|read|play|sing|explain to|remind|let|wake|find) me\b", re.I)  # "tell me a joke" isn't about you
SURE = 3.4   # below this, a match is probably a coincidence
MAYBE = 1.2  # good enough when a brain is searching on purpose


def _short(note: Note, asked: set[str], facts: int) -> str:
    """One note in a line or two, with the facts that fit the question first."""
    newest: list[Fact] = []
    for f in sorted(note.facts, key=lambda f: f.when, reverse=True):
        if len(newest) < 60 and not any(alike(f.text, g.text, .75) for g in newest):  # the same thing in other words is only said once
            newest.append(f)
    best = sorted(newest, key=lambda f: -len(asked & set(words(f.text))))[:facts]
    said = " ".join(f"{f.text.rstrip('.')}{f' (noted {f.when})' if f.when else ''}." for f in sorted(best, key=lambda f: f.when, reverse=True))
    near = ", ".join(list(note.links)[:5])
    return f"- {note.name}{f' ({note.branch})' if note.branch and note.branch != note.name else ''}: {note.about + ' ' if note.about else ''}{said}" + (f" Linked to {near}." if near else "") + (f" File: {note.file}" if note.file else "")


def personal(asked: str) -> bool:
    return bool(_MINE.search(_ORDER.sub("", asked)))


def _about_you(you: Note | None, asked: str) -> Note | None:
    """That note holds all sorts, so it's searched one fact at a time, and only the ones that fit are brought up."""
    if not you or not you.facts:
        return None
    if _ABOUT_ME.search(asked):
        return you
    each = Finder()
    for i, f in enumerate(you.facts):
        each.put(str(i), [(f.text, 1)])
    bar = 1.4 if personal(asked) else SURE  # a question about yourself needs less to match
    fits = [you.facts[int(i)] for i, s in each.search(asked, 5) if s >= bar]
    return replace(you, facts=fits, about="", links={}) if fits else None


_MINE = re.compile(r"\b(i|my|me|mine|i'm|im|we|our|us)\b", re.I)


def recall(mind: Mind, asked: str, most: int = 5, room: int = 1900, sure: float = SURE, leave: tuple[str, ...] = ()) -> str:
    """The few notes a question needs, or "" if it doesn't need any. Nothing learned from the places in `leave` is included."""
    if len(mind) == 0 and not mind.get(YOU).facts:
        return ""
    mine = personal(asked)
    found = mind.search(asked, most * 2, strict=not mine and sure >= SURE)
    top = max((s for _, s in found), default=0)
    chosen = [n for n, s in found if s >= sure and s >= top * .45 and n.kind != "me"][:most]
    if you := _about_you(mind.get(YOU), asked):
        chosen = [you, *chosen][:most + 1]
    if _ABOUT_ME.search(asked) and not chosen:
        chosen = sorted((n for b in mind.branches() if (n := mind.get(b))), key=lambda n: -len(n.links))[:most]
    chosen = [kept for n in chosen if (kept := mind.without(n, leave))]
    want, out, used = set(words(asked)), [], 0
    for n in chosen:
        line = _short(n, want, 6 if len(chosen) < 3 else 4)[:700]
        if used + len(line) > room:
            break
        out.append(line)
        used += len(line)
    if not out and (sure < SURE or mine):
        return f"(Nothing by those words. What's in it: {mind.overview(leave=leave)})"
    return "\n".join(out)
