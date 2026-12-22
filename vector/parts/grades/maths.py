"""Exact grade maths. web/parts/grades.js does the same sums for the screen, so change both together.

A grade is points out of points. If a class weights its kinds of work, each kind with a weight above zero and something scored
counts for its share. If it weights nothing, every point counts the same. It matches hands/school.py, with one difference:
a kind weighted zero never counts in a class that weights its work.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace
from fractions import Fraction

TEST_WORDS = re.compile(r"test|exam|summative|assess", re.I)


def exact(x) -> Fraction | None:
    """92.5 stays 92.5: numbers are read as they're written, not as the nearest binary fraction."""
    if x is None or isinstance(x, Fraction):
        return x
    try:
        return Fraction(str(x).replace(",", "").strip())
    except (ValueError, ZeroDivisionError):
        return None


@dataclass
class Work:
    id: str
    name: str
    kind: str = ""
    date: str = ""                    # 2026-12-01, or ""
    score: Fraction | None = None     # None until it's graded
    out_of: Fraction | None = None
    dropped: bool = False             # dropped, excused or not for grading
    missing: bool = False             # only what StudentVUE itself marks as missing
    note: str = ""

    @property
    def counts(self) -> bool:
        return not self.dropped and self.score is not None and self.out_of is not None

    @property
    def percent(self) -> Fraction | None:
        return 100 * self.score / self.out_of if self.score is not None and self.out_of else None


@dataclass
class Kind:
    name: str
    weight: Fraction = Fraction(0)
    got: Fraction = Fraction(0)
    possible: Fraction = Fraction(0)


@dataclass
class Klass:
    name: str
    teacher: str = ""
    period: str = ""
    room: str = ""
    grade: float | None = None        # what StudentVUE says, which is the real one
    letter: str = ""
    kinds: list[Kind] = field(default_factory=list)
    work: list[Work] = field(default_factory=list)


def weighted(kinds: list[Kind]) -> bool:
    return any(k.weight > 0 for k in kinds)


def grade(kinds: list[Kind], by_weight: bool | None = None) -> Fraction | None:
    """The percent, exactly. None if nothing that counts has been scored."""
    if weighted(kinds) if by_weight is None else by_weight:
        counted = [k for k in kinds if k.weight > 0 and k.possible > 0]
        total = sum(k.weight for k in counted)
        return 100 * sum(k.weight * k.got / k.possible for k in counted) / total if total else None
    possible = sum(k.possible for k in kinds)
    return 100 * sum(k.got for k in kinds) / possible if possible else None


def _kind(kinds: list[Kind], name: str) -> Kind:
    for k in kinds:
        if k.name.lower() == name.lower():
            return k
    kinds.append(Kind(name))
    return kinds[-1]


def _count(kinds: list[Kind], w: Work, way: int) -> None:
    if w.counts:
        k = _kind(kinds, w.kind)
        k.got, k.possible = k.got + way * w.score, k.possible + way * w.out_of


def apply(cls: Klass, changes: list[dict]) -> tuple[list[Kind], list[Work]]:
    """The class as it would be, with your changes made one after another. The real one isn't touched.

    A change is {"op": "edit", "id", "score", "out_of"}, {"op": "add", "id", "name", "kind", "score", "out_of"},
    {"op": "delete", "id"} or {"op": "weight", "kind", "weight"}.
    """
    kinds, work = [replace(k) for k in cls.kinds], [replace(w) for w in cls.work]
    for change in changes:
        op = change.get("op")
        if op == "weight":
            if (weight := exact(change.get("weight"))) is not None and weight >= 0:
                _kind(kinds, change.get("kind", "")).weight = weight
            continue
        at = next((i for i, w in enumerate(work) if w.id == str(change.get("id"))), None)
        if op == "add":
            new = Work(str(change.get("id") or f"new{len(work)}"), change.get("name") or "New score", change.get("kind", ""), "",
                       exact(change.get("score")), exact(change.get("out_of", 100)))
            work.append(new)
            _count(kinds, new, 1)
        elif at is None:
            continue
        elif op == "delete":
            _count(kinds, work.pop(at), -1)
        elif op == "edit":
            old = work[at]
            new = replace(old, **{key: exact(change[key]) for key in ("score", "out_of") if key in change})
            new.dropped = old.dropped and "score" not in change  # typing a score in means "what if this counted"
            _count(kinds, old, -1)
            _count(kinds, new, 1)
            work[at] = new
    return kinds, work


def changed(cls: Klass, changes: list[dict]) -> Fraction | None:
    """The grade with your changes."""
    return grade(apply(cls, changes)[0], weighted(cls.kinds))


def usual_kind(kinds: list[Kind], by_weight: bool) -> str:
    """Which kind of work a "test" is."""
    if not by_weight:
        return next((k.name for k in kinds if TEST_WORDS.search(k.name)), "")
    real = [k for k in kinds if k.weight > 0]
    named = [k for k in real if TEST_WORDS.search(k.name)]
    return (named[0] if named else max(real, key=lambda k: k.weight)).name if real else ""


def line(kinds: list[Kind], by_weight: bool, kind: str, points) -> tuple[Fraction, Fraction] | None:
    """With one more piece of work worth `points`: (the grade if it scores zero, how much each point adds)."""
    points = exact(points)
    if not points or points <= 0 or not any(k.possible for k in kinds):
        return None

    def with_score(score: Fraction) -> Fraction | None:
        trial = [replace(k) for k in kinds]
        _count(trial, Work("", "", kind, score=score, out_of=points), 1)
        return grade(trial, by_weight)

    start, full = with_score(Fraction(0)), with_score(points)
    return None if start is None else (start, (full - start) / points)


def need(cls: Klass, goal, points=100, kind: str = "", changes: list[dict] | tuple = ()) -> dict | None:
    """The lowest score on the next piece of work that reaches the goal.

    {"points": whole points, "percent": whole percent, "kind"}. Zero or less means any score does it, and above the
    point value means one score can't. None if that kind of work doesn't move the grade.
    """
    kinds, by_weight = apply(cls, list(changes))[0], weighted(cls.kinds)
    kind = next((k.name for k in kinds if k.name.lower() == kind.lower()), kind) if kind else usual_kind(kinds, by_weight)
    found = line(kinds, by_weight, kind, points)
    if found is None or not found[1]:
        return None
    exactly = (exact(goal) - found[0]) / found[1]
    return {"points": math.ceil(exactly), "percent": math.ceil(100 * exactly / exact(points)), "kind": kind}
