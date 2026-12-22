"""Texting Vector like anyone else. The history here is made up, and nothing is ever really sent."""
import json
import os
import shutil
import sqlite3
import subprocess
import time
from types import SimpleNamespace as Bag

import pytest
from starlette.testclient import TestClient

from .test_phone import App, until
from vector.hud.cards import in_words
from vector.phone import talk, texts as module
from vector.phone.server import Doorkeeper, build
from vector.phone.setup import Phone
from vector.phone.texts import Texts, bubbles, who

ME, STRANGER = "+15550100142", "+15550100199"


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setattr(Phone, "serve", lambda self: None); monkeypatch.setattr(Phone, "unserve", lambda self: None)
    def go(*pieces, linked=True, **more):
        app = App(*pieces, **more); shown, said = [], []; phone = Phone(app.chat, tmp_path, lambda s: None); t = Texts(app.chat, phone, tmp_path, shown.append, said.append); t.start(); t.shown, t.said, t.app = shown, said, app
        if linked: t.mine, t._to = [ME], ME
        t.waiting(0, True); return t
    return go


sent = lambda t: [x["text"] for x in t._out]


# Whose texts count
def test_only_your_number_counts_and_you_prove_it_once(make, tmp_path):
    t = make("Hi.", linked=False); code = t.hello.new(); wrong = f"{(int(code) + 1) % 10 ** 6:06}"; t.got(STRANGER, "what is on the calendar"); t.got(STRANGER, wrong); assert not sent(t) and not t.app.brain.seen and not t.mine
    t.got("+1 (555) 010-0142", f"{code[:3]} {code[3:]}"); assert t.mine == [ME] and len(sent(t)) == 1 and t.said and t._out[0]["to"] == ME; t.got(STRANGER, code); assert t.mine == [ME], "a code only works once"
    t.got(ME, "hello"); until(lambda: len(sent(t)) == 2); assert sent(t)[1] == "Hi." and "by text message] hello" in t.app.brain.seen[0] and json.loads((tmp_path / "texts.json").read_text()) == {"mine": [ME]}
    t.forget(); t.got(ME, "hello again"); time.sleep(.05); assert len(t.app.brain.seen) == 1 and not sent(t)


def test_guessing_your_code_locks_it(make):
    t = make(linked=False); code = t.hello.new()
    for i in range(5): t.got(STRANGER, f"{(int(code) + 1 + i) % 10 ** 6:06}")
    t.got(STRANGER, code); assert not t.mine


@pytest.mark.parametrize("a, b", [("+1 (555) 010-0142", ME), (" Sam@iCloud.com ", "sam@icloud.com")])
def test_numbers_and_addresses_are_written_one_way(a, b): assert who(a) == b


# Answers that read like texts
def test_it_writes_like_a_person():
    assert bubbles("Sure!\n\n**Bio** is at 9.\n- pen\n- notes\n\nSee [the guide](https://a.example/x)") == ["Sure!", "Bio is at 9.\n• pen\n• notes", "See the guide: https://a.example/x"]
    assert len(bubbles("\n\n".join("abcdef"))) == 3 and all(len(b) <= 1600 for b in bubbles("One sentence here. " * 300)) and bubbles("  \n\n ") == []


def test_it_says_let_me_check_right_away(make):
    from threading import Event
    hold = Event(); t = make("Let me check.", "\nYou have robotics at four.", hold=hold); hold.set(); t.app.brain.pieces = ("Let me check.",)
    def reply(messages, cancel, effort=None): yield "Let me check."; t.chat.step("Looking at your calendar"); yield "\nYou have robotics at four."
    t.app.brain.reply = reply; t.got(ME, "what do i have today"); until(lambda: len(sent(t)) == 2); assert sent(t) == ["Let me check.", "You have robotics at four."]


def test_a_long_wait_gets_an_on_it(make, monkeypatch):
    from threading import Event, Timer
    monkeypatch.setattr(talk, "Timer", lambda secs, do, args=(): Timer(.03 if secs == 12 else secs, do, args)); hold = Event(); t = make("Done.", hold=hold); t.got(ME, "research bees"); until(lambda: sent(t) == ["On it."]); hold.set(); until(lambda: len(sent(t)) == 2); assert sent(t)[1] == "Done."


def test_cards_become_words(make):
    t = make('Here. <card>{"kind": "steps", "title": "Plan", "items": ["Read", "Quiz"]}</card>'); t.got(ME, "whats next"); until(lambda: sent(t)); assert "\n".join(sent(t)) == "Here. \n1. Read\n2. Quiz" and not t.app.popped
    assert in_words({"kind": "grades", "items": [{"name": "Bio", "shown": "93.1"}]}) == "• Bio: 93.1" and in_words({"kind": "day", "next": "Lab", "when": "At 3 PM", "items": [{"text": "Piano", "side": "6 PM"}]}) == "Lab: At 3 PM\n• Piano: 6 PM" and in_words({"kind": "timer", "name": "Tea", "ends": time.time() + 90}) == "Tea: 2 minutes left"


def test_showing_something_says_it_instead(make): t = make(); t.app.session.before = lambda text: t.chat.show({"id": "t", "kind": "timer", "name": "Tea", "ends": time.time() + 45}) or "Here you are."; t.got(ME, "show my timers"); until(lambda: sent(t)); assert sent(t) == ["Tea: 45 seconds left"]


def test_photos_and_documents_come_with_the_question(make, tmp_path):
    from base64 import b64encode
    from pathlib import Path
    t = make("That's cell division."); photo = {"name": "../../etc/IMG_1.jpg", "data": b64encode(b"picture").decode()}; t.got(ME, "", [photo]); until(lambda: sent(t)); at, [kept] = t.app.dropped; assert Path(kept).parent == tmp_path / "texted" and Path(kept).read_bytes() == b"picture" and Path(kept).stat().st_mode & 0o77 == 0 and t.app.brain.seen[0].endswith("Here's a picture. Take a look.")
    os.utime(kept, (0, 0)); t.got(ME, "check this", [{"name": "essay.pdf", "data": ""}]); until(lambda: len(sent(t)) == 2); assert not Path(kept).exists() and t.app.dropped[1][0].endswith("essay.pdf") and t.app.brain.seen[1].endswith("check this"); t.got(ME, "", other=1); assert "can't open that kind" in sent(t)[-1]; n = len(os.listdir(tmp_path / "texted")); t.got(STRANGER, "x", [photo]); assert len(os.listdir(tmp_path / "texted")) == n, "a stranger's photo is never kept"


def test_codes_renew_while_youre_setting_up(make, monkeypatch):
    t = make(linked=False); monkeypatch.setattr(t, "install", lambda: None); t._asked = -1e9; t.set_up(); a, b = t.phone.door.code, t.hello.now; assert a and b and a != b; t.tick(); assert (t.phone.door.code, t.hello.now) == (a, b); t.hello.clear(); t.phone.door._one.clear(); t.tick(); assert t.phone.door.code and t.hello.now; t._until = 0; t.hello.clear(); t.tick(); assert not t.hello.now


# Yes or no, stopping, and news
def test_a_question_is_a_text_you_reply_to(make):
    t = make("x"); got = []; t.app.session.before = lambda text: got.append(t.app.approvals.ask("Shall I send this to Mia?", "“hi”")) or ("Sent." if got[-1] else "All right, I won't."); t.got(ME, "text Mia hi"); until(lambda: sent(t)); assert sent(t) == ["Shall I send this to Mia?\n“hi”\nReply yes or no."]
    t.got(ME, "Yes!"); until(lambda: len(sent(t)) == 2); assert got == [True] and sent(t)[1] == "Sent."


def test_stop_stops_it(make):
    from threading import Event
    hold = Event(); t = make("a ", "b", hold=hold); t.got(ME, "write an essay"); until(lambda: t.app.brain.seen); t.got(ME, "stop"); hold.set(); time.sleep(.1); assert "Okay, stopped." in sent(t) and "a b" not in sent(t)


def test_news_comes_as_a_text_and_the_mac_stays_quiet(make):
    t = make("ok"); assert t.chat.tell("Tea is done.") is False and not sent(t); t.chat.spoke("messages"); assert t.chat.tell("Tea is done.") is True and sent(t) == ["Tea is done."]; t._asked = -1e9; assert t.chat.tell("Later.") is False, "the helper is gone, so the Mac says it, and it still goes out later"; assert sent(t)[-1] == "Later."


# The helper
def test_each_answer_is_sent_once_even_after_a_restart(make):
    t = make(); t.send("one"); t.send("two"); first = t.waiting(0, True); assert [x["text"] for x in first] == ["one", "two"] and t.waiting(0, True) == first, "until it says they're sent, it gets them again"; assert [x["text"] for x in t.waiting(first[0]["id"], True)] == ["two"] and t.waiting(first[1]["id"], True) == []
    time.sleep(.01); again = make(); again.send("three"); assert again.waiting(first[1]["id"], True)[0]["text"] == "three"; again._out[0]["at"] -= 7 * 3600; assert again.waiting(0, True) == [], "too old to matter"


def test_the_helper_and_your_phone_cant_do_each_others_jobs(make):
    t = make("ok"); door = t.phone.door; helper, phone = door.pair(door.new_code(), "Messages", True), door.pair(door.new_code(), "iPhone"); web = TestClient(build(t.chat, door, still_here=.05), base_url="http://127.0.0.1:8740"); auth = lambda k: {"Authorization": f"Bearer {k}"}
    assert web.get("/texts", headers=auth(helper)).json()["mine"] == [ME] and web.get("/texts", headers=auth(phone)).status_code == 401 and web.post("/do", json={"do": "say", "text": "x"}, headers=auth(helper)).status_code == 401 and web.post("/texted", json={"from": ME, "text": "x"}, headers=auth(phone)).status_code == 401
    assert [p["name"] for p in door.phones] == ["iPhone"]; door.forget(); assert door.knows(helper, True) and not door.knows(phone); assert web.post("/texted", json={"from": ME, "text": "hi"}, headers=auth(helper)).status_code == 200; until(lambda: sent(t) == ["ok"])


@pytest.fixture(scope="module")
def helper(tmp_path_factory):
    if not shutil.which("clang"): pytest.skip("needs clang")
    app = tmp_path_factory.mktemp("helper") / "Vector Texts.app"; subprocess.run([str(module.ROOT / "launcher/texts/build.sh"), str(app)], check=True, capture_output=True, timeout=60); return app / "Contents/MacOS/Vector Texts"


def test_it_wont_run_for_the_person_who_built_it(helper): assert subprocess.run([str(helper), "--check"], capture_output=True, text=True, timeout=10).stdout.strip() == "wrong user, opens at sign-in: no"


def test_the_real_helper_passes_texts_both_ways(make, helper, tmp_path):
    import Foundation as F
    import socket
    import threading
    import uvicorn
    t = make("It's at nine.\n\nBring a pencil."); door = t.phone.door; key = door.pair(door.new_code(), "Messages", True); free = socket.socket(); free.bind(("127.0.0.1", 0)); port = free.getsockname()[1]; free.close()
    db = sqlite3.connect(tmp_path / "chat.db", isolation_level=None); db.executescript("pragma journal_mode=wal; create table handle(ROWID integer primary key, id text); create table chat(ROWID integer primary key, style integer); create table chat_message_join(chat_id integer, message_id integer);"
        "create table message(ROWID integer primary key, text text, attributedBody blob, handle_id integer, is_from_me integer default 0, item_type integer default 0, associated_message_type integer default 0, date integer); create table attachment(ROWID integer primary key, filename text, transfer_name text); create table message_attachment_join(message_id integer, attachment_id integer); insert into chat values (1, 45), (2, 43);" f"insert into handle values (1, '{ME}'), (2, '{STRANGER}');")
    def text(words=None, styled=None, handle=1, chat=1, ago=0, **more):
        n = db.execute(f"insert into message(text, attributedBody, handle_id, date{''.join(', ' + k for k in more)}) values (?, ?, ?, ?{', ?' * len(more)})", (words, styled, handle, int((time.time() - 978307200 - ago) * 1e9), *more.values())).lastrowid; db.execute("insert into chat_message_join values (?, ?)", (chat, n)); return n
    def attach(n, path): db.execute("insert into message_attachment_join values (?, ?)", (n, db.execute("insert into attachment(filename, transfer_name) values (?, ?)", (str(path), path.name)).lastrowid))
    text("from before it was set up"); out, suite = tmp_path / "out.txt", f"local.vector.test{os.getpid()}"; subprocess.run(["defaults", "write", suite, "key", key], check=True)
    run = lambda: (s := uvicorn.Server(uvicorn.Config(build(t.chat, door, still_here=1), host="127.0.0.1", port=port, log_level="error")), threading.Thread(target=s.run, daemon=True).start())[0]
    wrote = lambda: [json.loads(x) for x in out.read_text().splitlines()] if out.exists() else []; got = []; real = t.got; t.got = lambda *a: (got.append(a), real(*a)); server = run()
    p = subprocess.Popen([str(helper)], env={**os.environ, "VECTOR_TEXTS_DB": str(tmp_path / "chat.db"), "VECTOR_TEXTS_OUT": str(out), "VECTOR_TEXTS_TO": f"http://127.0.0.1:{port}", "VECTOR_TEXTS_KEPT": suite}, stderr=subprocess.DEVNULL)
    try:
        until(lambda: t.ready and t.here, 6); time.sleep(1.2); styled = bytes(F.NSArchiver.archivedDataWithRootObject_(F.NSAttributedString.alloc().initWithString_("when’s my “bio” test? 🧬")))
        text("in a group", chat=2); text("Liked “x”", associated_message_type=2001); text("sent by Vector itself", is_from_me=1); text("yesterday", ago=90_000); text(None, styled); text("hi from a stranger", handle=2); until(lambda: len(wrote()) == 2, 6)
        assert [g[:2] for g in got] == [(ME, "when’s my “bio” test? 🧬"), (STRANGER, "hi from a stranger")] and wrote() == [[ME, "It's at nine."], [ME, "Bring a pencil."]]
        db.execute("begin"); n = text("\ufffc"); attach(n, tmp_path / "IMG_7.png"); attach(n, tmp_path / "notes.pdf"); attach(n, tmp_path / "song.mp3"); db.execute("commit"); (tmp_path / "notes.pdf").write_bytes(b"%PDF-x"); (tmp_path / "song.mp3").write_bytes(b"x"); time.sleep(1.5); assert len(got) == 2, "the photo is still arriving, so it waits"
        import AppKit as A
        big = A.NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(None, 3200, 2400, 8, 4, True, False, A.NSDeviceRGBColorSpace, 0, 0); bytes(big.representationUsingType_properties_(A.NSBitmapImageFileTypePNG, {})).__len__(); (tmp_path / "part").write_bytes(bytes(big.representationUsingType_properties_(A.NSBitmapImageFileTypePNG, {}))); (tmp_path / "part").rename(tmp_path / "IMG_7.png")
        until(lambda: len(got) == 3 and len(wrote()) == 4, 6); names = [f["name"] for f in got[2][2]]; assert got[2][1] == "" and names == ["IMG_7.jpg", "notes.pdf"] and got[2][3] == 1; seen = A.NSBitmapImageRep.imageRepWithData_(__import__("base64").b64decode(got[2][2][0]["data"])); assert (seen.pixelsWide(), seen.pixelsHigh()) == (1600, 1200)
        server.should_exit = True; time.sleep(.6); out.unlink(); text("you there?"); until(lambda: wrote(), 8); assert wrote() == [[ME, "I'm not running on your Mac right now. I'll answer when I'm back."]]; server = run(); until(lambda: len(wrote()) == 3, 10); assert got[-1][:2] == (ME, "you there?") and wrote()[1:] == [[ME, "It's at nine."], [ME, "Bring a pencil."]]
    finally:
        p.terminate(); p.wait(3); server.should_exit = True; subprocess.run(["defaults", "delete", suite], capture_output=True)
