"""A Google Takeout export, made up here in the same shape as the real thing."""
import zipfile
from datetime import datetime, timedelta

import pytest

from vector.mind.takeout import Takeout, fits, own_words

NOW = datetime.now(); D = lambda days: (NOW - timedelta(days=days)).strftime("%a, %d %b %Y %H:%M:%S +0000")
def letter(labels, to, subject, body, days=10): return f"From 1@x Mon Jan 01 00:00:00 2026\r\nX-Gmail-Labels: {labels}\r\nDate: {D(days)}\r\nFrom: Me <me@example.com>\r\nTo: {to}\r\nSubject: {subject}\r\nContent-Type: text/plain; charset=\"utf-8\"\r\n\r\n{body}\r\n\r\n"
MAIL = (letter("Sent", '"Dr. Lin" <lin@example.edu>', "Summer research", "Dear Dr. Lin,\n\nI read your paper on sleep and memory and would love to help in your lab.\n\nOn Mon, Dec 1, 2026 at 9:00 AM Someone <a@b.c> wrote:\n> old words here") + letter("Inbox,Opened", "Me <me@example.com>", "Big sale", "Buy now, everything must go today only") +
        letter("Sent", "Coach <c@example.com>", "Practice", "I have the flu so I can't come to practice today, sorry about that") + letter("Sent", "Coach <c@example.com>", "Old", "This one is far too old to be read at all", 900) + letter("Sent,Important", "Zoe <z@example.com>", "Notebook", "Here are the pages for the engineering notebook.\n\nSent from my iPhone\n"))
ICS = f"BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nSUMMARY:Robotics practice\r\nDTSTART:{NOW:%Y%m}05T170000Z\r\nLOCATION:Room 12\\, Main St\r\nRRULE:FREQ=WEEKLY\r\nEND:VEVENT\r\nBEGIN:VEVENT\r\nSUMMARY:Ancient\r\nDTSTART:20150101\r\nEND:VEVENT\r\nEND:VCALENDAR"


@pytest.fixture
def export(tmp_path):
    p = tmp_path / "takeout-20261222T1-001.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("Takeout/archive_browser.html", "x"); z.writestr("Takeout/Mail/All mail Including Spam and Trash.mbox", MAIL); z.writestr("Takeout/Calendar/me.ics", ICS)
        z.writestr("Takeout/Drive/School/Gatsby essay.txt", "The green light stands for a dream that keeps moving away from him. " * 5); z.writestr("Takeout/Drive/my passwords.txt", "secret " * 40); z.writestr("Takeout/Drive/photo.jpg", "x" * 100)
    return p


def test_it_knows_an_export_when_it_sees_one(export, tmp_path):
    assert fits(export) and not fits(tmp_path / "nothing.zip"); other = tmp_path / "homework.zip"
    with zipfile.ZipFile(other, "w") as z: z.writestr("a.txt", "x")
    assert not fits(other); (tmp_path / "bad.zip").write_text("nope"); assert not fits(tmp_path / "bad.zip")
    folder = tmp_path / "Takeout 2"; (folder / "Drive").mkdir(parents=True); assert fits(folder) and not fits(tmp_path)


def test_only_your_own_recent_words_are_kept(export, tmp_path):
    t = Takeout(tmp_path / "b"); assert t.add(export) == {"documents": 1, "emails": 2, "events": 1}
    pieces = {p.id.split(":")[0] + p.source: p for p in t.pieces()}; mail = pieces["googlemail"].text(); assert "To Dr. Lin," in mail and "sleep and memory" in mail and "engineering notebook" in mail
    assert not any(w in mail for w in ("old words", "Big sale", "flu", "far too old", "Sent from my", "@"))
    assert "Robotics practice, at Room 12, Main St (repeats)" in pieces["googlecalendar"].text() and "Ancient" not in pieces["googlecalendar"].text()
    essay = pieces["takeoutdrive"]; assert essay.title == "Gatsby essay" and "green light" in essay.text() and len([p for p in t.pieces()]) == 3
    assert [(s["name"], s["branch"]) for s in essay.seeds] == [("School", "School"), ("Gatsby essay", "School")] and essay.file == "https://drive.google.com/drive/search?q=Gatsby%20essay", "it's on the map straight away, and opens in Drive"
    assert t.add(export)["emails"] == 2 and len(list(t.pieces())) == 3, "dropping it twice changes nothing"; export.unlink(); assert [p.source for p in t.pieces()] == ["calendar", "mail"]


def test_an_unzipped_one_works_too(export, tmp_path):
    zipfile.ZipFile(export).extractall(tmp_path / "takeout-open"); t = Takeout(tmp_path / "b2"); assert fits(tmp_path / "takeout-open") and t.add(tmp_path / "takeout-open")["emails"] == 2 and any("green light" in p.text() for p in t.pieces())


def test_own_words(): assert own_words("Hi!\n\nFrom: Bob\nTo: me\nold") == "Hi!" and own_words("a\n> b\nc") == "a\nc" and own_words("Just this.") == "Just this."
