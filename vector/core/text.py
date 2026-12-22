"""Splits a streaming answer into sentences and makes them speakable."""
from __future__ import annotations

import re

_SHORT = {"mr", "mrs", "ms", "dr", "prof", "st", "vs", "etc", "e.g", "i.e", "approx", "no", "fig"}
_PAUSE = re.compile(r"[,;:—–](?=\s)")
_END = re.compile(r"[.!?…]+[\"'”’)]*(?=\s)|\n+")


class Sentences:
    """Feed it pieces of text and it hands back whole sentences.

    With quick_start, a long first sentence is handed over at its first natural pause, so speech starts sooner.
    """

    def __init__(self, min_chars: int = 12, quick_start: bool = False) -> None:
        self._text = ""
        self._min = min_chars
        self._quick = quick_start

    def feed(self, piece: str) -> list[str]:
        self._text += piece
        out, start, pos = [], 0, 0
        while m := _END.search(self._text, pos):
            pos = m.end()
            chunk = self._text[start:pos]
            words = chunk.rstrip(".\"'”’) \n").split()
            last = words[-1].lstrip("(\"'“‘") if words else ""
            initial = len(last) == 1 and last.isupper() and last != "I"  # J. Smith, but not "two x."
            abbreviation = m.group().startswith(".") and (last.lower() in _SHORT or initial)
            numbered = m.group() == "." and re.fullmatch(r"\s*\d+", chunk[:-1] or "")
            if "\n" not in m.group() and (abbreviation or numbered or len(chunk.strip()) < self._min):
                continue
            if chunk.strip():
                out.append(chunk.strip())
            start = pos
        self._text = self._text[start:]
        if out:
            self._quick = False
        elif self._quick:
            for m in _PAUSE.finditer(self._text):
                if m.end() >= 24:
                    out.append(self._text[:m.end()].strip())
                    self._text = self._text[m.end():]
                    self._quick = False
                    break
        return out

    def rest(self) -> str:
        text, self._text = self._text.strip(), ""
        return text


def without(pieces, name: str, opened=lambda: None, got=lambda inside: None):
    """Passes an answer through, minus anything between <name> and </name>. `got` is given what was inside each one."""
    text, inside, held = "", False, []
    for piece in pieces:
        text += piece
        while True:
            tag = f"</{name}>" if inside else f"<{name}>"
            before, found, after = text.partition(tag)
            if not found:
                break
            if inside:
                got("".join(held) + before)
                held = []
            else:
                if before:
                    yield before
                opened()
            text, inside = after, not inside
        # Hold back an ending that could be the start of a tag.
        keep = next((n for n in range(min(len(tag) - 1, len(text)), 0, -1) if tag.startswith(text[-n:])), 0)
        ready, text = text[:len(text) - keep], text[len(text) - keep:]
        if ready:
            if inside:
                held.append(ready)
            else:
                yield ready
    if text and not inside:
        yield text


def without_working(pieces, started=lambda: None):
    """Passes an answer through, minus the notes a brain made while working it out."""
    return without(pieces, "work", started)


def strip_working(text: str) -> str:
    return re.sub(r"<(work|card)>.*?(</\1>|$)", "", text, flags=re.S).strip()


def without_cards(text: str) -> str:
    """What was said, without the cards Claude put on screen."""
    return re.sub(r"<card>.*?(</card>|$)", "", text, flags=re.S).strip()


def speakable(text: str) -> str:
    """Removes formatting that would sound odd out loud."""
    text = re.sub(r"```.*?(```|$)", " ", text, flags=re.S)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"https?://(?:www\.)?([^\s/]+)\S*", r"\1", text)
    text = re.sub(r"^\s*(#{1,6}|[-*•]|>)\s+", "", text, flags=re.M)
    text = re.sub(r"[*_`#|~]+", "", text)
    text = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]", "", text)
    return re.sub(r"\s+", " ", text).strip()
