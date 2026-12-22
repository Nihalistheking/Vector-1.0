"""Reads what StudentVUE's web service sends back. Nothing here talks to the school: it's handed each reply already parsed as XML.

The shapes follow the Synergy PXP service. Anything missing is left blank rather than guessed.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from html import unescape

from ...hands import school
from .maths import Kind, Klass, Work, exact

_NUMBER = r"(-?[\d,]*\.?\d+)"
_SCORE = re.compile(rf"\s*{_NUMBER}\s*(?:/|out of)\s*{_NUMBER}", re.I)


def _day(text: str | None) -> str:
    found = school._day((text or "").split(" ")[0])
    return found.isoformat() if found else ""


def _class_name(title: str) -> str:
    return school._title(re.sub(r"\s*\([^)]*\)\s*$", "", title or "").strip())


def _marks(*texts: str) -> set[str]:
    """The separate things a score is marked with: "(Missing); late" -> {"missing", "late"}."""
    return {part.strip(" .!").lower() for text in texts for part in re.split(r"[;,|()\n]+", text or "") if part.strip(" .!")}


def _work(a: ET.Element, count: int) -> Work:
    said, points, note = a.get("Score", ""), a.get("Points", ""), unescape(a.get("Notes", "")).strip()
    marks = _marks(said, note)
    score = out_of = None
    if found := _SCORE.match(points) or _SCORE.match(said):
        score, out_of = exact(found[1]), exact(found[2])
    elif found := re.match(rf"\s*{_NUMBER}", points):
        out_of = exact(found[1])  # "50.0000 Points Possible"
    if _marks(said) & {"not graded", "not due"}:
        score = None
    return Work(a.get("GradebookID") or f"w{count}", unescape(a.get("Measure", "")).strip(), a.get("Type", ""), _day(a.get("DueDate") or a.get("Date")),
                score, out_of, bool(marks & {"dropped", "excused", "exempt", "not for grading"}), "missing" in marks, note)


def _mark(course: ET.Element) -> ET.Element | None:
    """The newest one with a grade in it."""
    marks = course.find("Marks")
    if marks is None or not len(marks):
        return None
    return next((m for m in reversed(list(marks)) if school._number(m.get("CalculatedScoreRaw"))), marks[-1])


def gradebook(root: ET.Element) -> dict:
    """{"period": which grading period this is, "periods": all of them, "classes": [Klass]}"""
    now = root.find("ReportingPeriod")
    periods = [{"index": int(school._number(p.get("Index")) or 0), "name": p.get("GradePeriod", ""), "start": _day(p.get("StartDate")), "end": _day(p.get("EndDate"))}
               for p in root.iter("ReportPeriod")]
    classes = []
    for c in root.iter("Course"):
        mark = _mark(c)
        work = [_work(a, i) for i, a in enumerate(mark.iter("Assignment"))] if mark is not None else []
        kinds = [Kind(k.get("Type", ""), exact(school._number(k.get("Weight")) or 0), exact(school._number(k.get("Points")) or 0), exact(school._number(k.get("PointsPossible")) or 0))
                 for k in (mark.iter("AssignmentGradeCalc") if mark is not None else ()) if k.get("Type", "").upper() != "TOTAL"]
        cls = Klass(_class_name(c.get("Title", "")), c.get("Staff", ""), c.get("Period", ""), c.get("Room", ""), kinds=kinds, work=work)
        if mark is not None:
            cls.grade, cls.letter = school._number(mark.get("CalculatedScoreRaw")) or None, mark.get("CalculatedScoreString", "")
        if cls.name:
            classes.append(filled(cls))
    return {"period": now.get("GradePeriod", "") if now is not None else "", "periods": periods, "classes": classes}


def filled(cls: Klass) -> Klass:
    """If StudentVUE gave no points for each kind of work, adds them up from the scores."""
    if not any(k.possible for k in cls.kinds):
        for w in cls.work:
            if w.counts:
                kind = next((k for k in cls.kinds if k.name.lower() == w.kind.lower()), None)
                if kind is None:
                    cls.kinds.append(kind := Kind(w.kind))
                kind.got, kind.possible = kind.got + w.score, kind.possible + w.out_of
    return cls


def from_courses(courses: list) -> list[Klass]:
    """From the classes Vector already has (hands/school.py). Those don't say what's dropped or missing."""
    out = []
    for c in courses:
        kinds = [Kind(name, exact(w), exact(p), exact(o)) for name, (w, p, o) in c.weights.items()]
        work = [Work("", w.name, w.kind, w.due.isoformat() if w.due else "", exact(w.score), exact(w.out_of)) for w in c.work]
        for i, w in enumerate(work):
            w.id = f"w{i}"
        out.append(filled(Klass(c.name, c.teacher, grade=c.grade, letter=c.letter, kinds=kinds, work=work)))
    return out


def attendance(root: ET.Element) -> dict:
    days = []
    for a in root.iter("Absence"):
        marks = [{"period": p.get("Number", ""), "course": _class_name(p.get("Course", "")), "status": p.get("Name", "")} for p in a.iter("Period") if p.get("Name")]
        days.append({"date": _day(a.get("AbsenceDate")), "reason": a.get("Reason") or a.get("Note") or "", "marks": marks})
    totals = {key: int(sum(school._number(t.get("Total")) or 0 for t in root.iterfind(f"{tag}/PeriodTotal")))
              for key, tag in (("excused", "TotalExcused"), ("tardies", "TotalTardies"), ("unexcused", "TotalUnexcused"), ("activities", "TotalActivities"))}
    return {"days": sorted(days, key=lambda d: d["date"], reverse=True), "totals": totals}


def _order(period: str):
    number = school._number(period)
    return (number is None, number or 0, period)


def schedule(root: ET.Element) -> list[dict]:
    rows = [{"period": c.get("Period", ""), "course": _class_name(c.get("CourseTitle", "")), "room": c.get("RoomName", ""), "teacher": c.get("Teacher", "")}
            for c in root.iter("ClassListing")]
    return sorted(rows, key=lambda r: _order(r["period"]))


def documents(root: ET.Element) -> list[dict]:
    out = [{"id": d.get("DocumentGU", ""), "name": d.get("DocumentComment") or d.get("DocumentFileName") or "Document", "kind": d.get("DocumentType", ""), "date": _day(d.get("DocumentDate"))}
           for d in root.iter("StudentDocumentData")]
    return sorted(out, key=lambda d: d["date"], reverse=True)
