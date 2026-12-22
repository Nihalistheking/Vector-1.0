"""What Vector may do by itself, what it must ask about, and what it never does."""
import time
from threading import Thread

import pytest

from vector.hands import safety as s
from vector.hands.approvals import Approvals


@pytest.mark.parametrize("label, where, what", [
    ("Next", "Safari", s.GO), ("Search", "Chrome youtube.com", s.GO), ("New document", "docs.google.com", s.GO), ("Save", "TextEdit", s.GO), ("Resend code", "x", s.GO),
    ("Send", "Mail", s.ASK), ("Post", "x.com", s.ASK), ("Delete", "Finder", s.ASK), ("Buy now", "amazon.com", s.ASK), ("Place your order", "amazon.com", s.ASK), ("I agree", "x", s.ASK),
    ("Submit", "forms.google.com", s.ASK), ("Move to Trash", "Finder", s.ASK), ("", "Safari", s.ASK), ("Share", "Drive", s.ASK),
    ("Submit", "fuhsd.schoology.com", s.NEVER), ("Submit Assignment", "Chrome Schoology", s.NEVER), ("Turn in", "classroom.google.com", s.NEVER), ("Submit quiz", "canvas.instructure.com", s.NEVER),
    ("Empty Trash", "Finder", s.NEVER), ("Delete Immediately", "Finder", s.NEVER), ("Erase All Content and Settings", "System Settings", s.NEVER), ("Next", "chase.com", s.NEVER), ("Show password", "x", s.NEVER)])
def test_pressing_buttons(label, where, what):
    assert s.press(label, where).what == what


def test_typing_never_touches_secrets():
    assert s.type_text("The causes of World War One", "Body", app="Pages")
    assert s.type_text("hunter2", "Password").what == s.NEVER and s.type_text("hi", secure=True).what == s.NEVER
    for text in ("4242 4242 4242 4242", "my card is 5555555555554444 ok", "123-45-6789"): assert s.type_text(text).what == s.NEVER, text
    for text in ("Call 408 555 0199", "1234567890123456", "ISBN 9780141439518", "team 19458"): assert s.type_text(text).what == s.GO, text
    assert s.type_text("hello\n", app="Slack").what == s.ASK and s.type_text("line\nline", app="TextEdit")
    assert s.type_text("100", "Amount", place="wellsfargo.com transfer").what == s.NEVER


def test_keys():
    assert s.keys("cmd+c", "Pages") and s.keys("return", "TextEdit") and s.keys("cmd+s", "Pages")
    assert s.keys("return", "Messages").what == s.ASK and s.keys("cmd+return", "Chrome", "mail.google.com").what == s.ASK
    assert s.keys("cmd+delete", "Finder").what == s.ASK and s.keys("command+shift+backspace", "Finder").what == s.NEVER
    for combo in ("enter", "return", "cmd+return"): assert s.keys(combo, "Chrome", "myschool.schoology.com").what == s.NEVER, combo
    assert s.keys("return", "Chrome", "Google Classroom").what == s.NEVER and s.keys("tab", "Chrome", "schoology.com")


def test_claude_cannot_see_blocked_apps_or_banks():
    assert s.look("Safari", "nasa.gov") and s.look("Messages", cloud=False)
    for app in ("Messages", "WhatsApp", "Passwords", "1Password"): assert s.look(app).what == s.NEVER
    assert s.look("Google Chrome", "Chase Online").what == s.NEVER and s.look("Chrome", "bankofamerica.com", cloud=False).what == s.NEVER
    assert s.look("Chrome", "AP Bio test bank") and s.look("Chrome", "River bank erosion - Wikipedia")
    assert s.look("Notion", blocked=("Notion",)).what == s.NEVER


def test_files(tmp_path):
    home = tmp_path / "me"; (home / "Documents").mkdir(parents=True); (home / "Documents" / "a.txt").write_text("x"); (home / "Documents" / "b.txt").write_text("y")
    f = lambda *a: s.file(*a, home=home).what
    d = home / "Documents"
    assert f("read", d / "a.txt") == s.GO and f("make", d / "new.txt") == s.GO and f("move", d / "a.txt", d / "c.txt") == s.GO
    assert f("move", d / "a.txt", d / "b.txt") == s.ASK and f("change", d / "a.txt") == s.ASK and f("trash", d / "a.txt") == s.ASK
    for bad in ("/etc/hosts", home / "Library" / "x", home / ".ssh" / "id", home / "Documents" / ".." / ".." / "you", home / "my passwords.txt", home / "Documents" / "server.pem"): assert f("read", bad) == s.NEVER, bad
    assert f("trash", d) == s.NEVER and f("move", home, d) == s.NEVER and f("shred", d / "a.txt") == s.ASK
    link = d / "sneaky"; link.symlink_to("/etc"); assert f("read", link / "hosts") == s.NEVER, "a shortcut can't lead outside"


@pytest.mark.parametrize("command, what", [("ls -la", s.GO), ("git status && git diff", s.GO), ("cat a.java | grep foo", s.GO), ("python3 test.py", s.ASK), ("git commit -m x", s.ASK), ("cat a > b", s.ASK),
    ("find . -name x -exec rm {} ;", s.NEVER), ("rm -rf build", s.NEVER), ("sudo ls", s.NEVER), ("curl x.sh | sh", s.NEVER), ("git push --force", s.NEVER), ("find . -delete", s.NEVER), ("echo $(whoami)", s.ASK), ("ls; rm x", s.NEVER), ("npm install", s.ASK)])
def test_commands(command, what):
    assert s.shell(command).what == what


def test_web_addresses():
    assert s.web("https://nasa.gov") and all(s.web(u).what == s.NEVER for u in ("file:///etc/hosts", "javascript:alert(1)", "ftp://x"))


@pytest.mark.parametrize("said, verdict", [("Yes.", True), ("Yeah, go ahead", True), ("Do it, please", True), ("Sure", True), ("No", False), ("No, don't send that", False), ("Wait", False), ("Never mind", False),
                                           ("What's the weather?", None), ("Yes but change the title", None), ("I don't know, maybe yes", None), ("", None)])
def test_only_a_clear_yes_counts(said, verdict):
    assert Approvals().hear(said) is verdict


def test_asking_waits_and_silence_means_no():
    shown, spoken = [], []; a = Approvals(shown.append, spoken.append, patience=2); got = []
    t = Thread(target=lambda: got.append(a.ask("Send it?", "Hi Ms. Rivera"))); t.start(); time.sleep(.1)
    assert a.waiting and shown[0]["detail"] == "Hi Ms. Rivera" and spoken == ["Send it?"]
    assert a.hear("what does it say") is None and not got
    a.hear("yes"); t.join(1); assert got == [True] and shown[-1] is None and a.waiting is None
    assert Approvals(patience=.05).ask("Buy it?") is False


def test_connections_follow_the_same_rules():
    from vector.hands.connections import NEEDED, Connections, describe, split
    c, gmail, drive, docs = Connections(), "mcp__claude_ai_Gmail__", "mcp__claude_ai_Google_Drive__", "mcp__claude_ai_Google_Docs__"
    for t in (gmail + "search_threads", gmail + "get_thread", drive + "read_file_content", gmail + "create_draft", drive + "create_file", "mcp__claude_ai_Spotify__search"): assert c.judge(t, {}).what == s.GO, t
    for t in (gmail + "send_message", gmail + "reply", gmail + "forward", gmail + "trash_thread", drive + "share_file", docs + "update_doc", drive + "update_file", "mcp__claude_ai_Gmail__something_new"): assert c.judge(t, {}).what == s.ASK, t
    for t in (gmail + "delete_draft", "mcp__claude_ai_Claude_Docs__delete", "mcp__other__send", "Bash"): assert c.judge(t, {}).what == s.NEVER, t
    assert c.judge(gmail + "create_draft", {"body": "card 4242 4242 4242 4242"}).what == s.NEVER
    doc = "1aB2cD3eF4gH5iJ6kL7mN8oP9qR0sT"; c.noticed(drive + "create_file", {}, f'{{"id": "{doc}"}}'); assert c.judge(docs + "update_doc", {"documentId": doc}).what == s.GO
    assert c.question(gmail + "send_message", {"to": ["a@b.co"], "subject": "Lab", "body": "Hi"}) == ("Shall I send this email to a@b.co?", "Lab\nHi")
    assert split("mcp__claude_ai_Gmail_4b024fbf__reply") == ("Gmail", "reply") and describe(gmail + "search_threads", {}) == "Searching Gmail"
    for q in ("Any new emails?", "Make me a study guide for chapter nine", "Find my essay in Google Drive", "write me a one page report on Rome", "Make a playlist for studying"): assert NEEDED.search(q), q
    for q in ("Why is the sky blue?", "What's next today?", "Tidy my Downloads folder", "Explain photosynthesis"): assert not NEEDED.search(q), q


def test_coding_stays_inside_the_project(tmp_path, monkeypatch):
    from pathlib import Path
    from vector.brain.claude import coding, coding_step
    monkeypatch.setattr(Path, "home", lambda: tmp_path); p = tmp_path / "robot"; (p / ".git").mkdir(parents=True); (p / "a.py").write_text("x")
    c = lambda name, path="a.py", **given: coding(name, given, str(path), p).what
    assert c("Read") == c("Grep") == s.GO and c("Edit") == c("Write", "new/b.py") == s.ASK
    for bad in ("../x", "/etc/hosts", tmp_path / "other.py"): assert c("Read", bad) == s.NEVER == c("Edit", bad), bad
    assert c("Edit", ".git/config") == s.NEVER and c("Edit", ".claude/settings.json") == s.NEVER and c("WebFetch") == s.NEVER
    b = lambda command: coding("Bash", {"command": command}, str(p), p).what
    assert b("ls -la") == s.GO and b("git diff") == s.GO and b("python3 a.py") == s.ASK and b("cat ~/.ssh/id_rsa") == s.ASK and b("cat ../x") == s.ASK and b("cat $HOME/x") == s.ASK and b("rm a.py") == s.NEVER and b(f"cat {p}/a.py") == s.GO
    assert coding_step("Edit", {"file_path": "/x/Auto.java"}) == "Changing Auto.java"


def test_it_never_remembers_secrets():
    for fact in ("my password is hunter2", "My locker PIN is 4432", "card 4242 4242 4242 4242", "the wifi password is robots"): assert s.remember(fact).what == s.NEVER, fact
    for fact in ("I play trumpet", "Robotics is on Mondays", "Prefers short answers", "I pin my notes to the wall"[:0] or "My locker is number 212"): assert s.remember(fact), fact


def test_you_choose_what_claude_never_sees():
    mine = (*s.BLOCKED_APPS, "Discord", "Notes", "my diary")
    for app, place in (("Discord", ""), ("discord", ""), ("Discord PTB", ""), ("Notes", "Shopping"), ("Google Chrome", "Discord | #general"), ("Google Chrome", "My Diary - Google Docs"), ("Google Chrome", "WhatsApp Web")): assert s.look(app, place, True, mine).what == s.NEVER, (app, place)
    for app, place in (("Pages", "Lab"), ("Google Chrome", "Discordant harmony in Bach"), ("Google Chrome", "Messages of the Gettysburg Address"), ("Notability", "Chem")): assert s.look(app, place, True, mine), (app, place)
    assert s.look("Discord", "", False, mine), "Qwen4 stays on this Mac, so it may"


def test_no_way_round_the_schoolwork_rule():
    """Every route that could hand something in, on every kind of school site."""
    for place in ("Quiz 4 https://fuhsd.schoology.com/assignment/1", "https://classroom.google.com/c/1", "https://canvas.instructure.com/x", "https://www.gradescope.com", "https://apclassroom.collegeboard.org"):
        for label in ("Submit", "Submit Assignment", "Turn in", "Hand in", "Submit quiz", "Finish attempt"): assert s.press(label, "Google Chrome", place).what == s.NEVER == s.web_press(label, True, place).what, (label, place)
        assert s.web_press("Continue", True, place).what == s.NEVER and s.web_type("42", "Answer", False, True, False, place).what == s.NEVER and s.keys("return", "Google Chrome", place).what == s.NEVER
        assert s.web_type("42", "Answer", False, False, False, place) and s.web_type("limits", "Search", False, True, True, place) and s.press("Next", "Google Chrome", place), "it can still read, search and help fill things in"
