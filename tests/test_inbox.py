"""Reading texts, with made-up histories in the same shape as the real ones."""
import sqlite3
from datetime import datetime

import Foundation as F
import pytest

from vector.hands.inbox import APPLE_EPOCH, Inbox, Messages, Names, WhatsApp, for_screen, unpack

NOW = datetime(2026, 12, 21, 16, 14); T = NOW.timestamp() - APPLE_EPOCH


@pytest.fixture
def messages(tmp_path):
    p = tmp_path / "chat.db"; db = sqlite3.connect(p)
    db.executescript("create table message(ROWID integer primary key, text text, attributedBody blob, date integer, is_from_me integer, item_type integer, handle_id integer);"
                     "create table handle(ROWID integer primary key, id text); create table chat(ROWID integer primary key, display_name text); create table chat_message_join(chat_id integer, message_id integer);"
                     "insert into handle values(1,'+14085550199'),(2,'coach@example.com'); insert into chat values(1,''),(2,'Robotics');")
    db.execute("insert into message values(1,'old one',null,?,0,0,1)", (int((T - 90000) * 1e9),)); db.commit()
    def add(n, text, styled=None, me=0, handle=1, chat=1, kind=0): db.execute("insert into message values(?,?,?,?,?,?,?)", (n, text, styled, int(T * 1e9) + n, me, kind, handle)); db.execute("insert into chat_message_join values(?,?)", (chat, n)); db.commit()
    return Messages(p, lambda h: {"+14085550199": "Mom", "coach@example.com": "Coach"}.get(h, h)), add


def test_only_new_texts_are_announced(messages):
    m, add = messages
    assert m.new() == [], "the first look only remembers where things stand"
    add(2, "Dinner at 7?"); add(3, "on my way", me=1); add(4, "Practice moved to 5", handle=2, chat=2); add(5, None, kind=1)
    assert [(x["who"], x["group"], x["text"]) for x in m.new()] == [("Mom", "", "Dinner at 7?"), ("Coach", "Robotics", "Practice moved to 5")] and m.new() == []
    assert [x["text"] for x in m.recent(2)] == ["Practice moved to 5", "Dinner at 7?"] and m.recent(1)[0]["when"].hour == 16


def test_styled_texts_are_unpacked(messages):
    m, add = messages; m.new()
    blob = bytes(F.NSArchiver.archivedDataWithRootObject_(F.NSAttributedString.alloc().initWithString_("See you at 6 👍")))
    add(2, None, blob); assert m.new()[0]["text"] == "See you at 6 👍" and unpack(b"junk") == "" == unpack(None)


def test_whatsapp(tmp_path):
    p = tmp_path / "w.sqlite"; db = sqlite3.connect(p)
    db.executescript("create table ZWAMESSAGE(Z_PK integer primary key, ZTEXT text, ZMESSAGEDATE real, ZISFROMME integer, ZCHATSESSION integer, ZGROUPMEMBER integer); create table ZWAGROUPMEMBER(Z_PK integer primary key, ZCONTACTNAME text);"
                     "create table ZWACHATSESSION(Z_PK integer primary key, ZPARTNERNAME text, ZSESSIONTYPE integer); insert into ZWACHATSESSION values(1,'Alex',0),(2,'Family',1); insert into ZWAGROUPMEMBER values(7,'Dad');"); db.commit()
    w = WhatsApp(p); w.new(); db.execute("insert into ZWAMESSAGE values(1,'did you finish the lab',?,0,1,null),(2,'call me',?,0,2,7),(3,'yes',?,1,1,null)", (T, T + 1, T + 2)); db.commit()
    assert [(x["who"], x["group"], x["text"]) for x in w.new()] == [("Alex", "", "did you finish the lab"), ("Dad", "Family", "call me")] and w.recent(1)[0]["who"] == "Dad"


def test_the_inbox_never_breaks(messages, tmp_path):
    m, add = messages; seen = []; locked = Messages(tmp_path / "nope" / "chat.db"); broken = Messages(tmp_path / "bad.db"); (tmp_path / "bad.db").write_text("not a database"); locked.app, broken.app = "Locked", "Broken"
    box = Inbox([m, locked, broken], seen.append); box.look(); add(2, "hi"); box.look()
    assert [x["text"] for x in seen] == ["hi"] and box.recent(5)[0]["text"] == "hi"
    assert for_screen(box.recent(5), NOW)[0] == {"who": "Mom", "text": "hi", "at": "4:14", "app": "Messages"} and for_screen(None, NOW) is None
    alone = Inbox([broken, locked], seen.append); alone.look(); assert alone.recent() is None and not any(alone.allowed.values())


def test_history_is_opened_read_only(messages):
    from vector.hands.inbox import _open
    with pytest.raises(sqlite3.OperationalError): _open(messages[0].path).execute("delete from message")


def test_phone_numbers_match_however_they_are_written():
    assert Names.key("+1 (408) 555-0199") == Names.key("408.555.0199") == "4085550199" and Names.key("Coach@Example.com") == "coach@example.com"
    n = Names(); n._found = {"4085550199": "Mom"}; assert n("+14085550199") == "Mom" and n("+15550000000") == "+15550000000"
