"""New texts from Messages and WhatsApp, read straight from this Mac. Nothing here ever goes to Claude or off this Mac.

macOS only allows it once you turn on Full Disk Access for Vector. It opens both histories read-only.
"""
from __future__ import annotations

import logging
import re
import sqlite3
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from ..core.when import with_dates

log = logging.getLogger("vector.inbox")
APPLE_EPOCH = 978_307_200  # Apple counts from 2001
MESSAGES = Path.home() / "Library/Messages/chat.db"
WHATSAPP = Path.home() / "Library/Group Containers/group.net.whatsapp.WhatsApp.shared/ChatStorage.sqlite"


def _open(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=1)


def unpack(blob: bytes | None) -> str:
    """Newer texts are stored as styled writing. This gets the plain words back out."""
    if not blob:
        return ""
    try:
        import Foundation as F
        styled = F.NSUnarchiver.unarchiveObjectWithData_(F.NSData.dataWithBytes_length_(blob, len(blob)))
        return str(styled.string() if hasattr(styled, "string") else styled or "")
    except Exception:
        log.debug("Couldn't unpack a text", exc_info=True)
        return ""


class Messages:
    """Texts and iMessages."""
    app = "Messages"

    def __init__(self, path: Path = MESSAGES, name_for: Callable[[str], str] = str) -> None:
        self.path, self.name_for, self._last, self._told = path, name_for, None, None

    def new(self) -> list[dict]:
        """Everything that arrived since the last look. The first look only remembers where things stand."""
        with _open(self.path) as db:
            top = db.execute("select max(ROWID) from message").fetchone()[0] or 0
            if self._last is None or top < self._last:
                self._last = top
            rows = db.execute("select m.ROWID, m.text, m.attributedBody, m.date, h.id, (select c.display_name from chat c join chat_message_join j on j.chat_id = c.ROWID where j.message_id = m.ROWID limit 1) "
                              "from message m left join handle h on h.ROWID = m.handle_id where m.ROWID > ? and m.is_from_me = 0 and m.item_type = 0 order by m.ROWID", (self._last,)).fetchall()
            self._last = top
        return [x for x in (self._entry(*r[1:]) for r in rows) if x["text"]]

    def stretches(self, days: int, least: int = 70, most: int = 200):
        """Your texts with each person or group, in stretches of about 130: (who, group, the first one's number, when the last one was, a way to read it).

        Where a stretch ends depends only on the texts in it, so it's the same one next month, and nothing gets read twice."""
        since = (datetime.now().timestamp() - days * 86400 - APPLE_EPOCH) * 1e9
        try:
            with _open(self.path) as db:
                chats = db.execute("select c.ROWID, c.display_name, c.chat_identifier from chat c join chat_message_join j on j.chat_id = c.ROWID join message m on m.ROWID = j.message_id "
                                   "where m.item_type = 0 and m.date > ? group by c.ROWID having sum(m.is_from_me) >= 5", (since,)).fetchall()  # fewer, and it's a delivery, a code or an advert
                for chat, group, who in chats:
                    texts = db.execute("select m.ROWID, m.date from message m join chat_message_join j on j.message_id = m.ROWID where j.chat_id = ? and m.item_type = 0 order by m.date, m.ROWID", (chat,)).fetchall()
                    start, named = 0, self.name_for(who or "") or "Someone"
                    for i, (id, sent) in enumerate(texts):
                        n, end = i - start + 1, i == len(texts) - 1
                        if n < most and not (n >= least and id % 70 == 0) and not end:
                            continue
                        part, start = [x for x, _ in texts[start:i + 1]], i + 1
                        if sent > since and not (end and n < 12 and i >= n):  # a few new ones can wait until there are more
                            yield named, group or "", part[0], datetime.fromtimestamp(sent / 1e9 + APPLE_EPOCH), lambda part=part, named=named: self._lines(part, named)
        except (sqlite3.Error, OSError):
            return

    def _lines(self, ids: list[int], named: str) -> list[str]:
        """What was said, who said it, and a line in [brackets] whenever the day changes."""
        with _open(self.path) as db:
            rows = db.execute(f"select m.text, m.attributedBody, m.date, m.is_from_me, h.id from message m left join handle h on h.ROWID = m.handle_id where m.ROWID in ({','.join('?' * len(ids))}) order by m.date, m.ROWID", ids).fetchall()
        out, day = [], None
        for text, styled, sent, me, handle in rows:
            words = (text or unpack(styled)).replace("\ufffc", "").strip()
            if not words:
                continue
            at = datetime.fromtimestamp(sent / 1e9 + APPLE_EPOCH)
            if at.date() != day:
                day = at.date()
                out.append(f"[{at:%A, %B} {at.day}, {at.year}]")
            out.append(f"{'Me' if me else self.name_for(handle or '') or named}: {with_dates(words[:400], at)}")
        return out

    _BOTH = ("select m.ROWID, m.text, m.attributedBody, m.date, m.is_from_me, h.id, c.ROWID, c.display_name, c.chat_identifier, c.guid, c.style from message m join chat_message_join j on j.message_id = m.ROWID "
             "join chat c on c.ROWID = j.chat_id left join handle h on h.ROWID = m.handle_id where m.item_type = 0 and ")

    def exchanged(self) -> list[dict]:
        """What was said since the last look, by them and by you, with what's needed to answer. The first look only remembers where things stand."""
        with _open(self.path) as db:
            top = db.execute("select max(ROWID) from message").fetchone()[0] or 0
            was, self._told = self._told, top
            if was is None or top <= was:
                return []
            out = []
            for row in db.execute(self._BOTH + "m.ROWID > ? order by m.ROWID", (was,)).fetchall():
                x = self._full(*row[1:])
                if x["text"]:
                    before = db.execute(self._BOTH + "j.chat_id = ? and m.ROWID < ? order by m.date desc limit 8", (row[6], row[0])).fetchall()
                    out.append({**x, "before": [f"{'Me' if b['mine'] else b['who']}: {b['text']}" for b in (self._full(*r[1:]) for r in reversed(before)) if b["text"]]})
            return out

    def _full(self, text, styled, date, mine, handle, chat, name, other, guid, style) -> dict:
        group = style == 43
        who = self.name_for(handle or "") if handle and not mine else self.name_for(other or "") if not group else ""
        return {"who": who or "Someone", "group": (name or "Group chat") if group else "", "text": (text or unpack(styled)).replace("\ufffc", "").strip(), "app": self.app,
                "when": datetime.fromtimestamp((date or 0) / 1e9 + APPLE_EPOCH), "to": guid if group else other or handle or "", "mine": bool(mine)}

    def recent(self, most: int = 3) -> list[dict]:
        with _open(self.path) as db:
            rows = db.execute("select m.text, m.attributedBody, m.date, h.id, (select c.display_name from chat c join chat_message_join j on j.chat_id = c.ROWID where j.message_id = m.ROWID limit 1) "
                              "from message m left join handle h on h.ROWID = m.handle_id where m.is_from_me = 0 and m.item_type = 0 order by m.date desc limit ?", (most * 4,)).fetchall()
        return [x for x in (self._entry(*r) for r in rows) if x["text"]][:most]

    def _entry(self, text, styled, date, handle, group) -> dict:
        words = (text or unpack(styled)).replace("\ufffc", "").strip()
        seconds = date / 1e9 if date and date > 1e12 else (date or 0)
        return {"who": self.name_for(handle or "") or "Someone", "group": group or "", "text": words, "app": self.app, "when": datetime.fromtimestamp(seconds + APPLE_EPOCH)}


class WhatsApp:
    app = "WhatsApp"

    def __init__(self, path: Path = WHATSAPP, name_for: Callable[[str], str] = str) -> None:
        self.path, self._last, self._told = path, None, None

    _WANT = ("select m.Z_PK, m.ZTEXT, m.ZMESSAGEDATE, s.ZPARTNERNAME, s.ZSESSIONTYPE, g.ZCONTACTNAME from ZWAMESSAGE m join ZWACHATSESSION s on s.Z_PK = m.ZCHATSESSION "
             "left join ZWAGROUPMEMBER g on g.Z_PK = m.ZGROUPMEMBER where m.ZISFROMME = 0 and m.ZTEXT is not null ")

    def new(self) -> list[dict]:
        with _open(self.path) as db:
            top = db.execute("select max(Z_PK) from ZWAMESSAGE").fetchone()[0] or 0
            if self._last is None or top < self._last:
                self._last = top
            rows = db.execute(self._WANT + "and m.Z_PK > ? order by m.Z_PK", (self._last,)).fetchall()
            self._last = top
        return [self._entry(*r[1:]) for r in rows]

    _BOTH = ("select m.Z_PK, m.ZTEXT, m.ZMESSAGEDATE, m.ZISFROMME, s.Z_PK, s.ZPARTNERNAME, s.ZSESSIONTYPE, s.ZCONTACTJID, g.ZCONTACTNAME from ZWAMESSAGE m join ZWACHATSESSION s on s.Z_PK = m.ZCHATSESSION "
             "left join ZWAGROUPMEMBER g on g.Z_PK = m.ZGROUPMEMBER where m.ZTEXT is not null and ")

    def exchanged(self) -> list[dict]:
        """The same as for texts: both sides, since the last look."""
        with _open(self.path) as db:
            top = db.execute("select max(Z_PK) from ZWAMESSAGE").fetchone()[0] or 0
            was, self._told = self._told, top
            if was is None or top <= was:
                return []
            out = []
            for row in db.execute(self._BOTH + "m.Z_PK > ? order by m.Z_PK", (was,)).fetchall():
                before = db.execute(self._BOTH + "s.Z_PK = ? and m.Z_PK < ? order by m.ZMESSAGEDATE desc limit 8", (row[4], row[0])).fetchall()
                out.append({**self._full(*row[1:]), "before": [f"{'Me' if b['mine'] else b['who']}: {b['text']}" for b in (self._full(*r[1:]) for r in reversed(before))]})
            return out

    def _full(self, text, date, mine, session, chat, kind, jid, member) -> dict:
        group = kind == 1
        return {"who": ((member or "Someone") if group and not mine else "" if group else chat) or "Someone", "group": (chat or "Group chat") if group else "", "text": text.strip(), "app": self.app,
                "when": datetime.fromtimestamp((date or 0) + APPLE_EPOCH), "to": jid or "", "mine": bool(mine)}

    def recent(self, most: int = 3) -> list[dict]:
        with _open(self.path) as db:
            return [self._entry(*r[1:]) for r in db.execute(self._WANT + "order by m.ZMESSAGEDATE desc limit ?", (most,)).fetchall()]

    def _entry(self, text, date, chat, kind, member) -> dict:
        in_group = kind == 1
        return {"who": (member if in_group and member else chat) or "Someone", "group": chat if in_group else "", "text": text.strip(), "app": self.app, "when": datetime.fromtimestamp((date or 0) + APPLE_EPOCH)}


class Names:
    """Turns a phone number or address into the name in your Contacts, on this Mac."""
    def __init__(self) -> None:
        self._found: dict[str, str] | None = None

    @staticmethod
    def key(handle: str) -> str:
        digits = re.sub(r"\D", "", handle)
        return handle.lower().strip() if "@" in handle else digits[-10:] or handle

    def __call__(self, handle: str) -> str:
        if self._found is None:
            self._found = self._read()
        return self._found.get(self.key(handle), handle)

    def _read(self) -> dict[str, str]:
        found: dict[str, str] = {}
        try:
            import Contacts as CN
            if CN.CNContactStore.authorizationStatusForEntityType_(CN.CNEntityTypeContacts) != 3:
                return found
            wanted = [CN.CNContactGivenNameKey, CN.CNContactFamilyNameKey, CN.CNContactNicknameKey, CN.CNContactOrganizationNameKey, CN.CNContactPhoneNumbersKey, CN.CNContactEmailAddressesKey]

            def each(person, stop) -> None:
                name = str(person.nickname() or "") or " ".join(filter(None, (str(person.givenName() or ""), str(person.familyName() or "")))) or str(person.organizationName() or "")
                for number in person.phoneNumbers() or []:
                    found[self.key(str(number.value().stringValue()))] = name
                for address in person.emailAddresses() or []:
                    found[self.key(str(address.value()))] = name
            CN.CNContactStore.alloc().init().enumerateContactsWithFetchRequest_error_usingBlock_(CN.CNContactFetchRequest.alloc().initWithKeysToFetch_(wanted), None, each)
        except Exception:
            log.exception("Couldn't read Contacts")
        return found


class Inbox:
    """Watches every source, and says when something new arrives."""
    def __init__(self, sources: list, arrived: Callable[[dict], None]) -> None:
        self.sources, self._arrived = sources, arrived
        self.allowed: dict[str, bool] = {}

    def look(self) -> None:
        for source in self.sources:
            try:
                self.allowed[source.app] = source.path.exists()  # macOS hides what it won't let an app see
                new = source.new() if self.allowed[source.app] else []
            except (sqlite3.Error, OSError):
                self.allowed[source.app] = False  # not allowed yet, or busy just now
                continue
            for text in new[-5:]:
                self._arrived(text)

    def recent(self, most: int = 4) -> list[dict] | None:
        found = []
        for source in self.sources:
            if self.allowed.get(source.app) and source.path.exists():
                try:
                    found += source.recent(most)
                except (sqlite3.Error, OSError):
                    continue
        return sorted(found, key=lambda x: x["when"], reverse=True)[:most] if any(self.allowed.values()) else None


def for_screen(texts: list[dict] | None, now: datetime) -> list[dict] | None:
    if texts is None:
        return None
    clock = lambda w: f"{w:%-I:%M}" if w.date() == now.date() else f"{w:%a}" if (now - w).days < 6 else f"{w:%b %-d}"
    return [{"who": x["who"], "text": (f"({x['group']}) " if x["group"] else "") + x["text"][:140], "at": clock(x["when"]), "app": x["app"]} for x in texts]
