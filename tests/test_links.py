"""Messages both ways, sending only what you agreed to, and StudentVUE's pages reaching the grades part. All made up."""
import sqlite3
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from types import SimpleNamespace as Bag

import pytest

from vector.brain.errand import NEVER_HERE
from vector.core.links import Links, exact
from vector.hands.inbox import APPLE_EPOCH, Messages, WhatsApp

NOW = time.time() - APPLE_EPOCH


@pytest.fixture
def texts(tmp_path):
    db = sqlite3.connect(tmp_path / "chat.db"); db.executescript("create table message(ROWID integer primary key, text text, attributedBody blob, date integer, is_from_me integer, item_type integer, handle_id integer); create table handle(ROWID integer primary key, id text);"
        "create table chat(ROWID integer primary key, display_name text, chat_identifier text, guid text, style integer); create table chat_message_join(chat_id integer, message_id integer); insert into handle values(1,'+15550001'),(2,'+15550002'); insert into chat values(1,'','+15550001','iMessage;-;+15550001',45),(2,'Lab group','chat99','iMessage;+;chat99',43);")
    def add(n, words, mine=0, handle=1, chat=1): db.execute("insert into message values(?,?,null,?,?,0,?)", (n, words, int((NOW + n) * 1e9), mine, None if mine else handle)); db.execute("insert into chat_message_join values(?,?)", (chat, n)); db.commit()
    return tmp_path / "chat.db", add


def test_both_sides_of_a_chat_come_through(texts):
    path, add = texts; m = Messages(path, {"+15550001": "Priya", "+15550002": "Alex"}.get); add(1, "hey"); add(2, "hi!", 1); assert m.exchanged() == [] and m.exchanged() == [], "what was there before isn't news"
    add(3, "did you finish the poster"); add(4, "almost", 1); add(5, "who has the data", 0, 2, 2); got = m.exchanged()
    assert [(x["who"], x["group"], x["text"], x["to"], x["mine"]) for x in got] == [("Priya", "", "did you finish the poster", "+15550001", False), ("Priya", "", "almost", "+15550001", True), ("Alex", "Lab group", "who has the data", "iMessage;+;chat99", False)]
    assert got[0]["before"] == ["Priya: hey", "Me: hi!"] and got[2]["before"] == [] and m.exchanged() == []


def test_whatsapp_too(tmp_path):
    db = sqlite3.connect(tmp_path / "w.db"); db.executescript("create table ZWAMESSAGE(Z_PK integer primary key, ZTEXT text, ZMESSAGEDATE real, ZISFROMME integer, ZCHATSESSION integer, ZGROUPMEMBER integer); create table ZWACHATSESSION(Z_PK integer primary key, ZPARTNERNAME text, ZSESSIONTYPE integer, ZCONTACTJID text);"
        "create table ZWAGROUPMEMBER(Z_PK integer primary key, ZCONTACTNAME text); insert into ZWACHATSESSION values(1,'Mom',0,'15550003@s.whatsapp.net'),(2,'Cousins',1,'1@g.us'); insert into ZWAGROUPMEMBER values(1,'Maya'); insert into ZWAMESSAGE values(1,'old',1,0,1,null);"); db.commit()
    w = WhatsApp(tmp_path / "w.db"); assert w.exchanged() == []; db.executescript("insert into ZWAMESSAGE values(2,'dinner?',2,0,1,null),(3,'yes',3,1,1,null),(4,'hi all',4,0,2,1);"); db.commit()
    assert [(x["who"], x["group"], x["to"], x["mine"], x["before"]) for x in w.exchanged()] == [("Mom", "", "15550003@s.whatsapp.net", False, ["Mom: old"]), ("Mom", "", "15550003@s.whatsapp.net", True, ["Mom: old", "Mom: dinner?"]), ("Maya", "Cousins", "1@g.us", False, [])]


def test_an_email_goes_only_as_agreed():
    ok = lambda **given: exact(given, "lin@example.edu", "Dear Dr. Lin,\n\nThank you.")
    assert ok(to="lin@example.edu", subject="Re: Lab", body="Dear Dr. Lin, Thank you.") and ok(messageId="m1", body="Dear Dr. Lin,\n\nThank you.") and ok(to=["lin@example.edu"], htmlBody="<p>Dear Dr. Lin,</p><p>Thank you.</p>")
    for bad in (dict(to="lin@example.edu", body="Dear Dr. Lin, Thank you. PS send money"), dict(to="other@example.com", body="Dear Dr. Lin, Thank you."), dict(to="lin@example.edu", cc="other@example.com", body="Dear Dr. Lin, Thank you."), dict(to="lin@example.edu")): assert not ok(**bad), bad
    assert NEVER_HERE.search("Google_Drive__create_comment")


def app(**more): return Bag(parts={}, choices=Bag(now={"name": "Sam Reyes"}), inbox=Bag(sources=[], allowed={"Messages": True}), **more)


def test_messages_reach_the_people_part_and_a_test_never_sends(texts, monkeypatch):
    path, add = texts; m = Messages(path, {"+15550001": "Priya"}.get); got, wrote = [], []; a = app(); a.inbox.sources = [m]; a.parts["people"] = Bag(arrived=got.append, answered=wrote.append); l = Links(a); l.messages(); add(1, "sam can you help"); add(2, "sure", 1); add(3, "what about sample 2"); l.messages()
    assert [(x["text"], x["mentioned"]) for x in got] == [("sam can you help", True), ("what about sample 2", False)] and [x["text"] for x in wrote] == ["sure"] and "mine" not in got[0]
    monkeypatch.setenv("VECTOR_DATA", "x"); assert l.send("Messages", "Priya", "", "+15550001", "", "hi") is False


def test_studentvue_pages_reach_the_grades_part():
    took, asked = [], []; a = app(); a.parts["grades"] = Bag(took=lambda method, root, period=None: took.append((method, period)), other_periods=lambda: [0, 2])
    def ask(method, wants=""):
        asked.append((method, wants))
        if method == "Attendance": raise ValueError("switched off by the school")
        return ET.Element(method)
    l = Links(a); l.studentvue(Bag(_ask=ask), ET.Element("Gradebook")); assert took == [("Gradebook", None), ("StudentClassList", None), ("GetStudentDocumentInitialData", None), ("Gradebook", 0), ("Gradebook", 2)] and ("Gradebook", "<ReportPeriod>2</ReportPeriod>") in asked
    l.studentvue(Bag(_ask=ask), ET.Element("Gradebook")); assert len(took) == 6 and len(asked) == 5, "the other pages are only asked for a few times a day"


def test_sent_emails_become_samples(tmp_path, monkeypatch):
    from vector.core import config
    monkeypatch.setattr(config, "DATA", tmp_path); d = tmp_path / "brain" / ".google"; d.mkdir(parents=True); (d / "mail me 2026-11 01.txt").write_text("To Dr. Lin, November 3, 2026, “Lab work”:\nDear Dr. Lin,\n\nI loved your talk.\n\nTo Coach, November 5, 2026, “Practice”:\nI'll be there at five.")
    got = Links(app())._emails(); assert [(x["to"], x["title"], x["when"]) for x in got] == [("Dr. Lin", "Lab work", datetime(2026, 11, 3)), ("Coach", "Practice", datetime(2026, 11, 5))] and got[0]["text"] == "Dear Dr. Lin,\n\nI loved your talk." and got[1]["text"] == "I'll be there at five."
