"""Reads a Google Takeout export: the documents in Drive, the emails you sent, and your calendars.

You download it from takeout.google.com for each account and drop it on Vector. Nothing is unpacked where you'd see it, and only
mail you sent yourself is kept, because the rest is mostly other people's words.
"""
from __future__ import annotations

import email
import email.policy
import io
import logging
import os
import re
import tempfile
import zipfile
from collections import defaultdict
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote

from ..core.choices import read_file, save_file
from ..core.when import with_dates
from ..hands import files
from .sources import BORING, PLAIN_FOLDERS, READS, Piece, _place, hash_text, squeeze
from .taste import never, never_named

log = logging.getLogger("vector.mind")
YEARS = 2
BIGGEST = 60_000_000


def fits(path: str | Path) -> bool:
    """Whether something dropped on Vector is a Takeout export."""
    p = Path(path)
    if p.is_dir():
        return p.name.lower().startswith("takeout") and any((p / n).exists() for n in ("Takeout", "Drive", "Mail", "Calendar", "archive_browser.html"))
    try:
        return p.suffix.lower() == ".zip" and zipfile.is_zipfile(p) and any(n.startswith("Takeout/") for n in zipfile.ZipFile(p).namelist()[:50])
    except (OSError, zipfile.BadZipFile):
        return False


class _Export:
    """One export, zipped or not, looked at the same way."""
    def __init__(self, path: Path) -> None:
        self.path = path

    def names(self) -> Iterator[tuple[str, int, float]]:
        """(name inside, size, when it changed)"""
        if self.path.is_dir():
            root = self.path / "Takeout" if (self.path / "Takeout").is_dir() else self.path
            for p in root.rglob("*"):
                if p.is_file() and not p.is_symlink():
                    yield str(p.relative_to(root)), p.stat().st_size, p.stat().st_mtime
        else:
            with zipfile.ZipFile(self.path) as z:
                for i in z.infolist():
                    if not i.is_dir():
                        yield i.filename.removeprefix("Takeout/"), i.file_size, datetime(*i.date_time).timestamp()

    def open(self, name: str) -> io.BufferedIOBase:
        if self.path.is_dir():
            root = self.path / "Takeout" if (self.path / "Takeout").is_dir() else self.path
            return open(root / name, "rb")
        z = zipfile.ZipFile(self.path)
        return z.open(f"Takeout/{name}")


class Takeout:
    """Remembers which exports you've dropped, and hands out what's in them a piece at a time."""
    def __init__(self, folder: Path) -> None:
        self._list = folder / ".takeouts.json"
        self._pages = folder / ".google"

    def add(self, path: str | Path) -> dict:
        """Goes through the mail and calendars once. That can take a few minutes, so call it away from the main thread."""
        path = Path(path)
        export, mail, days = _Export(path), 0, 0
        known = [p for p in read_file(self._list, []) if p != str(path)]
        save_file(self._list, [*known, str(path)])
        who, docs = _name(path), 0
        for name, size, _ in export.names():
            if name.startswith("Mail/") and name.endswith(".mbox"):
                with export.open(name) as f:
                    mail += self._mail(f, who)
            elif name.startswith("Calendar/") and name.endswith(".ics"):
                with export.open(name) as f:
                    days += self._calendar(f.read(30_000_000).decode("utf-8", "replace"), who)
            elif _worth(name, size):
                docs += 1
        log.info("Added a Google export: %d documents, %d emails, %d events", docs, mail, days)
        return {"documents": docs, "emails": mail, "events": days}

    def _write(self, name: str, text: str) -> None:
        self._pages.mkdir(parents=True, exist_ok=True)
        with open(os.open(self._pages / name, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            f.write(text)

    def _mail(self, f, who: str) -> int:
        """Only what you sent, from the last two years, with quoted replies cut off."""
        since, months, n = datetime.now(timezone.utc) - timedelta(days=365 * YEARS), defaultdict(list), 0
        for raw in _letters(f):
            head = raw.split(b"\n\n", 1)[0][:20_000]
            if not re.search(rb"^X-Gmail-Labels:.*\bSent\b", head, re.M | re.I):
                continue
            try:
                m = email.message_from_bytes(raw, policy=email.policy.default)
                when = parsedate_to_datetime(str(m["Date"]))
                when = when if when.tzinfo else when.replace(tzinfo=timezone.utc)
                body = m.get_body(preferencelist=("plain",))
                words = own_words(body.get_content() if body else "")
            except (TypeError, ValueError, LookupError, AttributeError):
                continue
            if when < since or len(words.split()) < 6 or never(f"{m['Subject']} {words}"):
                continue
            to = ", ".join(re.sub(r"\s*<[^>]*>", "", str(m["To"] or "")).replace('"', "").split(",")[:3])
            months[f"{when:%Y-%m}"].append((when, f"To {to}, {when:%B %-d, %Y}, “{str(m['Subject'] or '')[:90]}”:\n{with_dates(words[:1300], when)}"))
            n += 1
        for month, letters in months.items():
            letters.sort(key=lambda x: x[0])
            for i in range(0, len(letters), 8):
                self._write(f"mail {who} {month} {i // 8 + 1:02}.txt", "\n\n".join(t for _, t in letters[i:i + 8]))
        return n

    def _calendar(self, text: str, who: str) -> int:
        months, n = defaultdict(list), 0
        for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", re.sub(r"\r?\n[ \t]", "", text), re.S):
            what, at, where = (re.search(rf"^{k}[^:\n]*:(.*)$", block, re.M) for k in ("SUMMARY", "DTSTART", "LOCATION"))
            if what and at and (m := re.match(r"(\d{8})", at[1])):
                day = datetime.strptime(m[1], "%Y%m%d")
                if day > datetime.now() - timedelta(days=365 * YEARS) and not never_named(what[1]):
                    line = f"{day:%B %-d}: {what[1].strip()}" + (f", at {where[1].strip()[:60]}" if where and where[1].strip() else "") + (" (repeats)" if "RRULE" in block else "")
                    months[f"{day:%Y-%m}"].append(line.replace("\\,", ",").replace("\\n", " "))
                    n += 1
        for month, lines in months.items():
            self._write(f"calendar {who} {month}.txt", "\n".join(sorted(set(lines))))
        return n

    def pieces(self) -> Iterator[Piece]:
        for page in sorted(self._pages.glob("*.txt")) if self._pages.is_dir() else []:
            kind, rest = page.stem.split(" ", 1)
            month = re.search(r"\d{4}-\d{2}", rest)
            text = page.read_text()
            stamp = (datetime.strptime(month[0], "%Y-%m").timestamp() if month else 0) + hash_text(text) % 80_000  # in order, and different if a newer export has more in it
            what = f"Emails they wrote in {month[0]}. “To” is who they wrote to" if kind == "mail" else f"One of their Google calendars, {month[0]}"
            yield Piece(f"google:{page.stem}", stamp, what, lambda text=text: squeeze(text), source="mail" if kind == "mail" else "calendar", own_dates=True)
        for path in map(Path, read_file(self._list, [])):
            if not path.exists():
                continue
            export = _Export(path)
            try:
                found = [(n, t) for n, size, t in export.names() if _worth(n, size)]
            except (OSError, zipfile.BadZipFile):
                continue
            for name, stamp in found:
                file = Path(name)
                yield Piece(f"takeout:{_name(path)}:{name}", stamp, f"A document in their Google Drive called “{file.stem}”, in the folder “{file.parent.name}”", lambda export=export, name=name: _words(export, name), source="drive", file=_in_drive(file.stem), title=file.stem, seeds=_seeds(file))


def _worth(name: str, size: int) -> bool:
    p = Path(name)
    return name.startswith("Drive/") and p.suffix.lower() in READS and 60 < size < BIGGEST and not BORING.match(p.stem) and not never_named(p.stem) and not re.search(r"passwords?\b", p.name, re.I)


def _in_drive(what: str) -> str:
    return f"https://drive.google.com/drive/search?q={quote(what)}"


def _seeds(file: Path) -> list[dict]:
    """Its place on the map, going by its name and folder in Drive."""
    branch, folder = _place(file, Path("/nowhere")), file.parent.name
    kept = folder.lower() not in PLAIN_FOLDERS
    return [*([{"name": folder, "kind": "topic", "branch": branch, "file": _in_drive(folder)}] if kept else []),
            {"name": file.stem, "kind": "file", "branch": branch, "file": _in_drive(file.stem), "links": [folder] if kept else []}]


def _name(path: Path) -> str:
    return re.sub(r"[^\w-]+", "-", path.stem)[:60]


def _words(export: _Export, name: str) -> str:
    with export.open(name) as f, tempfile.NamedTemporaryFile(suffix=Path(name).suffix.lower()) as t:
        t.write(f.read(BIGGEST))
        t.flush()
        return squeeze(files.read(t.name, 400_000))


def _letters(f) -> Iterator[bytes]:
    """Each email in an mbox, one at a time, so a file of many gigabytes never fills the memory. Huge attachments are skipped."""
    lines, size, blank = [], 0, True
    for line in f:
        if blank and line.startswith(b"From ") and lines:
            yield b"".join(lines).replace(b"\r\n", b"\n")
            lines, size = [], 0
        elif not (line.startswith(b"From ") and blank):
            if size < 400_000:
                lines.append(line)
                size += len(line)
        blank = not line.strip()
    if lines:
        yield b"".join(lines).replace(b"\r\n", b"\n")


def own_words(body: str) -> str:
    """What you wrote yourself, without the message you were answering or your phone's signature."""
    body = re.split(r"(?m)^\s*(?:On .{5,200}wrote:|-{2,} ?(?:Original|Forwarded) .*|From: .+|_{8,}|Sent from my .*|Get Outlook for .*)\s*$", body.replace("\r\n", "\n"), maxsplit=1)[0]
    return "\n".join(l for l in body.splitlines() if not l.lstrip().startswith(">")).strip()
