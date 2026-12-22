"""Gives a brain the notes it needs for a question, and only when the question is about them."""
from __future__ import annotations

import inspect
import re
from collections.abc import Callable

_DAY = re.compile(r"\b(today|tonight|tomorrow|this (?:week|weekend|morning|afternoon|evening)|next (?:week|\w+day)|(?:mon|tues|wednes|thurs|fri|satur|sun)day|"
                  r"calendar|schedule|agenda|plans?|busy|free|remind(?:er)?s?|events?|appointments?|what s next|up next|coming up|have (?:left|going)|day look|brief(?:ing)?|catch me up)\b", re.I)


class Facts:
    def __init__(self) -> None:
        self._sources: list[tuple[re.Pattern, str, Callable[[], str]]] = []

    def add(self, about: re.Pattern, name: str, read: Callable[..., str]) -> None:
        """`read` gives the notes. If it takes something, that's what you said."""
        takes = bool(inspect.signature(read).parameters)
        self._sources.append((about, name, read if takes else lambda _: read()))

    def __call__(self, text: str) -> str:
        said = re.sub(r"[’']", " ", text)
        notes = [f"{name}:\n{found}" for about, name, read in self._sources if about.search(said) and (found := read(text))]
        return "\n\n(Notes from this Mac, for this question only. Use what's relevant.\n" + "\n\n".join(notes) + ")" if notes else ""


ABOUT_YOUR_DAY = _DAY
ABOUT_SCHOOL = re.compile(r"\b(grades?|gpa|class(?:es)?|homework|assignments?|due|tests?|quiz(?:zes)?|exams?|scores?|points?|missing|report card|schoology|studentvue|"
                          r"chem(?:istry)?|bio(?:logy)?|physics|algebra|geometry|calc(?:ulus)?|history|english|spanish|french|briefing|brief me|(?:an?|my) [abc](?: in)?)\b", re.I)
ABOUT_THE_BRIEFING = re.compile(r"\b(?:briefing|brief me|catch me up)\b", re.I)
HOW_TO_BRIEF = ("Speak for about thirty seconds. Say what's next and when, then anything overdue or due soon, then only the emails from the last day that need them to do something. "
                "Say so if a day is clear. Finish with one useful suggestion. Leave out anything you couldn't check.")
