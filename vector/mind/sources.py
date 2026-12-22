"""Everything there is to read about you, one piece at a time: your files, calendar, texts and past talks with Vector."""
from __future__ import annotations

import logging
import os
import re
import subprocess
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from ..core.when import with_dates
from ..hands import files, safety
from ..hands.mac import Trouble
from .mind import UNSORTED
from .taste import never_named

log = logging.getLogger("vector.mind")
PAGE = 6_500  # characters the local brain reads at once
IN_ICLOUD = 0x40000000  # macOS marks a file this way when only its name is on this Mac
READS = {".pdf", ".docx", ".doc", ".pages", ".rtf", ".odt", ".txt", ".md", ".pptx", ".ipynb"}
SKIP = {"library", "applications", "node_modules", "venv", ".venv", "env", "build", "dist", "target", "out", "bin", "obj", "pods", "deriveddata", "__pycache__", "vendor", "site-packages", "third_party", "public", "movies", "music", "pictures", "tools", "models"}
PROJECT = {".git", "package.json", "pyproject.toml", "build.gradle", "settings.gradle", "Cargo.toml", "Podfile", "CMakeLists.txt", "requirements.txt"}
BORING = re.compile(r"^(?:license|licence|copying|changelog|changes|authors|contributing|third.?party|notice|eula|release.?notes|install|requirements|robots|untitled)\b", re.I)


@dataclass
class Piece:
    id: str
    stamp: float                 # when it last changed, so it's only read again if it does
    what: str                    # what to tell the brain it is
    text: Callable[[], str]
    source: str = "mac"
    file: str = ""
    title: str = ""
    own_dates: bool = False      # True when the words themselves say what day each part is from
    later: bool = False          # True if everything else should be read first
    seeds: list[dict] = field(default_factory=list)  # notes it can start before it's even read, from names alone

    @property
    def day(self) -> str:
        return datetime.fromtimestamp(self.stamp).date().isoformat()


_ROBOTS = re.compile(r"\b(robot\w*|ftc|frc|vex|lego league)\b", re.I)
_AHEAD = re.compile(r"\b(intern\w*|resum[eé]|cover letter|college|application|scholarship|volunteer\w*|job)\b", re.I)
_SCHOOLISH = re.compile(r"\b(school|class(?:es)?|homework|hw|essays?|english|maths?|algebra|geometry|(?:pre)?calc(?:ulus)?|stat(?:istic)?s|bio(?:logy)?|chem(?:istry)?|physics|science|history|gov(?:ernment)?|econ(?:omics)?|"
                        r"spanish|french|latin|lit(?:erature)?|labs?|study|worksheets?|units?|chapters?|quiz(?:zes)?|exams?|p?sat|act|ap|honou?rs|freshman|sophomore|junior|senior|\d+(?:th|st|nd|rd) grade|semester|syllabus|rubric|assignments?)\b", re.I)
PLAIN_FOLDERS = {"drive", "documents", "desktop", "downloads", "icloud drive", "google drive", "my drive", "onedrive", "dropbox", "new folder", "untitled folder", "misc", "stuff", "files", "other"}


def _place(path: Path, home: Path, code: bool = False) -> str:
    """Which part of your life a file belongs to, going by its name and folders. It's only a start: reading it settles it."""
    where = re.sub(r"[_\-.]+", " ", " / ".join(path.relative_to(home).parts if path.is_relative_to(home) else path.parts))
    return "Projects" if code or _ROBOTS.search(where) else "Plans" if _AHEAD.search(where) else "School" if _SCHOOLISH.search(where) else UNSORTED


def _seeds(path: Path, home: Path, code: bool = False) -> list[dict]:
    branch, folder = _place(path, home, code), path.parent
    kept = folder != home and folder.name.lower() not in PLAIN_FOLDERS
    return [*([{"name": folder.name, "kind": "topic", "branch": branch, "file": files.short(folder)}] if kept else []),
            {"name": path.name if code else path.stem, "kind": "project" if code else "file", "branch": branch, "file": files.short(path), "links": [folder.name] if kept else []}]


def squeeze(text: str, most: int = PAGE) -> str:
    """The start, a bit of the middle and the end of something long."""
    text = re.sub(r"[ \t]+", " ", re.sub(r"\s*\n\s*(?:\n\s*)+", "\n\n", text)).strip()
    if len(text) <= most:
        return text
    a, b = int(most * .66), int(most * .17)
    mid = len(text) // 2
    return f"{text[:a]}\n…\n{text[mid:mid + b]}\n…\n{text[-b:]}"


class MacFiles:
    """Documents you made or saved. Code is read one project at a time. Hidden files, system files and anything about passwords are never opened."""
    def __init__(self, home: Path, everything: Callable[[], bool], leave: tuple[Path, ...] = (), also: Callable[[], list[Path]] = lambda: []) -> None:
        self._home, self._everything, self._leave, self._also = home, everything, {p.resolve() for p in leave}, also

    def places(self) -> list[Path]:
        """Without Full Disk Access it stays in Documents, so macOS never stops you with a question in the middle of the night."""
        if not self._everything():
            return [self._home / "Documents"]
        return [p for p in sorted(self._home.iterdir()) if p.is_dir() and not p.name.startswith(".") and p.name.lower() not in SKIP] + self._also()

    def pieces(self) -> Iterator[Piece]:
        for place in self.places():
            yield from self._walk(place, 0)

    def _walk(self, folder: Path, depth: int) -> Iterator[Piece]:
        if depth > 9 or folder.resolve() in self._leave:
            return
        try:
            inside = list(os.scandir(folder))
        except OSError:
            return
        if depth and any(e.name in PROJECT for e in inside):
            log_ = folder / ".git" / "logs" / "HEAD"  # changes when you commit, not each time something looks at the folder
            newest = max([e.stat(follow_symlinks=False).st_mtime for e in inside if not e.name.startswith(".")] + ([log_.stat().st_mtime] if log_.exists() else []), default=0)
            yield Piece(f"project:{folder}", newest, f"A code project in a folder called “{folder.name}”", lambda: self._project(folder), file=files.short(folder), title=folder.name, seeds=_seeds(folder, self._home, True))
            return
        for e in sorted(inside, key=lambda e: e.name.lower()):
            if e.name.startswith((".", "~$")) or e.is_symlink() or never_named(Path(e.name).stem):  # health and money are never even opened
                continue
            path = Path(e.path)
            if e.is_dir(follow_symlinks=False) and path.suffix.lower() != ".pages":
                if e.name.lower() not in SKIP and path.suffix.lower() not in (".app", ".photoslibrary", ".bundle", ".xcodeproj", ".key", ".numbers", ".lrdata"):
                    yield from self._walk(path, depth + 1)
            elif path.suffix.lower() in READS and not BORING.match(path.stem) and safety.file("read", path, home=self._home).what != safety.NEVER:
                s = e.stat(follow_symlinks=False)
                if 60 < s.st_size < 60_000_000 or path.suffix.lower() == ".pages":
                    away = bool(getattr(s, "st_flags", 0) & IN_ICLOUD)
                    yield Piece(f"file:{path}", s.st_mtime, f"A {path.suffix[1:].upper()} file called “{path.stem}”, in the folder “{path.parent.name}”", lambda path=path, away=away: self._words(path, away), file=files.short(path), title=path.stem, seeds=_seeds(path, self._home))

    @staticmethod
    def _words(path: Path, away: bool) -> str:
        if away:
            raise Trouble("It's only in iCloud, and reading it would download it.")
        return squeeze(files.read(str(path), 400_000))

    @staticmethod
    def _project(folder: Path) -> str:
        readme = next((p for p in folder.iterdir() if p.name.lower().startswith("readme") and p.is_file()), None)
        tree, kinds = [], defaultdict(int)
        for root, dirs, names in os.walk(folder):
            dirs[:] = [d for d in sorted(dirs) if not d.startswith(".") and d.lower() not in SKIP]
            for n in sorted(names):
                if not n.startswith("."):
                    kinds[Path(n).suffix] += 1
                    if len(tree) < 70:
                        tree.append(str((Path(root) / n).relative_to(folder)))
            if sum(kinds.values()) > 4000:
                break
        done = ""
        if (folder / ".git").exists():
            done = subprocess.run(["/usr/bin/git", "-c", "core.fsmonitor=false", "-C", str(folder), "log", "--no-show-signature", "--format=%as %s", "-25"], capture_output=True, text=True, timeout=15).stdout
        return squeeze(f"README:\n{readme.read_text(errors='replace')[:3500] if readme else 'none'}\n\nWhat was done, newest first:\n{done[:1500] or 'unknown'}\n\nFiles ({sum(kinds.values())}): {', '.join(tree)}")


class YourCalendar:
    """The past year and the next four months, one month at a time."""
    def __init__(self, day, now: Callable[[], datetime] = datetime.now) -> None:
        self._day, self._now = day, now

    def pieces(self) -> Iterator[Piece]:
        month = self._now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        months: dict[str, list[dict]] = defaultdict(list)
        for x in self._day.between((month - timedelta(days=360)).replace(day=1), (month + timedelta(days=155)).replace(day=1)):  # whole months, so they don't change each day
            if not never_named(x["what"]):
                months[f"{x['start']:%Y-%m}"].append(x)
        seeds = self._regulars([x for items in months.values() for x in items])
        for month, items in sorted(months.items(), reverse=True):
            again = defaultdict(list)
            for x in items:
                again[x["what"]].append(x)
            lines = []
            for what, times in again.items():
                first = times[0]
                clock = "all day" if first["all_day"] else f"{first['start']:%-I:%M %p}"
                days = ", ".join(f"{x['start']:%a %b %-d}" for x in times[:8]) + (f" and {len(times) - 8} more" if len(times) > 8 else "")
                lines.append(f"{what}: {days}, {clock}" + (f", at {first['where'].splitlines()[0][:60]}" if first["where"] else ""))
            text = "\n".join(lines)
            yield Piece(f"calendar:{month}", float(abs(hash_text(text)) % 10**9), f"Their calendar for {datetime.strptime(month, '%Y-%m'):%B %Y}", lambda text=text: squeeze(text), source="calendar", own_dates=True, seeds=seeds)
            seeds = []

    def _regulars(self, events: list[dict]) -> list[dict]:
        """What keeps coming back, such as practice or lessons."""
        often, today_ = defaultdict(list), f"{self._now():%Y-%m-%d}"
        for x in events:
            often[x["what"]].append(x["start"])
        out = []
        for what, times in often.items():
            if len(times) >= 3:
                day, n = Counter(f"{t:%A}" for t in times).most_common(1)[0]
                out.append({"name": what, "kind": "event", "branch": "Plans", "when": min(f"{min(times):%Y-%m-%d}", today_), "about": f"On your calendar {len(times)} times" + (f", mostly on {day}s." if n * 2 > len(times) else ".")})
        return out


class YourTexts:
    """Texts with each person, a stretch at a time. Only for learning about people and plans, and only once you've allowed it."""
    def __init__(self, inbox, days: int = 730) -> None:
        self._inbox, self._days = inbox, days

    def pieces(self) -> Iterator[Piece]:
        for who, group, first, last, read in self._inbox.stretches(self._days):
            where = f"a group chat called “{group}”" if group else f"texts between them and {who}"
            named = group or (who if who != "Someone" and re.search(r"[^\W\d_]", who) else "")
            seeds = [{"name": named, "kind": "topic" if group else "person", "branch": "People", "about": "A group chat you're in." if group else "You text each other."}] if named else []
            yield Piece(f"texts:{first}", last.timestamp(), f"Part of {where}. “Me” is the person whose second brain this is. Lines in [brackets] say which day it was", lambda read=read: squeeze("\n".join(read()), 8_000), source="texts", own_dates=True, seeds=seeds,
                        later=bool(group) or not named)  # people you know first, then groups and numbers with no name


class YourTalks:
    """What you and Vector said to each other each day."""
    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def keep(self, you: str, vector: str) -> None:
        """Adds one exchange to today's page, unless it holds something that's never saved."""
        from .taste import never
        if never(you) or never(vector) or len(you.split()) < 4:
            return
        self._folder.mkdir(parents=True, exist_ok=True)
        page = self._folder / f"{datetime.now():%Y-%m-%d}.txt"
        with open(os.open(page, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "a") as f:
            f.write(f"Me: {with_dates(you, datetime.now())}\nVector: {vector[:600]}\n\n")

    def pieces(self) -> Iterator[Piece]:
        for page in sorted(self._folder.glob("*.txt"), reverse=True) if self._folder.is_dir() else []:
            if page.stem != f"{datetime.now():%Y-%m-%d}":  # today isn't over yet
                yield Piece(f"talk:{page.stem}", page.stat().st_mtime, f"What they talked about with their assistant, Vector, on {page.stem}. “Me” is them. Keep what it says about them, not what Vector explained", lambda page=page: squeeze(page.read_text()), source="said")


def hash_text(text: str) -> int:
    import zlib
    return zlib.crc32(text.encode())
