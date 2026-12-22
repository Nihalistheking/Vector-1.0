"""The big read. While you're away and plugged in, the local brain goes through everything about you, a piece at a time.

It stops the moment you touch the Mac or talk to Vector, and carries on from there next time.
"""
from __future__ import annotations

import logging
import sqlite3
import time
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path
from threading import Event, Lock, Thread

from ..brain.base import BrainError
from ..hands.mac import Trouble
from .learn import take_in
from .mind import Mind
from .notes import key
from .sources import Piece

log = logging.getLogger("vector.mind")


class Reader:
    def __init__(self, mind: Mind, folder: Path, sources: list, ask: Callable[[list[dict], dict, Event], dict | None], may: Callable[[], bool],
                 told: Callable[[dict], None] = lambda state: None, rest: Callable[[], None] = lambda: None) -> None:
        self._mind, self._sources, self._ask, self._may, self._told, self._rest = mind, sources, ask, may, told, rest
        folder.mkdir(parents=True, exist_ok=True)
        self._book = folder / ".read.sqlite"
        self._lock = Lock()
        self.now = ""
        self.left: int | None = None
        self._asked = False  # whether the local brain was used, so it has to get ready for talking again
        with self._open() as db:
            db.execute("create table if not exists done(id text primary key, stamp real, how text, at real)")
            db.execute("create table if not exists made(piece text, note text, fact text)")
            db.execute("create index if not exists by_piece on made(piece)")
            db.execute("create index if not exists by_fact on made(note, fact)")

    @contextmanager
    def _open(self):
        with self._lock:
            db = sqlite3.connect(self._book, timeout=5)
            try:
                yield db
                db.commit()
            finally:
                db.close()

    def state(self) -> dict:
        with self._open() as db:
            done, last = db.execute("select count(*), max(at) from done").fetchone()
        return {"now": self.now, "done": done, "left": self.left, "last": last}

    def waiting(self) -> list[Piece]:
        """What's new or changed since it was last read, newest first, a little from each source in turn."""
        with self._open() as db:
            done = dict(db.execute("select id, stamp from done"))
        lines = []
        for source in self._sources:
            try:
                found = list(source.pieces())
                self._sketch(found)
            except Exception:
                log.warning("Couldn't look through %s", type(source).__name__, exc_info=True)
                continue
            new = [p for p in found if done.get(p.id) != p.stamp and not (p.title and self._mind.gone(p.title))]
            lines.append(sorted(new, key=lambda p: (p.later, -p.stamp)))
        turn, longest = [], max(map(len, lines), default=0)
        for i in range(longest):
            turn += [line[i] for line in lines if i < len(line)]
        self.left = len(turn)
        return turn

    def _sketch(self, pieces: list[Piece]) -> None:
        """Puts everything on the map by name, before any of it is read. What each one says is filled in later."""
        new: dict[str, dict] = {}
        for p in pieces:
            for seed in p.seeds:
                if not self._mind.get(seed["name"]):
                    when = seed.get("when") or p.day
                    s = new.setdefault(key(seed["name"]), {**seed, "when": when, "seen": when})
                    s["when"], s["seen"] = min(s["when"], when), max(s["seen"], when)
        items = sorted(new.values(), key=lambda s: s["when"])
        for i in range(0, len(items), 100):  # a few at a time, so a question never has to wait for all of them
            self._mind.learn(items[i:i + 100], pieces[0].source)

    def _mark(self, piece: Piece, how: str) -> None:
        with self._open() as db:
            db.execute("insert or replace into done values(?, ?, ?, ?)", (piece.id, piece.stamp, how, time.time()))

    def read_for_a_while(self, most: int = 100_000) -> int:
        """Reads until something says stop. Returns how many pieces it finished."""
        finished, self._asked = 0, False
        for piece in self.waiting()[:most]:
            if not self._may():
                break
            how = self._read(piece)
            if how == "stopped":
                break
            self._mark(piece, how)
            finished += 1
            self.left = max(0, (self.left or 1) - 1)
            self._told(self.state())
        self.now = ""
        self._told(self.state())
        if finished:
            self._mind.join_up()
            log.info("Read %d things for your second brain, %s to go", finished, self.left)
        if self._asked:
            self._rest()
        return finished

    def _read(self, piece: Piece) -> str:
        self.now = piece.title or piece.what
        self._told(self.state())
        try:
            text = piece.text()
        except (Trouble, OSError, ValueError):
            return "can't be read"
        except Exception:
            log.warning("Something couldn't be opened", exc_info=True)
            return "can't be read"
        if sum(len(line.split()) for line in text.splitlines() if not line.startswith("[")) < 12:  # lines in brackets are only dates
            return "nothing in it"
        stop, over, kept = Event(), Event(), []

        def watch() -> None:
            while not over.wait(.4):
                if not self._may():
                    stop.set()
                    return
        Thread(target=watch, daemon=True).start()
        self._asked = True
        try:
            got = take_in(self._mind, lambda messages, shape: self._ask(messages, shape, stop), piece.what, text, piece.source, piece.day if piece.source != "calendar" else "", piece.file, piece.title,
                          "" if piece.own_dates else piece.day, kept)
            if got is not None:
                self._replace(piece.id, kept)
        except BrainError as e:  # it isn't this piece's fault, so it stays on the list for next time
            log.info("Reading waits, because the local brain couldn't answer: %s", e)
            return "stopped"
        except Exception:
            log.warning("One piece couldn't be understood", exc_info=True)
            return "failed"
        finally:
            over.set()
        return "stopped" if got is None and stop.is_set() else "failed" if got is None else "read"

    def _replace(self, id: str, kept: list[tuple[str, str]]) -> None:
        """If this was read before and has changed, what it used to say goes, unless something else says it too. A project's history is kept."""
        with self._open() as db:
            before = db.execute("select note, fact from made where piece = ?", (id,)).fetchall()
            if id.startswith("project:"):
                kept = [*kept, *(x for x in before if x not in kept)]
            db.execute("delete from made where piece = ?", (id,))
            db.executemany("insert into made values(?, ?, ?)", [(id, *x) for x in dict.fromkeys(kept)])
            gone = [x for x in before if x not in kept and not db.execute("select 1 from made where note = ? and fact = ? limit 1", x).fetchone()]
        if gone:
            self._mind.unlearn(gone)

    def run(self, on: Callable[[], bool]) -> None:
        """Runs for as long as Vector does. Call it on its own thread."""
        looked = False
        while True:
            time.sleep(15)
            try:
                if on() and not looked:
                    looked = True
                    self.waiting()
                    log.info("Your second brain knows of %d things, and %s are waiting to be read", len(self._mind), self.left)
                    self._told(self.state())
                if on() and self._may():
                    if self.read_for_a_while() == 0 and not self.left:
                        time.sleep(900)  # all caught up, so look again later
            except Exception:
                log.exception("The big read hit a problem")
                time.sleep(120)
