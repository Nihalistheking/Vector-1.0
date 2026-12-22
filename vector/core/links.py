"""The wiring between what Vector can read and the parts that use it: messages both ways, StudentVUE's pages, your own writing, and sending."""
from __future__ import annotations

import logging
import os
import re
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path

from ..hands import safety, texting
from ..hands.inbox import APPLE_EPOCH, _open, unpack
from ..hands.mac import Trouble
from ..mind.sources import MacFiles
from ..mind.taste import never, never_named
from . import config

log = logging.getLogger("vector.links")
PAGES = ("Attendance", "StudentClassList", "GetStudentDocumentInitialData")  # StudentVUE pages besides the gradebook
MINE = re.compile(r"\b(?:essay|draft|paper|reflection|response|report|journal|statement|letter|analysis|narrative|speech|story)\b", re.I)


class Links:
    def __init__(self, app) -> None:
        self.app = app
        self._mail: dict[tuple[str, str], str] = {}
        self._pages_read = 0.0

    def part(self, name: str):
        return self.app.parts.get(name)

    # Messages
    def messages(self) -> None:
        """New ones, theirs and yours, so replies can be suggested and what's been answered is crossed off."""
        if not (people := self.part("people")):
            return
        me = self.app.choices.now["name"].split(" ")[0].lower()
        for source in self.app.inbox.sources:
            if not self.app.inbox.allowed.get(source.app):
                continue
            try:
                new = source.exchanged()
            except (sqlite3.Error, OSError):
                continue
            for x in new[-12:]:
                try:
                    people.answered(x) if x.pop("mine") else people.arrived({**x, "mentioned": bool(me and re.search(rf"\b{re.escape(me)}\b", x["text"].lower()))})
                except Exception:
                    log.exception("The people part couldn't take a message")

    def mail(self, m: dict) -> None:
        if (people := self.part("people")) and m.get("snippet"):
            self._mail[(m.get("address", ""), m["subject"])] = m["id"]
            people.arrived({"who": m["from"], "group": "", "text": m["snippet"], "app": "Gmail", "when": datetime.now(), "to": m.get("address", ""), "subject": m["subject"]})

    def send(self, app: str, who: str, group: str, to: str, subject: str, text: str) -> str | bool:
        """Only ever called once you've said yes to these exact words and this person."""
        if os.environ.get("VECTOR_DATA"):
            return False  # a test never sends anything
        if app == "Gmail":
            return bool(self.app.brains.cloud and self.app.brains.cloud.send_email(to, subject, text, self._mail.get((to, subject), ""))) and "Sent."
        if app == "WhatsApp":
            if group:
                raise Trouble("I can't write in WhatsApp groups yet.")
            return texting.fill_whatsapp(re.sub(r"\D", "", to.split("@")[0]), text)
        if not to:
            _, to = texting.People().find(who)
        return texting.send_to_group(to, text) if group else texting.send(to, text)

    # StudentVUE
    def studentvue(self, vue, book) -> None:
        """Everything the grades part shows. The gradebook every time, and the rest a few times a day."""
        if not (grades := self.part("grades")):
            return
        grades.took("Gradebook", book)
        if time.monotonic() - self._pages_read < 6 * 3600 and self._pages_read:
            return
        self._pages_read = time.monotonic()
        for method, more in [*((p, {}) for p in PAGES), *(("Gradebook", {"period": n}) for n in grades.other_periods())]:
            try:
                grades.took(method, vue._ask(method, f"<ReportPeriod>{more['period']}</ReportPeriod>" if more else ""), **more)
            except Exception as e:  # a school can switch any of these off
                log.info("StudentVUE's %s page didn't come back: %s", method, type(e).__name__)

    # How you write
    def samples(self) -> list[dict]:
        """Your own words from the last two years: texts, emails you sent, and essays. All of it is measured on this Mac."""
        return [*self._texts(), *self._emails(), *self._essays()]

    def _texts(self, most: int = 4000) -> list[dict]:
        source = self.app.inbox.sources[0]
        since = (datetime.now().timestamp() - 730 * 86400 - APPLE_EPOCH) * 1e9
        try:
            with _open(source.path) as db:
                rows = db.execute("select m.text, m.attributedBody, m.date, c.chat_identifier from message m join chat_message_join j on j.message_id = m.ROWID join chat c on c.ROWID = j.chat_id "
                                  "where m.is_from_me = 1 and m.item_type = 0 and m.date > ? order by m.date desc limit ?", (since, most)).fetchall()
        except (sqlite3.Error, OSError):
            return []
        found = [{"kind": "text", "text": (t or unpack(s)).replace("\ufffc", "").strip(), "when": datetime.fromtimestamp(d / 1e9 + APPLE_EPOCH), "title": "", "to": source.name_for(who or "")} for t, s, d, who in rows]
        return [x for x in found if x["text"] and not never(x["text"])]

    def _emails(self) -> list[dict]:
        found = []
        for page in sorted((config.DATA / "brain" / ".google").glob("mail *.txt")):
            for to, when, subject, words in re.findall(r"^To (.*?), (\w+ \d+, \d{4}), “(.*?)”:\n(.*?)(?=\n\nTo .*?, \w+ \d+, \d{4}, “|\Z)", page.read_text(), re.S | re.M):
                found.append({"kind": "email", "text": words.strip(), "when": datetime.strptime(when, "%B %d, %Y"), "title": subject, "to": to})
        return found

    def _essays(self, most: int = 40) -> list[dict]:
        name, found = self.app.choices.now["name"].split(" ")[0].lower(), []
        pieces = [*MacFiles(Path.home(), lambda: self.app.canReadEverything(), (config.ROOT,)).pieces(), *self.app.takeout.pieces()]
        for p in sorted((p for p in pieces if p.title and not p.id.startswith("project:")), key=lambda p: -p.stamp)[:400]:
            if len(found) >= most or datetime.now() - datetime.fromtimestamp(p.stamp) > timedelta(days=730):
                break
            likely = bool(MINE.search(p.title))
            if not likely and not (name and p.file.lower().endswith((".docx", ".pages", ".doc"))):
                continue
            try:
                words = p.text()
            except Exception:
                continue
            if len(words.split()) > 150 and (likely or name in words[:400].lower()) and not never_named(p.title):  # your name at the top, or a name like "essay"
                found.append({"kind": "essay", "text": words, "when": datetime.fromtimestamp(p.stamp), "title": p.title, "to": ""})
        return found

    def learn_style(self) -> None:
        if people := self.part("people"):
            samples = self.samples()
            if samples:
                people.learn_style(samples)
                log.info("Learned how you write from %d samples", len(samples))


def exact(given: dict, to: str, text: str) -> bool:
    """Whether an email tool was given exactly what you said yes to, and nobody else."""
    plain = lambda v: " ".join(str(v).split())
    people = [a.lower() for v in given.values() for a in re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+", str(v) if not isinstance(v, str) or len(v) < 300 else "")]
    bodies = [v for k, v in given.items() if k.lower() in ("body", "message", "text", "content", "plaintextbody", "htmlbody") and v]
    return bool(bodies) and all(plain(re.sub(r"<[^>]+>", " ", str(b))) == plain(text) for b in bodies) and set(people) <= {to.lower()} and not safety.looks_secret(text)
