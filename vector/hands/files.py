"""Finding, reading, writing and tidying files in your own folders. Nothing here can delete a file for good."""
from __future__ import annotations

import os
import subprocess
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path

import Foundation as F
import Quartz as Q

from .mac import Trouble
from .pages import to_html

HOME = Path.home()
TEXT = {".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".py", ".java", ".js", ".ts", ".html", ".css", ".c", ".cpp", ".h", ".swift", ".toml", ".yaml", ".yml", ".xml", ".log", ".gradle", ".kt"}
RUNS = {".app", ".command", ".sh", ".pkg", ".dmg", ".scpt", ".applescript", ".workflow", ".terminal", ".tool", ".jar", ".mobileconfig", ".webloc", ".inetloc", ".fileloc", ".url"}
OFFICE = {".docx", ".doc", ".rtf", ".odt", ".pages"}
keeper = None  # keeps what's needed to put each change back (see vector/parts/care/undo.py)


def full(path: str) -> Path:
    p = Path(path).expanduser()
    return p if p.is_absolute() else HOME / p


def short(path: Path) -> str:
    return f"~/{path.relative_to(HOME)}" if path.is_relative_to(HOME) else str(path)


def find(words: str, inside: str = "~", most: int = 25) -> str:
    """Searches names and contents the way Spotlight does."""
    out = subprocess.run(["/usr/bin/mdfind", "-onlyin", str(full(inside)), words], capture_output=True, text=True, timeout=20).stdout.splitlines()
    kept = [Path(p) for p in out if not any(part.startswith(".") or part == "Library" for part in Path(p).parts[3:])]
    kept = sorted((p for p in kept if p.exists()), key=lambda p: p.stat().st_mtime, reverse=True)[:most]
    return "\n".join(describe(p) for p in kept) or "Nothing found."


def describe(p: Path) -> str:
    s = p.stat()
    size = "folder" if p.is_dir() else f"{s.st_size / 1e6:.1f} MB" if s.st_size > 1e6 else f"{max(1, s.st_size // 1000)} KB"
    return f"{short(p)}  ({size}, changed {datetime.fromtimestamp(s.st_mtime):%b %-d, %Y})"


def look_in(folder: str, most: int = 200) -> str:
    p = full(folder)
    if not p.is_dir():
        raise Trouble(f"There's no folder at {short(p)}.")
    items = sorted((x for x in p.iterdir() if not x.name.startswith(".")), key=lambda x: x.stat().st_mtime, reverse=True)
    more = f"\n…and {len(items) - most} more" if len(items) > most else ""
    return "\n".join(describe(x) for x in items[:most]) + more or "It's empty."


def read(path: str, most: int = 40_000) -> str:
    p = full(path)
    if not p.is_file() and not (p.suffix == ".pages" and p.exists()):
        raise Trouble(f"There's no file at {short(p)}.")
    kind = p.suffix.lower()
    if kind == ".pdf":
        doc = Q.PDFDocument.alloc().initWithURL_(F.NSURL.fileURLWithPath_(str(p)))
        text = str(doc.string() or "") if doc else ""
        if not text.strip():
            raise Trouble("That PDF is only pictures, so I can't read its words yet.")
    elif kind in OFFICE:
        text = subprocess.run(["/usr/bin/textutil", "-convert", "txt", "-stdout", str(p)], capture_output=True, text=True, timeout=30).stdout
    elif kind in (".pptx", ".ipynb"):
        text = _slides(p) if kind == ".pptx" else _notebook(p)
    elif kind in TEXT or p.stat().st_size < 200_000:
        raw = p.read_bytes()[:most * 4]
        if b"\0" in raw[:4000]:
            raise Trouble("That isn't a file I can read as words.")
        text = raw.decode("utf-8", "replace")
    else:
        raise Trouble("That isn't a file I can read as words.")
    return text[:most] + (f"\n…(cut off here; the file has {len(text):,} characters)" if len(text) > most else "")


def _slides(p: Path) -> str:
    """The words on each slide, in order."""
    import html
    import re
    import zipfile
    out = []
    with zipfile.ZipFile(p) as z:
        names = [n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
        for n, name in enumerate(sorted(names, key=lambda s: int(re.search(r"\d+", s)[0])), 1):
            if z.getinfo(name).file_size < 5_000_000:
                words = [html.unescape("".join(re.findall(r"<a:t>([^<]*)</a:t>", para))) for para in re.findall(r"<a:p>.*?</a:p>|<a:p [^>]*>.*?</a:p>", z.read(name).decode("utf-8", "replace"), re.S)]
                out.append(f"Slide {n}:\n" + "\n".join(w for w in words if w.strip()))
    return "\n\n".join(out)


def _notebook(p: Path) -> str:
    import json
    return "\n\n".join("".join(c.get("source", [])) for c in json.loads(p.read_text(errors="replace")).get("cells", []))


def show(path: str) -> str:
    """Opens it in its usual app. Programs and scripts aren't opened this way, only documents and folders."""
    p = full(path)
    if not p.exists():
        raise Trouble(f"There's nothing at {short(p)}.")
    if p.suffix.lower() in RUNS or (p.is_file() and p.stat().st_mode & 0o111 and not p.suffix):
        raise Trouble("That's a program, not a document, so I won't open it that way.")
    subprocess.run(["/usr/bin/open", str(p)], check=False, timeout=15)
    return f"Opened {p.name}."


def picture(path: str, most: int = 1600) -> bytes:
    """A photo or scan as a JPEG a brain can look at."""
    import tempfile
    p = full(path)
    if not p.is_file():
        raise Trouble(f"There's no picture at {short(p)}.")
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "small.jpg"
        done = subprocess.run(["/usr/bin/sips", "-s", "format", "jpeg", "-s", "formatOptions", "75", "-Z", str(most), str(p), "--out", str(out)], capture_output=True, timeout=30)
        if done.returncode or not out.exists():
            raise Trouble("I couldn't open that as a picture.")
        return out.read_bytes()


def write(path: str, text: str) -> str:
    """Makes a file. Word and web documents get proper headings, lists and tables. The whole file is written, or nothing changes."""
    p = full(path)
    if p.is_dir():
        raise Trouble(f"{p.name} is a folder, not a file.")
    p.parent.mkdir(parents=True, exist_ok=True)
    real = p.resolve() if p.is_symlink() else p
    fresh = real.with_name(f".{real.stem[:80]}.vector-new{real.suffix}")
    with keeper.writing(real) if keeper else nullcontext():
        try:
            if p.suffix.lower() == ".docx":
                subprocess.run(["/usr/bin/textutil", "-convert", "docx", "-stdin", "-format", "html", "-inputencoding", "UTF-8", "-output", str(fresh)],
                               input=to_html(text, p.stem), text=True, check=True, timeout=30)
            elif p.suffix.lower() in (".html", ".htm") and not text.lstrip().startswith("<"):
                fresh.write_text(to_html(text, p.stem))
            else:
                fresh.write_text(text)
            if real.is_file():
                os.chmod(fresh, real.stat().st_mode & 0o777)
            os.replace(fresh, real)
        finally:
            fresh.unlink(missing_ok=True)  # only ever my own half-made file
    return f"Saved {short(p)}."


def make_folder(path: str) -> str:
    p = full(path)
    with keeper.making(p) if keeper else nullcontext():
        p.mkdir(parents=True, exist_ok=True)
    return f"Made {short(p)}."


def move(path: str, to: str) -> tuple[str, Path]:
    """Moves or renames. Returns where it ended up, so it can be undone."""
    p, target = full(path), full(to)
    if not p.exists():
        raise Trouble(f"There's nothing at {short(p)}.")
    if target.is_dir():
        target = target / p.name
    target.parent.mkdir(parents=True, exist_ok=True)
    with keeper.moving(p, target) if keeper else nullcontext():
        p.rename(target)
    return f"Moved {p.name} to {short(target.parent)}." if p.parent != target.parent else f"Renamed it to {target.name}.", target


def to_trash(p: Path) -> Path:
    """Puts it in the Trash and says where it went."""
    ok, where, error = F.NSFileManager.defaultManager().trashItemAtURL_resultingItemURL_error_(F.NSURL.fileURLWithPath_(str(p)), None, None)
    if not ok:
        raise Trouble(f"I couldn't move {p.name} to the Trash.")
    return Path(str(where.path()))


def trash(path: str) -> tuple[str, Path]:
    """To the Trash, where you can still get it back."""
    p = full(path)
    if not p.exists():
        raise Trouble(f"There's nothing at {short(p)}.")
    with keeper.trashing(p) if keeper else nullcontext({}) as record:
        where = to_trash(p)
        record["trash"] = str(where)
    return f"Moved {p.name} to the Trash.", where
