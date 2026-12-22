"""Your letter scale and GPA. web/parts/grades.js has the same table, so change both together."""
from __future__ import annotations

import math
import re
from fractions import Fraction

# (lowest percent, letter, points)
SCALE = [(Fraction(low), letter, Fraction(points)) for low, letter, points in (
    ("92.5", "A", "4"), ("89.5", "A-", "3.7"), ("86.5", "B+", "3.3"), ("82.5", "B", "3"), ("79.5", "B-", "2.7"), ("76.5", "C+", "2.3"),
    ("72.5", "C", "2"), ("69.5", "C-", "1.7"), ("66.5", "D+", "1.3"), ("62.5", "D", "1"), ("59.5", "D-", "0.7"))]
BONUS = {"ap": Fraction(1), "honors": Fraction(1, 2), "regular": Fraction(0)}


def _row(grade) -> tuple[Fraction, str, Fraction]:
    grade = grade if isinstance(grade, Fraction) else Fraction(str(grade))
    return next((row for row in SCALE if grade >= row[0]), (Fraction(0), "F", Fraction(0)))


def letter(grade) -> str:
    return _row(grade)[1]


def points(grade) -> Fraction:
    return _row(grade)[2]


def _fixed(x: Fraction, places: int) -> str:
    """Rounded half up, with no binary rounding surprises."""
    whole = math.floor(x * 10 ** places + Fraction(1, 2))
    return f"{whole / 10 ** places:.{places}f}"


def shown(grade) -> str:
    """One decimal, unless rounding would make it look like a better letter than it is."""
    grade = grade if isinstance(grade, Fraction) else Fraction(str(grade))
    rounded = _fixed(grade, 1)
    return rounded if letter(rounded) == letter(grade) else f"{math.floor(grade * 100) / 100:.2f}"


def level_of(name: str) -> str:
    """A guess from the class's name. You can change it."""
    if re.search(r"\bAP\b", name):
        return "ap"
    return "honors" if re.search(r"\b(?:honors|honor|hon|hnrs)\b|\sH(?:\s*$|\s+\d)", name, re.I) else "regular"


def setting(name: str, choices: dict) -> tuple[str, bool]:
    mine = choices.get(name) or {}
    level = mine.get("level")
    return level if level in BONUS else level_of(name), mine.get("count", True) is not False


def gpa(classes: list[tuple[str, object]], choices: dict) -> dict | None:
    """Every class with a grade counts the same. AP adds 1 and Honors 0.5, except to an F."""
    weighted, plain = [], []
    for name, grade in classes:
        level, counted = setting(name, choices)
        if grade is None or not counted:
            continue
        base = points(grade)
        plain.append(base)
        weighted.append(base + (BONUS[level] if base else 0))
    if not plain:
        return None
    return {"weighted": _fixed(sum(weighted) / len(plain), 2), "unweighted": _fixed(sum(plain) / len(plain), 2), "counted": len(plain)}
