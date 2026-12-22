"""What it takes to put back anything Vector changed.

Before a change, a copy of what's there is kept: compressed, and only once however often it comes up. Each thing Vector
did is one small record. Undoing never erases and never writes over a newer version of yours, and every file is put back
whole or not at all, so losing power halfway leaves nothing broken. Whatever was interrupted is finished next time.
"""
from __future__ import annotations

import errno
import hashlib
import json
import logging
import os
import re
import shutil
import threading
import time
import zlib
from collections import Counter
from collections.abc import Callable
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from ...hands import files
from ...hands.mac import Trouble

log = logging.getLogger("vector.care")

CAP = 20 * 1000 ** 3       # room for copies: about a semester
DAYS = 150                 # about five months
ONE_FOLDER = 1000 ** 3     # a bigger folder than this going to the Trash gets no spare copy: the Trash has it
SPARE = 500 * 1000 ** 2    # never fill the disk closer than this
TEMP = ".vector-tmp"
_SKIP_IN_CODE = {".git", "node_modules", "build", "dist", ".venv", "venv", "__pycache__", ".gradle", "target", "DerivedData"}
_WORDS = {"move": r"mov|renam|put", "trash": r"trash|delet|remov|threw", "day": r"reminder|event|calendar", "setting": r"setting", "write": r"edit|chang|writ|sav|rewrit"}
_NOISE = set("the a an that this my your of to on in it undo redo back put thing things file change changes please vector last one did you i made make from".split())


def _now_state(path: Path) -> str | None:
    """What's at a path: a fingerprint of the file, "folder", or None if there's nothing."""
    try:
        if path.is_dir():
            return "folder"
        return _sha(path) if path.is_file() else None
    except OSError:
        return "unreadable"


def _sha(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _ino(path: Path) -> int:
    try:
        return path.lstat().st_ino
    except OSError:
        return 0


def _free_name(path: Path, tag: str) -> Path:
    """"essay (restored).docx", then "essay (restored 2).docx", so nothing is ever written over."""
    for n in range(1, 1000):
        name = path.with_name(f"{path.stem} ({tag}{f' {n}' if n > 1 else ''}){path.suffix}")
        if not name.exists():
            return name
    raise Trouble(f"There are too many copies of {path.name} already.")


def _write_whole(path: Path, data: bytes) -> None:
    fresh = path.with_name(path.name + TEMP)
    with open(fresh, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(fresh, 0o600)
    os.replace(fresh, path)


class Undo:
    """Every method can be called from any thread."""
    def __init__(self, folder: Path, skip: tuple[Path, ...] = (), cap: int = CAP, days: int = DAYS, clock: Callable[[], float] = time.time) -> None:
        self.folder, self.cap, self.days, self.clock = folder, cap, days, clock
        self.skip = tuple(Path(s).resolve() for s in (folder, *skip))
        self.objects, self.records = folder / "objects", folder / "actions"
        for d in (self.objects, self.records):
            d.mkdir(parents=True, exist_ok=True)
        os.chmod(folder, 0o700)
        self.lock = threading.RLock()
        self.handlers: dict[str, Callable[[dict, str], str]] = {}  # for things that aren't files: (what was done, "undo" or "redo") -> a note
        self.changed: Callable[[], None] = lambda: None
        self.actions: dict[int, dict] = {}
        for f in sorted(self.records.glob("*.json")):
            try:
                a = json.loads(f.read_text())
                self.actions[int(a["id"])] = a
            except (OSError, ValueError, KeyError):
                log.warning("A record of a change couldn't be read: %s", f.name)
        for f in [*self.objects.rglob(f"*{TEMP}"), *self.records.glob(f"*{TEMP}")]:
            f.unlink(missing_ok=True)  # half-written copies from a power cut
        self.used = sum(f.stat().st_size for f in self.objects.rglob("*.z"))
        self.next = max(self.actions, default=0) + 1
        self.recover()
        self.prune()

    # The copies
    def _blob(self, sha: str) -> Path:
        return self.objects / sha[:2] / f"{sha}.z"

    def _keep(self, path: Path) -> dict:
        """Keeps a copy of one file. The same contents are only ever stored once."""
        try:
            s = path.stat()
            sha = _sha(path)
            blob = self._blob(sha)
            if not blob.exists():
                self._room_for(s.st_size)
                blob.parent.mkdir(exist_ok=True)
                fresh = blob.with_name(blob.name + TEMP)
                packer, check = zlib.compressobj(6), hashlib.sha256()
                with open(path, "rb") as src, open(fresh, "wb") as out:
                    while chunk := src.read(1 << 20):
                        check.update(chunk)
                        out.write(packer.compress(chunk))
                    out.write(packer.flush())
                    out.flush()
                    os.fsync(out.fileno())
                if check.hexdigest() != sha:
                    fresh.unlink()
                    raise Trouble(f"{path.name} was being changed while I copied it. Try again in a moment.")
                os.chmod(fresh, 0o600)
                os.replace(fresh, blob)
                self.used += blob.stat().st_size
            return {"sha": sha, "size": s.st_size, "mode": s.st_mode & 0o777}
        except OSError as e:
            log.warning("No copy of %s: %s", path, e)
            raise Trouble(f"I couldn't keep a copy of {path.name} first, so I left it as it is.") from e

    def _room_for(self, size: int) -> None:
        if size > self.cap or shutil.disk_usage(self.folder).free < size + SPARE:
            raise Trouble("There isn't room to keep a copy first, so I didn't change it.")

    def _state(self, path: Path) -> dict | None:
        return self._keep(path) if path.is_file() else None

    def _after(self, path: Path) -> dict | None:
        """What a file became. The change has happened by now, so with no room it's noted without a copy (undo works; redo won't)."""
        try:
            return self._state(path)
        except Trouble:
            return {"sha": _sha(path), "size": path.stat().st_size, "mode": path.stat().st_mode & 0o777} if path.is_file() else None

    def _tree(self, path: Path) -> dict | None:
        """A spare copy of a file or a whole folder. None if a folder is too big to copy."""
        if not path.is_dir():
            return self._keep(path) if path.is_file() else None
        inside, total = [], 0
        for p in path.rglob("*"):
            if p.is_symlink():
                continue
            total += p.stat().st_size if p.is_file() else 0
            if total > min(ONE_FOLDER, self.cap) or len(inside) > 5000:
                return None
            inside.append(p)
        return {"dirs": [str(p.relative_to(path)) for p in inside if p.is_dir()],
                "files": [[str(p.relative_to(path)), self._keep(p)] for p in inside if p.is_file()]}

    def _put(self, path: Path, state: dict) -> None:
        """Puts a kept copy at `path`, whole or not at all."""
        if "files" in state:
            path.mkdir(parents=True, exist_ok=True)
            for d in state["dirs"]:
                (path / d).mkdir(parents=True, exist_ok=True)
            for rel, one in state["files"]:
                self._put(path / rel, one)
            return
        blob = self._blob(state["sha"])
        if not blob.exists():
            raise Trouble(f"The old copy of {path.name} has been cleared out to make room.")
        path.parent.mkdir(parents=True, exist_ok=True)
        fresh = path.with_name(f".{path.name}{TEMP}")
        unpack, check = zlib.decompressobj(), hashlib.sha256()
        try:
            with open(blob, "rb") as src, open(fresh, "wb") as out:
                while chunk := src.read(1 << 20):
                    data = unpack.decompress(chunk)
                    check.update(data)
                    out.write(data)
                data = unpack.flush()
                check.update(data)
                out.write(data)
                out.flush()
                os.fsync(out.fileno())
            if check.hexdigest() != state["sha"]:
                raise Trouble(f"The old copy of {path.name} is damaged, so I left it as it is.")
            os.chmod(fresh, state.get("mode", 0o644))
            os.replace(fresh, path)
        finally:
            fresh.unlink(missing_ok=True)  # only ever my own half-made copy

    # The records
    def _file(self, action: dict) -> Path:
        return self.records / f"{action['id']:08d}.json"

    def _save(self, action: dict) -> None:
        _write_whole(self._file(action), json.dumps(action, ensure_ascii=False).encode())

    def _new(self, title: str, ops: list, state: str = "done", **more) -> dict:
        action = {"id": self.next, "at": self.clock(), "title": title, "ops": ops, "state": state, "doing": "", "undone_at": 0, **more}
        self.next += 1
        self.actions[action["id"]] = action
        self._save(action)
        return action

    def _forget(self, action: dict) -> None:
        self.actions.pop(action["id"], None)
        self._file(action).unlink(missing_ok=True)

    def add(self, title: str, ops: list, **more) -> None:
        """Something that's already done, that isn't a file: a reminder, a setting, a sent message."""
        with self.lock:
            self._new(title, ops, **more)
            self.prune()
        self.changed()

    def cant(self, title: str, note: str, link: str = "") -> None:
        """Something that can't be taken back from here. Says so plainly, with how to if there's a way."""
        self.add(title, [], note=note, link=link)

    def _mine(self, path: Path) -> bool:
        """Vector's own data isn't something you'd want to undo."""
        full = Path(path).resolve()
        return any(full == s or full.is_relative_to(s) for s in self.skip)

    @contextmanager
    def _recording(self, title: str, ops: list):
        """Writes down what's about to change before it does, then what it changed to."""
        with self.lock:
            action = self._new(title, ops, "pending")
            try:
                yield ops
            except BaseException:
                if not self._finish_pending(action):
                    self._forget(action)
                raise
            for op in ops:
                if op["op"] == "state" and "after" not in op:
                    op["after"] = self._after(Path(op["path"]))
                elif op["op"] == "move":
                    op["ino"] = _ino(Path(op["to"]))
            if all(op["op"] == "state" and op["before"] == op["after"] for op in ops):
                self._forget(action)
                return
            action["state"] = "done"
            self._save(action)
            self.prune()
        self.changed()

    @contextmanager
    def writing(self, path: Path, title: str = "", force: bool = False):
        path = Path(path)
        if not force and self._mine(path):
            yield
            return
        before = self._state(path)
        with self._recording(title or f"{'Changed' if before else 'Saved'} {path.name}", [{"op": "state", "path": str(path), "before": before}]):
            yield

    @contextmanager
    def moving(self, path: Path, to: Path):
        if self._mine(path):
            yield
            return
        ops = []
        if to.is_file() and not to.samefile(path):  # it's about to be replaced (a change of capitals is the same file)
            ops.append({"op": "state", "path": str(to), "before": self._keep(to), "after": None})
        ops.append({"op": "move", "from": str(path), "to": str(to), "ino": _ino(path)})
        title = f"Moved {path.name} to {files.short(to.parent)}" if path.parent != to.parent else f"Renamed {path.name} to {to.name}"
        with self._recording(title, ops):
            yield

    @contextmanager
    def trashing(self, path: Path):
        """`yield`s a dictionary: put where it went in the Trash under "trash"."""
        if self._mine(path):
            yield {}
            return
        op = {"op": "trash", "path": str(path), "trash": "", "ino": _ino(path), "copy": self._tree(path)}
        with self._recording(f"Moved {path.name} to the Trash", [op]):
            yield op

    @contextmanager
    def making(self, path: Path):
        new = [p for p in (path, *path.parents) if not p.exists()]
        if not new or self._mine(path):
            yield
            return
        with self._recording(f"Made the folder {path.name}", [{"op": "mkdir", "path": str(p)} for p in reversed(new)]):
            yield

    @contextmanager
    def watching(self, folder: Path, title: str):
        """For work that changes files by itself, such as coding: copies the project first, then notes what differs."""
        def look() -> dict[str, Path] | None:
            found, total = {}, 0
            for here, dirs, names in os.walk(folder):
                dirs[:] = [d for d in dirs if d not in _SKIP_IN_CODE and not d.startswith(".")]
                for name in names:
                    p = Path(here) / name
                    if name.startswith(".") or p.is_symlink() or not p.is_file() or p.stat().st_size > 20_000_000:
                        continue
                    total += p.stat().st_size
                    found[str(p)] = p
                    if len(found) > 4000 or total > 500_000_000:
                        return None
            return found
        with self.lock:
            seen = look()
            before = {name: self._keep(p) for name, p in (seen or {}).items()}
            action = None if seen is None else self._new(title, [{"op": "state", "path": n, "before": b} for n, b in before.items()], "pending")
        try:
            yield
        finally:
            after = look() if action else None
            if after is None:
                if action:
                    self._forget(action)
                self.cant(title, "That project is too big for me to keep copies of. If it uses Git, that can put it back.")
            else:
                with self.lock:
                    ops = []
                    for name in sorted({*before, *after}):
                        now = self._keep(after[name]) if name in after else None
                        if (before.get(name) or {}).get("sha") != (now or {}).get("sha"):
                            ops.append({"op": "state", "path": name, "before": before.get(name), "after": now})
                    if ops:
                        action.update(ops=ops, state="done", title=f"{title} ({len(ops)} file{'s' * (len(ops) != 1)})")
                        self._save(action)
                        self.prune()
                    else:
                        self._forget(action)
                self.changed()

    # After a power cut
    def _finish_pending(self, action: dict) -> bool:
        """A change was cut off. Keeps the record if anything did change."""
        real = []
        for op in action["ops"]:
            path = Path(op.get("path") or op.get("from") or "/")
            if op["op"] == "state":
                after = op.get("after")
                if "after" not in op:
                    now = _now_state(path)
                    after = self._after(path) if now not in (None, "folder", "unreadable") else None
                    op["after"] = after
                if (op["before"] or {}).get("sha") != (after or {}).get("sha") or _now_state(path) != (op["before"] or {}).get("sha"):
                    real.append(op)
            elif op["op"] == "move":
                if Path(op["to"]).exists() and not Path(op["from"]).exists():
                    real.append(op)
            elif op["op"] == "trash":
                if not path.exists():
                    real.append(op)
            elif op["op"] == "mkdir" and path.is_dir():
                real.append(op)
        if not real:
            return False
        action.update(ops=real, state="done")
        self._save(action)
        return True

    def recover(self) -> None:
        with self.lock:
            for action in list(self.actions.values()):
                for op in action["ops"]:
                    for where in filter(None, (op.get("path"), op.get("to"))):
                        p = Path(where)
                        p.with_name(f".{p.name}{TEMP}").unlink(missing_ok=True)
                try:
                    if action["state"] == "pending" and not self._finish_pending(action):
                        self._forget(action)
                    elif action.get("doing"):
                        if all(op["op"] in ("state", "move", "trash", "mkdir") for op in action["ops"]):
                            self._apply(action, action["doing"])
                        else:  # a reminder or a setting: it may or may not have happened, so leave it for you to press again
                            action["doing"] = ""
                            self._save(action)
                except (OSError, Trouble) as e:
                    log.warning("Couldn't finish what was interrupted in %r: %s", action["title"], e)

    # Running out of room
    def prune(self) -> None:
        """Drops what's older than about five months, then the oldest copies first until they fit."""
        with self.lock:
            old = self.clock() - self.days * 86400
            queue = sorted((a for a in self.actions.values() if a["state"] != "pending" and not a.get("doing")), key=lambda a: a["id"])
            if self.used <= self.cap and not (queue and queue[0]["at"] < old):
                return
            uses = Counter(sha for a in self.actions.values() for sha in _shas(a))
            for a in queue:
                if a["at"] >= old and (self.used <= self.cap or a is queue[-1]):
                    break
                self._forget(a)
                for sha in _shas(a):
                    uses[sha] -= 1
                    blob = self._blob(sha)
                    if uses[sha] <= 0 and blob.exists():
                        self.used -= blob.stat().st_size
                        blob.unlink()  # Vector's own spare copy, never your file

    # Putting it back
    def _beside(self, path: Path, state: dict, tag: str) -> str:
        """Keeps both: yours stays, and the other version goes next to it."""
        stem = re.escape(f"{path.stem} ({tag}")
        for other in path.parent.glob("*"):
            if re.match(stem, other.name) and other.is_file() and _sha(other) == state["sha"]:
                return other.name  # it's already there, from a try that was interrupted
        to = _free_name(path, tag)
        self._put(to, state)
        return to.name

    def _apply_one(self, op: dict, way: str) -> str:
        """Returns a note if it couldn't do exactly what was asked."""
        kind = op["op"]
        if kind in self.handlers:
            return self.handlers[kind](op, way)
        if kind == "state":
            path = Path(op["path"])
            want, other = (op["before"], op["after"]) if way == "undo" else (op["after"], op["before"])
            now = _now_state(path)
            if now == (want or {}).get("sha"):
                return ""
            if now == (other or {}).get("sha") or now is None:
                if want:
                    self._put(path, want)
                else:
                    files.to_trash(path)
                return ""
            if not want:
                return f"You've changed {path.name} since, so I left it where it is."
            name = self._beside(path, want, "before Vector's change" if way == "undo" else "Vector's version")
            return f"You've changed {path.name} since, so I kept yours and put the other one next to it as {name}."
        if kind == "move":
            src, dst = (Path(op["to"]), Path(op["from"])) if way == "undo" else (Path(op["from"]), Path(op["to"]))
            if not src.exists():
                return "" if dst.exists() and _ino(dst) == op["ino"] else f"{src.name} isn't where I left it, so I couldn't move it back."
            note = ""
            if dst.exists() and _ino(dst) != _ino(src):
                dst = _free_name(dst, "restored")
                note = f"There's something else called {src.name} there now, so this one is {dst.name}."
                op["from" if way == "undo" else "to"] = str(dst)
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.rename(src, dst)
            op["ino"] = _ino(dst)
            return note
        if kind == "trash":
            path, binned = Path(op["path"]), Path(op["trash"]) if op["trash"] else None
            if way == "redo":
                if not path.exists():
                    return ""
                spare = op["copy"]
                if spare and "sha" in spare and _now_state(path) != spare["sha"]:
                    return f"You've changed {path.name} since, so I didn't put it in the Trash again."
                op["ino"] = _ino(path)
                op["trash"] = str(files.to_trash(path))
                return ""
            if path.exists() and _ino(path) == op["ino"]:
                return ""
            dst = _free_name(path, "restored") if path.exists() else path
            note = f"There's something else called {path.name} there now, so this one is {dst.name}." if dst != path else ""
            if binned and binned.exists() and _ino(binned) == op["ino"]:
                dst.parent.mkdir(parents=True, exist_ok=True)
                try:
                    os.rename(binned, dst)
                    op["ino"] = _ino(dst)
                    return note
                except OSError as e:
                    if e.errno != errno.EXDEV:
                        raise
            if not op["copy"]:
                return f"{path.name} isn't in the Trash any more, and it was too big for me to keep a copy."
            self._put(dst, op["copy"])
            op["ino"] = _ino(dst)
            return note or f"{path.name} wasn't in the Trash any more, so I used my own copy."
        if kind == "mkdir":
            path = Path(op["path"])
            if way == "redo":
                path.mkdir(parents=True, exist_ok=True)
            elif path.is_dir():
                if any(p.name != ".DS_Store" for p in path.iterdir()):
                    return f"{path.name} has things in it now, so I left the folder."
                shutil.rmtree(path)  # empty, apart from the Finder's own note
            return ""
        return "I can't reach that from here."

    def _apply(self, action: dict, way: str) -> list[str]:
        action["doing"] = way
        self._save(action)
        notes = []
        for op in (reversed(action["ops"]) if way == "undo" else action["ops"]):
            try:
                if note := self._apply_one(op, way):
                    notes.append(note)
            except Trouble as e:
                notes.append(str(e))
            except OSError as e:
                log.warning("Couldn't %s part of %r: %s", way, action["title"], e)
                notes.append(f"I couldn't put {Path(op.get('path') or op.get('to') or 'it').name} back.")
        action.update(doing="", state="undone" if way == "undo" else "done", undone_at=self.clock() if way == "undo" else 0)
        self._save(action)
        return notes

    # Choosing what to put back
    def timeline(self) -> list[dict]:
        """Newest first."""
        with self.lock:
            return sorted((a for a in self.actions.values() if a["state"] != "pending"), key=lambda a: a["id"], reverse=True)

    def last(self) -> dict | None:
        return next((a for a in self.timeline() if a["state"] == "done" and not a.get("told")), None)

    def find(self, which: str) -> dict | None:
        """The one that best fits words such as "the essay edit"."""
        said = which.lower()
        words = set(re.findall(r"[a-z0-9]+", said)) - _NOISE
        kinds = {k for k, pattern in _WORDS.items() if re.search(rf"\b(?:{pattern})\w*", said)}
        words = {w for w in words if not any(re.match(rf"(?:{p})", w) for p in _WORDS.values())}
        best, top = None, 0.0
        for a in self.timeline():
            if a["state"] != "done":
                continue
            about = " ".join([a["title"], *(str(op.get("path") or op.get("from") or op.get("what") or op.get("key") or "") + " " + str(op.get("to") or "") for op in a["ops"])]).lower()
            score = 2 * sum(w in about for w in words)
            if kinds and any(("write" if op["op"] == "state" else op["op"]) in kinds for op in a["ops"]):
                score += 1
            if score > top and (score >= 2 or not words):
                best, top = a, score
        return best

    def needs_ask(self, action: dict | None, way: str = "undo") -> str:
        """Why putting this back should be asked about first: it would take something away."""
        if not action:
            return ""
        for op in action["ops"]:
            if op["op"] == "state" and not (op["before"] if way == "undo" else op.get("after")) and Path(op["path"]).exists():
                return f"{Path(op['path']).name} would go to the Trash"
            if op["op"] == "trash" and way == "redo":
                return f"{Path(op['path']).name} would go back to the Trash"
            if op["op"] in ("day", "routine") and (op.get("removed", False) == (way == "redo")):
                return f"it would remove “{op.get('what', '')}”"
        return ""

    def undo(self, action: dict) -> str:
        with self.lock:
            if action["state"] != "done":
                raise Trouble("That's already been undone.")
            if not action["ops"]:
                action["told"] = True
                self._save(action)
                return f"I can't undo “{action['title']}”. {action.get('note', '')}".strip()
            notes = self._apply(action, "undo")
        self.changed()
        return " ".join([f"Undone: {action['title'][:1].lower()}{action['title'][1:]}.", *notes])

    def undo_last(self) -> str:
        with self.lock:
            if not (action := self.last()):
                raise Trouble("There's nothing to undo.")
            return self.undo(action)

    def next_redo(self) -> dict | None:
        return max((a for a in self.actions.values() if a["state"] == "undone"), key=lambda a: (a["undone_at"], -a["id"]), default=None)

    def redo(self, action: dict | None = None) -> str:
        with self.lock:
            action = action or self.next_redo()
            if not action or action["state"] != "undone":
                raise Trouble("There's nothing to redo.")
            notes = self._apply(action, "redo")
        self.changed()
        return " ".join([f"Done again: {action['title'][:1].lower()}{action['title'][1:]}.", *notes])

    def since(self, when: float) -> tuple[list[dict], int]:
        """What going back to then would undo, newest first, and how many things that touches."""
        found = [a for a in self.timeline() if a["state"] == "done" and a["at"] > when and a["ops"]]
        things = {op.get("path") or op.get("from") or f"{op['op']} {op.get('what') or op.get('key')}" for a in found for op in a["ops"] if op["op"] != "mkdir"}
        return found, len(things) or len(found)

    def back_to(self, when: float) -> str:
        with self.lock:
            found, count = self.since(when)
            cant = [a for a in self.timeline() if a["at"] > when and not a["ops"]]
            if not found:
                return f"Nothing I can put back has changed since {spoken_time(when, self.clock())}."
            notes = [n for a in found for n in self._apply(a, "undo")]
        self.changed()
        said = f"Done. {count} thing{'s are' if count != 1 else ' is'} back to how {'they were' if count != 1 else 'it was'} at {spoken_time(when, self.clock())}."
        if cant:
            said += f" I couldn't take back: {'; '.join(a['title'] for a in cant[:3])}."
        return " ".join([said, *notes[:4], *([f"And {len(notes) - 4} more notes are on the Care screen."] if len(notes) > 4 else [])])


def _shas(action: dict):
    for op in action["ops"]:
        for state in (op.get("before"), op.get("after"), op.get("copy")):
            if state:
                yield from [one["sha"] for _, one in state["files"]] if "files" in state else [state["sha"]]


def spoken_time(when: float, now: float) -> str:
    then, today = datetime.fromtimestamp(when), datetime.fromtimestamp(now)
    day = "" if then.date() == today.date() else "yesterday at " if (today.date() - then.date()).days == 1 else f"{then:%A, %B %-d} at "
    return f"{day}{then:%-I:%M %p}"
