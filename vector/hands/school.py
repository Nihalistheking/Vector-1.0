"""Your grades from StudentVUE and due dates from Schoology. It only reads. It can't hand anything in."""
from __future__ import annotations

import logging
import re
import ssl
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from html import escape, unescape
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

log = logging.getLogger("vector.school")
LIMIT = 20_000_000


class SchoolTrouble(Exception):
    """The message is written for you."""


class WrongLogin(SchoolTrouble):
    """Never tried again until you change it, so you can't get locked out."""


@dataclass
class Work:
    name: str
    kind: str = ""
    due: date | None = None
    score: float | None = None
    out_of: float | None = None

    @property
    def percent(self) -> float | None:
        return round(100 * self.score / self.out_of, 1) if self.score is not None and self.out_of else None


@dataclass
class Course:
    name: str
    grade: float | None = None
    letter: str = ""
    teacher: str = ""
    weights: dict[str, tuple[float, float, float]] = field(default_factory=dict)  # kind: (weight, points, out of)
    work: list[Work] = field(default_factory=list)


# Talking to the school, over a secure connection to the address you typed and nowhere else
class _SameHost(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlparse(newurl).netloc != urlparse(req.full_url).netloc or not newurl.startswith("https://"):
            raise SchoolTrouble("The school's site sent me somewhere else, so I stopped.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fetch(url: str, body: bytes | None = None, headers: dict | None = None, context: ssl.SSLContext | None = None) -> str:
    if not url.startswith("https://"):
        raise SchoolTrouble("That address isn't secure, so I won't use it.")
    opener = urllib.request.build_opener(_SameHost, urllib.request.HTTPSHandler(context=context))
    try:
        with opener.open(urllib.request.Request(url, body, {"User-Agent": "Vector", **(headers or {})}), timeout=25) as r:
            return r.read(LIMIT).decode("utf-8", "replace")
    except SchoolTrouble:
        raise
    except Exception as e:
        log.warning("Couldn't reach the school's site: %s", type(e).__name__)
        raise SchoolTrouble("I couldn't reach your school's site just now.") from e


def tidy_address(typed: str) -> str:
    """"studentvue.myschool.org/PXP2_Login.aspx" -> "https://studentvue.myschool.org\""""
    typed = typed.strip()
    found = urlparse(typed if "://" in typed else f"https://{typed}")
    host = found.hostname or ""
    if not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,}", host):
        raise SchoolTrouble("That doesn't look like a web address.")
    return f"https://{host}"


class StudentVue:
    """Asks for your gradebook the same way the StudentVUE phone app does."""
    def __init__(self, address: str, user: str, password: str, fetch=_fetch) -> None:
        self._url, self._user, self._password, self._get = f"{tidy_address(address)}/Service/PXPCommunication.asmx", user, password, fetch

    def _ask(self, method: str, wants: str = "") -> ET.Element:
        body = ('<?xml version="1.0" encoding="utf-8"?><soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body>'
                f'<ProcessWebServiceRequest xmlns="http://edupoint.com/webservices/"><userID>{escape(self._user)}</userID><password>{escape(self._password)}</password>'
                f'<skipLoginLog>0</skipLoginLog><parent>0</parent><webServiceHandleName>PXPWebServices</webServiceHandleName><methodName>{method}</methodName>'
                f'<paramStr>{escape(f"<Parms><ChildIntID>0</ChildIntID>{wants}</Parms>")}</paramStr></ProcessWebServiceRequest></soap:Body></soap:Envelope>')
        raw = self._get(self._url, body.encode(), {"Content-Type": "text/xml; charset=utf-8", "SOAPAction": "http://edupoint.com/webservices/ProcessWebServiceRequest"})
        found = re.search(r"<ProcessWebServiceRequestResult[^>]*>(.*?)</ProcessWebServiceRequestResult>", raw, re.S)
        if not found:
            raise SchoolTrouble("StudentVUE sent back something I don't understand.")
        root = _xml(unescape(found[1]))
        if root.tag == "RT_ERROR":
            said = root.get("ERROR_MESSAGE", "")
            if re.search(r"invalid|incorrect|password|user", said, re.I):
                raise WrongLogin("StudentVUE didn't accept that login. I won't try it again until you change it.")
            raise SchoolTrouble("StudentVUE couldn't answer just now.")
        return root

    def courses(self) -> list[Course]:
        return read_gradebook(self._ask("Gradebook"))


def _xml(text: str) -> ET.Element:
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise SchoolTrouble("StudentVUE sent back something I don't trust.")
    try:
        return ET.fromstring(text.strip())
    except ET.ParseError as e:
        raise SchoolTrouble("StudentVUE sent back something I don't understand.") from e


def _number(text: str | None) -> float | None:
    m = re.search(r"-?\d[\d,]*\.?\d*|-?\.\d+", text or "")
    return float(m[0].replace(",", "")) if m else None


def _day(text: str | None) -> date | None:
    for style in ("%m/%d/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime((text or "").strip(), style).date()
        except ValueError:
            continue
    return None


_SMALL = {"PRE": "Pre", "ART": "Art", "AND": "and", "THE": "the", "FOR": "for", "OF": "of", "IN": "in", "TO": "to"}


def _title(name: str) -> str:
    """"AP BIOLOGY" -> "AP Biology", but "PE" stays as it is."""
    return " ".join(_SMALL.get(w, w.capitalize() if len(w) > 3 else w) if w.isupper() and w.isalpha() else w for w in name.split())


def read_gradebook(root: ET.Element) -> list[Course]:
    out = []
    for c in root.iter("Course"):
        name = re.sub(r"\s*\([^)]*\)\s*$", "", c.get("Title", "")).strip()
        course = Course(_title(name), teacher=c.get("Staff", ""))
        marks = c.find("Marks")
        mark = next((m for m in reversed(list(marks)) if _number(m.get("CalculatedScoreRaw"))), None) if marks is not None else None
        if mark is None and marks is not None and len(marks):
            mark = marks[-1]
        if mark is not None:
            course.grade, course.letter = _number(mark.get("CalculatedScoreRaw")) or None, mark.get("CalculatedScoreString", "")
            for k in mark.iter("AssignmentGradeCalc"):
                if k.get("Type", "").upper() != "TOTAL":
                    course.weights[k.get("Type", "")] = (_number(k.get("Weight")) or 0, _number(k.get("Points")) or 0, _number(k.get("PointsPossible")) or 0)
            for a in mark.iter("Assignment"):
                points = a.get("Points") or a.get("Score") or ""
                score = re.match(r"\s*(-?[\d.,]+)\s*(?:/|out of)\s*([\d.,]+)", points)
                course.work.append(Work(unescape(a.get("Measure", "")).strip(), a.get("Type", ""), _day(a.get("DueDate") or a.get("Date")),
                                        _number(score[1]) if score else None, _number(score[2]) if score else _number(points)))
        if course.name:
            out.append(course)
    return out


# What-if grades. The answer is always a straight line: grade = start + each x score.
def what_if(course: Course, points: float = 100, kind: str | None = None) -> tuple[float, float] | None:
    """How your grade would move with one more test. Returns (grade with a zero, how much each percent on it adds)."""
    kinds = {k: v for k, v in course.weights.items() if v[2] > 0}
    if len(kinds) > 1 and sum(w for w, _, _ in kinds.values()) > 0:
        kind = kind or next((k for k in course.weights if re.search(r"test|exam|summative|assess", k, re.I)), None) or max(kinds, key=lambda k: kinds[k][0])
        weight = course.weights[kind][0]
        others = {k: v for k, v in kinds.items() if k != kind}
        total = sum(w for w, _, _ in others.values()) + weight
        _, got, possible = course.weights[kind]
        rest = sum(w * p / o for w, p, o in others.values())
        share = weight / total / (possible + points)
        return 100 * (rest / total + share * got), share * points
    got = sum(p for _, p, _ in kinds.values()) if kinds else sum(w.score for w in course.work if w.score is not None and w.out_of)
    possible = sum(o for _, _, o in kinds.values()) if kinds else sum(w.out_of for w in course.work if w.score is not None and w.out_of)
    return (100 * got / (possible + points), points / (possible + points)) if possible else None


def needed(line: tuple[float, float], goal: float) -> int:
    start, each = line
    return int(-(-(goal - start) / each // 1) if (goal - start) / each % 1 > 1e-9 else round((goal - start) / each))


# Due dates, from the private calendar link Schoology gives you
def read_calendar(text: str, today: date, days: int = 21) -> list[Work]:
    text = re.sub(r"\r?\n[ \t]", "", text)
    out = []
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.S):
        lines = dict(re.findall(r"^([A-Z-]+(?:;[^:\n]*)?):(.*)$", block, re.M))
        name = next((v for k, v in lines.items() if k.split(";")[0] == "SUMMARY"), "").replace("\\,", ",").replace("\\;", ";").replace("\\n", " ").strip()
        key = next((k for k in lines if k.split(";")[0] in ("DUE", "DTEND")), None) or next((k for k in lines if k.split(";")[0] == "DTSTART"), None)
        when = _moment(key, lines[key]) if key else None
        if name and when and today <= when <= today + timedelta(days=days):
            out.append(Work(name, due=when))
    return sorted(out, key=lambda w: (w.due, w.name))


def _moment(key: str, value: str) -> date | None:
    m = re.match(r"(\d{8})(?:T(\d{6})(Z)?)?", value.strip())
    if not m:
        return None
    if not m[2]:
        return datetime.strptime(m[1], "%Y%m%d").date()
    when = datetime.strptime(m[1] + m[2], "%Y%m%d%H%M%S")
    zone = re.search(r"TZID=([^;:]+)", key)
    try:
        when = when.replace(tzinfo=timezone.utc if m[3] else ZoneInfo(zone[1]) if zone else None)
    except Exception:
        pass
    return when.astimezone().date() if when.tzinfo else when.date()


def fetch_calendar(link: str, today: date, fetch=_fetch) -> list[Work]:
    link = re.sub(r"^webcal://", "https://", link.strip())
    text = fetch(link)
    if "BEGIN:VCALENDAR" not in text:
        raise SchoolTrouble("That link isn't a calendar. Copy it again from Schoology's calendar page.")
    return read_calendar(text, today)


# For the screen and for a brain
def points(grade: float) -> float:
    return 4.0 if grade >= 89.5 else 3.0 if grade >= 79.5 else 2.0 if grade >= 69.5 else 1.0 if grade >= 59.5 else 0.0


def day_name(due: date, today: date) -> str:
    gap = (due - today).days
    return "Late" if gap < 0 else "Today" if gap == 0 else "Tomorrow" if gap == 1 else f"{due:%A}" if gap < 7 else f"{due:%b %-d}"


def upcoming(courses: list[Course], calendar: list[Work], today: date) -> list[Work]:
    found = {(_plain(w.name), w.due): w for w in calendar}
    for c in courses:
        for w in c.work:
            if w.score is None and w.due and today <= w.due <= today + timedelta(days=21):
                found.setdefault((_plain(w.name), w.due), Work(f"{w.name} ({c.name})", w.kind, w.due))
    return sorted(found.values(), key=lambda w: (w.due, w.name))


def _plain(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\(.*?\)", "", name.lower()))


def trend(c: Course, most: int = 6) -> list[float]:
    """Your running average over the last few scores, oldest first."""
    scored = sorted((w for w in c.work if w.percent is not None and w.due), key=lambda w: w.due)
    out, got, possible = [], 0.0, 0.0
    for w in scored:
        got, possible = got + w.score, possible + w.out_of
        out.append(round(100 * got / possible, 1))
    if c.grade is not None:
        out = [*out[-most:-1], c.grade] if out else [c.grade, c.grade]
    return out[-most:]


def for_screen(courses: list[Course], calendar: list[Work], today: date) -> dict:
    graded = [c for c in courses if c.grade is not None]
    classes, noticed = [], []
    for c in graded:
        line, scored = trend(c), sorted((w for w in c.work if w.percent is not None and w.due), key=lambda w: w.due)
        last = scored[-1] if scored else None
        slipping = len(line) > 2 and line[-1] < max(line[:-1]) - 1.2
        classes.append({"name": c.name, "grade": round(c.grade, 1), "trend": line if len(line) > 1 else line * 2, "slipping": slipping,
                        "last": f"{last.name[:26]}, {last.score:g} of {last.out_of:g}" if last else "Nothing scored yet"})
        for goal, letter in ((90, "an A"), (80, "a B"), (70, "a C")):
            if goal - 1.5 <= c.grade < goal:
                noticed.append([f"{c.name} is {goal - c.grade:.1f} points from {letter}.", "One good score could do it"])
        if slipping:
            noticed.append([f"{c.name} has slipped to {c.grade:.1f}.", f"Last score: {last.percent:g}%" if last else "Worth a look"])
    due = upcoming(courses, calendar, today)
    test = next((c for c in sorted(graded, key=lambda c: (min(abs(c.grade - g) for g in (90, 80, 70)), c.name)) if what_if(c)), None)
    line = what_if(test) if test else None
    week = [[("Today" if d == 0 else f"{today + timedelta(days=d):%A}"), *[f"!{w.name}" for w in due if w.due == today + timedelta(days=d)]] for d in range(5)]
    return {"gpa": f"{sum(points(c.grade) for c in graded) / len(graded):.2f}" if graded else "–", "classes": classes,
            "due": [{"what": w.name, "when": day_name(w.due, today), "done": 0, "soon": (w.due - today).days <= 1} for w in due[:4]],
            "week": week, "noticed": noticed[:4] or [["Nothing worrying right now.", "Nice work"]],
            "test": {"name": test.name, "now": round(test.grade, 1), "start": line[0], "each": line[1]} if test else None}


def in_words(courses: list[Course], calendar: list[Work], today: date) -> str:
    lines = []
    for c in courses:
        if c.grade is None:
            continue
        line = what_if(c)
        need = "; on a 100 point test they'd need " + ", ".join(f"{needed(line, g)} for {g}%" for g in (90, 80, 70) if 0 < needed(line, g) <= 130) if line else ""
        recent = [w for w in sorted((w for w in c.work if w.percent is not None and w.due), key=lambda w: w.due)][-3:]
        lines.append(f"{c.name}: {c.grade:.1f}% {c.letter}".rstrip() + (f" (recent: {', '.join(f'{w.name} {w.percent:g}%' for w in recent)})" if recent else "") + need)
    due = upcoming(courses, calendar, today)
    if due:
        lines.append("Due: " + "; ".join(f"{w.name} {day_name(w.due, today).lower() if (w.due - today).days < 2 else day_name(w.due, today)}" for w in due[:12]))
    return "\n".join(lines)
