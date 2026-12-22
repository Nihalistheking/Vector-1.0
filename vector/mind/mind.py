"""The second brain itself: learning, finding, linking, pruning, and the map."""
from __future__ import annotations

import json
import logging
import re
from collections import defaultdict
from collections.abc import Callable
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from threading import RLock
from uuid import uuid4

from ..core.choices import read_file, save_file
from .find import Finder, alike, words
from .notes import KINDS, Fact, Note, Shelf, key, parse, tidy_name, today
from .taste import never, never_named

log = logging.getLogger("vector.mind")
BRANCHES = ("School", "Projects", "People", "Plans", "Ideas", "Interests", "Watched and read", "Conversations")  # to start with; it can grow new ones
MOST_BRANCHES = 16
KEEP_PRUNED = 30  # days
_ONLY_A_START = re.compile(r"You text each other\.$|A group chat you're in\.$|On your calendar \d+ times")  # known from a name alone, so anything read later is better
YOU = "You"
UNSORTED = "Files"  # where something goes until it has been read


class Mind:
    def __init__(self, folder: Path, changed: Callable[[], None] = lambda: None) -> None:
        self.shelf, self._changed = Shelf(folder), changed
        self._pile = folder / ".pruned"
        self._pile_list = folder / ".pruned.json"
        self._gone_list = folder / ".gone.json"
        self._gone: dict[str, str] = read_file(self._gone_list, {})  # what you pruned. Reading a file never brings these back, only you can
        self._lock = RLock()
        self._notes: dict[str, Note] = {}
        self._paths: dict[str, Path] = {}
        self._stamps: dict[Path, float] = {}
        self._names: dict[str, str] = {}  # other names: the note's key
        self._find = Finder()
        self._firsts: dict[str, list[str]] | None = None  # first names: who has them
        self.reload()

    # Files on disk are the truth, so notes you change by hand count too
    def reload(self) -> int:
        """Picks up anything that changed in the folder. Returns how many notes did."""
        with self._lock:
            found, n = self.shelf.stamps(), 0
            for path in [p for p in self._stamps if p not in found]:
                self._forget(next((k for k, p in self._paths.items() if p == path), ""))
                self._stamps.pop(path, None)
                n += 1
            for path, stamp in found.items():
                if self._stamps.get(path) != stamp:
                    try:
                        self._keep(parse(path.read_text(errors="replace"), path.stem), path, stamp)
                        n += 1
                    except OSError:
                        continue
            if YOU.lower() not in self._notes:
                self._save(Note(YOU, "me", "", "Everything starts here.", made=today(), seen=today()))
            return n

    def _keep(self, note: Note, path: Path, stamp: float) -> None:
        k = key(note.name)
        self._notes[k], self._paths[k], self._stamps[path] = note, path, stamp
        if note.kind == "person":
            self._firsts = None
        for other in note.also:
            self._names.setdefault(key(other), k)
        self._find.put(k, [(note.name, 4), (" ".join(note.also), 4), (note.branch, .6), (note.about, 1.8), *((f.text, 1) for f in note.facts)])

    def _forget(self, k: str) -> None:
        note = self._notes.pop(k, None)
        self._paths.pop(k, None)
        self._find.drop(k)
        self._firsts = None
        if note:
            self._names = {a: b for a, b in self._names.items() if b != k}

    def _save(self, note: Note) -> None:
        k = key(note.name)
        path = self.shelf.write(note, self._paths.get(k))
        for old in [p for p in self._stamps if p == self._paths.get(k) and p != path]:
            del self._stamps[old]
        self._keep(note, path, path.stat().st_mtime)

    # Looking
    def __len__(self) -> int:
        return len(self._notes) - 1

    def get(self, name: str) -> Note | None:
        k = key(name)
        return self._notes.get(k) or self._notes.get(self._names.get(k, ""))

    def branches(self) -> dict[str, int]:
        with self._lock:
            count: dict[str, int] = {}
            for n in self._notes.values():
                if n.branch:
                    count[n.branch] = count.get(n.branch, 0) + 1
            return dict(sorted(count.items(), key=lambda x: -x[1]))

    def search(self, text: str, most: int = 12, strict: bool = False) -> list[tuple[Note, float]]:
        with self._lock:
            return [(self._notes[k], s) for k, s in self._find.search(text, most, strict) if k in self._notes]

    def without(self, note: Note, leave: tuple[str, ...]) -> Note | None:
        """The same note with everything learned from those places taken out, or None if that was all of it."""
        if not leave:
            return note
        if not self._known(note, leave):
            return None
        return replace(note, about="" if note.about_from in leave else note.about, facts=[f for f in note.facts if f.source not in leave],
                       links={n: how for n, how in note.links.items() if (other := self.get(n)) and self._known(other, leave)})

    @staticmethod
    def _known(note: Note, leave: tuple[str, ...]) -> bool:
        return note.kind in ("me", "branch") or bool(note.file) or bool(note.about and note.about_from not in leave) or any(f.source not in leave for f in note.facts)

    def overview(self, room: int = 520, leave: tuple[str, ...] = ()) -> str:
        """What's in here at a glance: each branch and its biggest notes. Enough for a brain to know what to look up."""
        with self._lock:
            parts, used = [], 0
            for b in self.branches():
                names = [n.name for n in sorted((n for n in self._notes.values() if n.branch == b and n.kind not in ("branch", "file") and self._known(n, leave)), key=lambda n: -len(n.links) - len(n.facts))[:7]]
                part = f"{b}: {', '.join(names)}"
                if names and used + len(part) < room:
                    parts.append(part)
                    used += len(part)
            return "; ".join(parts) or "nothing yet"

    def around(self, note: Note) -> dict[str, str]:
        """Everything linked to it, in either direction."""
        with self._lock:
            k = key(note.name)
            out = {n: how for n, how in note.links.items() if self.get(n)}
            for other in self._notes.values():
                for n, how in other.links.items():
                    if key(n) == k and other.name not in out:
                        out[other.name] = how
            return out

    # Learning
    def _branch(self, wanted: str) -> str:
        """An existing branch if one fits, or a new one while there's room. Too many and the map stops being readable."""
        wanted, have = tidy_name(wanted or ""), {key(b): b for b in (*self.branches(), *BRANCHES)}
        if key(wanted) in have:
            return have[key(wanted)]
        close = next((b for k, b in have.items() if set(words(wanted)) & set(words(b))), None)
        if close or wanted in ("", "Untitled") or len(self.branches()) >= MOST_BRANCHES:
            return close or "Ideas"
        return wanted[:1].upper() + wanted[1:]

    def _hub(self, branch: str) -> None:
        if branch and not self.get(branch):
            self._save(Note(branch, "branch", branch, "", links={YOU: ""}, made=today(), seen=today()))

    def learn(self, items: list[dict], source: str = "said", when: str = "", kept: list[tuple[str, str]] | None = None) -> list[str]:
        """Adds what was learned, joining it to notes that already exist. Returns the names of the notes it touched.

        `kept` is filled with each (note, fact) this stands behind, for `unlearn` later."""
        touched = []
        with self._lock:
            for item in items:
                try:
                    if name := self._learn(item, source, item.get("when") or when or today(), kept if kept is not None else []):
                        touched.append(name)
                except (TypeError, ValueError, AttributeError, OSError):
                    log.warning("One thing couldn't be saved", exc_info=True)
        if touched:
            self._changed()
        return touched

    def _learn(self, item: dict, source: str, when: str, kept: list[tuple[str, str]]) -> str | None:
        name = tidy_name(item.get("name", ""))
        facts = [" ".join(str(f).split())[:320] for f in item.get("facts") or [] if str(f).strip()]
        facts = [f for f in facts if not never(f)]
        about = " ".join(str(item.get("about") or "").split())[:400]
        about = "" if never(about) else about
        if name == "Untitled" or never_named(name) or not (facts or about or item.get("file")) or (source != "said" and self.gone(name)):
            return None
        note = self.get(name)
        if self._gone.pop(key(name), None):
            save_file(self._gone_list, self._gone)
        branch = ""
        if note is None:
            branch = self._branch("People" if item.get("kind") == "person" else item.get("branch", ""))
            self._hub(branch)
            note = self.get(name)  # it may be the branch itself
        if note is None:
            kind = item.get("kind") if item.get("kind") in KINDS and item.get("kind") not in ("me", "branch") else "note"
            note = Note(name, kind, branch, made=when, file=str(item.get("file") or ""))
        else:
            note = replace(note, facts=[*note.facts], links={**note.links}, also=[*note.also])
            if note.kind == "note" and item.get("kind") in ("topic", "person", "class", "project"):
                note.kind = item["kind"]
            if note.branch == UNSORTED and item.get("branch") and note.kind != "branch":
                note.branch = self._branch(item["branch"])
                self._hub(note.branch)
            if item.get("file") and not (note.file and Path(note.file).expanduser().exists()):
                note.file = str(item["file"])  # it's new, or it was moved
        if about and (not note.about or _ONLY_A_START.match(note.about) or (len(about) > len(note.about) * 1.3 and note.kind != "me")):
            note.about, note.about_from = about, source
        for f in facts:
            if same := next((g for g in note.facts if alike(f, g.text)), None):  # it already knows this, maybe in other words
                if same.source == "texts" != source:
                    note.facts[note.facts.index(same)] = replace(same, source=source)
                kept.append((note.name, same.text))
                continue
            note.facts = [g for g in note.facts if not (g.source == source and alike(g.text, f))]  # the new one says it all, and more
            note.facts.append(Fact(f, when, source))
            kept.append((note.name, f))
        note.facts = note.facts[-200:]
        note.seen = max(note.seen or "", when, item.get("seen") or "")
        for other in self._mentioned(f"{about} {' '.join(facts)}", name):
            note.links.setdefault(other, "")
        for other in item.get("links") or []:
            other_name, how = (other, "") if isinstance(other, str) else (other.get("to", ""), other.get("how", ""))
            other_name = tidy_name(other_name)
            if other_name != "Untitled" and key(other_name) != key(name) and not never_named(other_name):
                note.links.setdefault(self.get(other_name).name if self.get(other_name) else other_name, str(how)[:80] if how and not never(str(how)) else "")
        self._save(note)
        return note.name

    def _mentioned(self, text: str, own: str) -> list[str]:
        """Notes this names, such as “Eli” in “Eli codes for robotics”. One plain word only counts if it's written like a name."""
        said, found = re.findall(r"[^\W_][\w’'+-]*", text), []
        for i, word in enumerate(said):
            for n in range(min(5, len(said) - i), 0, -1):
                k = key(" ".join(said[i:i + n]))
                note = self._notes.get(k) or self._notes.get(self._names.get(k, "")) or (self._first_name(k) if n == 1 else None)
                if note and note.kind in ("person", "class", "project", "topic", "event") and key(note.name) != key(own) and (n > 1 or (word[0].isupper() and len(word) > 2)):
                    found.append(note.name)
                    break
        return list(dict.fromkeys(found))[:12]

    def _first_name(self, name: str) -> Note | None:
        """Someone you'd call by their first name, if only one person has it."""
        if self._firsts is None:
            self._firsts = {}
            for k, n in self._notes.items():
                if n.kind == "person" and " " in k:
                    self._firsts.setdefault(k.split()[0], []).append(k)
        same = self._firsts.get(name, [])
        return self._notes.get(same[0]) if len(same) == 1 else None

    def join_up(self) -> int:
        """Links notes that name each other but were written before the other one existed. Returns how many changed."""
        n = 0
        with self._lock:
            for note in [x for x in self._notes.values() if x.kind not in ("me", "branch") and (x.facts or x.about)]:
                new = [o for o in self._mentioned(f"{note.about} {' '.join(f.text for f in note.facts)}", note.name) if o not in note.links]
                if new:
                    self._save(replace(note, links={**note.links, **dict.fromkeys(new, "")}))
                    n += 1
        if n:
            self._changed()
        return n

    def unlearn(self, gone: list[tuple[str, str]]) -> int:
        """Takes out facts that aren't so any more, because the file or calendar they came from has changed."""
        n = 0
        with self._lock:
            for name in dict.fromkeys(name for name, _ in gone):
                texts = {t for other, t in gone if other == name}
                if (note := self.get(name)) and (left := [f for f in note.facts if f.text not in texts]) != note.facts:
                    n += len(note.facts) - len(left)
                    self._save(replace(note, facts=left))
        if n:
            self._changed()
        return n

    # Pruning. Nothing is ever erased: it waits in the pile, then goes to your Trash.
    def pruned(self) -> list[dict]:
        return read_file(self._pile_list, [])

    def pile(self) -> list[dict]:
        """The pruned pile the way you'd say it, newest first: a branch cut in one go is one thing, however many notes were on it."""
        groups: dict[tuple, dict] = {}
        whole = {(e["branch"], e["when"], e.get("cut", "")) for e in self.pruned() if e["kind"] == "branch"}
        for e in self.pruned():
            at = (e["branch"], e["when"], e.get("cut", ""))
            g = groups.setdefault(at if at in whole else (e["file"],), {"name": e["branch"] if at in whole else e["name"], "notes": 0, "when": e["when"], "files": []})
            g["files"].append(e["file"])
            g["notes"] += e["kind"] != "branch"
        return list(groups.values())[::-1]

    def gone(self, name: str) -> bool:
        return key(name) in self._gone

    def prune(self, names: list[str], on: date | None = None) -> list[str]:
        """Takes notes off the map. Pruning a branch takes everything on it."""
        with self._lock:
            chosen = {}
            for name in names:
                note = self.get(name)
                if note and note.kind == "branch":
                    chosen.update({k: n for k, n in self._notes.items() if n.branch == note.branch})
                elif note and note.kind != "me":
                    chosen[key(note.name)] = note
            pile, day, cut = self.pruned(), (on or date.today()).isoformat(), uuid4().hex[:8]
            self._pile.mkdir(exist_ok=True)
            for k, note in chosen.items():
                keep = self._pile / f"{day} {note.name}.md"
                n = 2
                while keep.exists():
                    keep, n = self._pile / f"{day} {note.name} {n}.md", n + 1
                path = self._paths[k]
                path.rename(keep)
                self._stamps.pop(path, None)
                self._forget(k)
                pile.append({"name": note.name, "branch": note.branch, "kind": note.kind, "when": day, "file": keep.name, "cut": cut})
                if note.kind != "branch":  # a branch can grow again, but not with the same things on it
                    self._gone[k] = day
            save_file(self._pile_list, pile)
            save_file(self._gone_list, self._gone)
        if chosen:
            self._changed()
        return [n.name for n in chosen.values()]

    def restore(self, files: list[str]) -> list[str]:
        """Brings notes back from the pile, with their branch if that went too."""
        back = []
        with self._lock:
            pile = self.pruned()
            for entry in [e for e in pile if e["file"] in files]:
                kept = self._pile / entry["file"]
                if not kept.exists():
                    pile.remove(entry)
                    continue
                note = parse(kept.read_text(), entry["name"])
                if self.get(note.name):  # it has been learned again since, so join the two
                    now = self.get(note.name)
                    note.facts += [f for f in now.facts if f.text not in {x.text for x in note.facts}]
                    note.links.update(now.links)
                if note.kind != "branch":
                    self._hub(note.branch)
                self._save(note)
                self._gone.pop(key(note.name), None)
                kept.unlink()
                pile.remove(entry)
                back.append(note.name)
            save_file(self._pile_list, pile)
            save_file(self._gone_list, self._gone)
        if back:
            self._changed()
        return back

    def sweep(self, to_trash: Callable[[str], object], now: date | None = None) -> int:
        """What has been in the pile for 30 days goes to the Trash, in one folder for each day you pruned. Returns how many notes went."""
        with self._lock:
            pile, late, n = self.pruned(), ((now or date.today()) - timedelta(days=KEEP_PRUNED)).isoformat(), 0
            for day in sorted({e["when"] for e in pile if e["when"] < late}):
                old, folder = [e for e in pile if e["when"] == day], self._pile / f"Pruned from my second brain, {day}"
                folder.mkdir(exist_ok=True)
                for e in old:
                    if (self._pile / e["file"]).exists():
                        (self._pile / e["file"]).rename(folder / e["file"])
                try:
                    if any(folder.iterdir()):
                        to_trash(str(folder))
                    else:
                        folder.rmdir()
                except Exception:
                    log.warning("Couldn't move old pruned notes to the Trash, so they stay in the pile", exc_info=True)
                    for f in list(folder.iterdir()):
                        f.rename(self._pile / f.name)
                    folder.rmdir()
                    continue
                pile, n = [e for e in pile if e["when"] != day], n + len(old)
            if n:
                save_file(self._pile_list, pile)
            return n

    def worth_pruning(self, now: date | None = None, most: int = 12) -> list[dict]:
        """What it would cut, and why. It never cuts anything itself."""
        now, out = now or date.today(), []
        with self._lock:
            linked = {key(n) for note in self._notes.values() for n in note.links}
            seen: dict[frozenset, str] = {}
            for k, n in sorted(self._notes.items(), key=lambda x: x[1].seen or ""):
                if n.kind in ("me", "branch"):
                    continue
                age = (now - date.fromisoformat(n.seen)).days if re.fullmatch(r"\d{4}-\d\d-\d\d", n.seen or "") else 0
                same = frozenset(words(f"{n.about} {' '.join(f.text for f in n.facts)}"))
                if n.file and n.file.startswith(("/", "~")) and not Path(n.file).expanduser().exists():
                    out.append((3, n, "Its file is gone."))
                elif not (n.facts or n.about or n.file):
                    out.append((3, n, "There's nothing left in it."))
                elif len(same) > 4 and same in seen:
                    out.append((2, n, f"Says the same as {seen[same]}."))
                elif age > 365 and k not in linked and len(n.facts) < 3:
                    out.append((1, n, f"Hasn't come up in {age // 30} months."))
                seen.setdefault(same, n.name)
        return [{"name": n.name, "branch": n.branch, "why": why} for _, n, why in sorted(out, key=lambda x: -x[0])[:most]]

    # The map
    def graph(self, most: int = 6000) -> dict:
        """Every note as a star and every link as a thread, the way the screen wants them. You are star number one."""
        with self._lock:
            rank = {"me": 0, "branch": 1}
            chosen = sorted(self._notes.items(), key=lambda x: (rank.get(x[1].kind, 2), -len(x[1].links) - len(x[1].facts), x[1].seen), reverse=False)[:most]
            at = {k: i for i, (k, _) in enumerate(chosen)}
            nodes = [{"id": n.name, "name": n.name, "kind": n.kind, "branch": n.branch, "day": _day(n.made or n.seen), "facts": len(n.facts)} for _, n in chosen]
            links, seen = [], set()

            def tie(a: int, b: int) -> None:
                if a != b and (min(a, b), max(a, b)) not in seen:
                    seen.add((min(a, b), max(a, b)))
                    links.append([a, b])
            for k, n in chosen:
                for other in n.links:
                    j = at.get(key(other), at.get(self._names.get(key(other), "")))
                    if j is not None:
                        tie(at[k], j)
            # Everything hangs from its branch. A cluster that's already joined up, such as a folder and its files, hangs by its biggest note.
            near: dict[int, set[int]] = defaultdict(set)
            for a, b in links:
                if nodes[a]["branch"] == nodes[b]["branch"]:
                    near[a].add(b)
                    near[b].add(a)
            done: set[int] = set()
            for i in range(1, len(nodes)):
                if nodes[i]["kind"] == "branch":
                    tie(0, i)
                elif i not in done:
                    cluster, todo = [], [i]
                    done.add(i)
                    while todo:
                        j = todo.pop()
                        cluster.append(j)
                        fresh = near[j] - done
                        done |= fresh
                        todo += fresh
                    hub = at.get(key(nodes[i]["branch"]))
                    if hub is not None and hub not in cluster:
                        tie(hub, max(cluster, key=lambda j: (nodes[j]["kind"] not in ("file", "note"), len(near[j]), -j)))
            return {"nodes": nodes, "links": links}

    def details(self, name: str) -> dict | None:
        note = self.get(name)
        if not note:
            return None
        return {"id": note.name, "about": note.about, "file": note.file, "facts": [{"text": f.text, "when": _nice(f.when), "from": f.source} for f in reversed(note.facts)], "links": self.around(note)}


def _day(when: str) -> int:
    try:
        return (date.fromisoformat(when) - date(1970, 1, 1)).days
    except ValueError:
        return (date.today() - date(1970, 1, 1)).days


def _nice(when: str) -> str:
    try:
        d = date.fromisoformat(when)
        return f"{d:%B} {d.day}, {d.year}"
    except ValueError:
        return ""
