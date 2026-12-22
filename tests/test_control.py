"""Controlling the Mac, with nothing real touched."""
from types import SimpleNamespace as Bag

import pytest

from vector.hands import control
from vector.hands.mac import Trouble


@pytest.fixture
def front(monkeypatch):
    now = Bag(app="TextEdit", place="Notes", pid=1); monkeypatch.setattr(control.screen, "peek", lambda *a: now); monkeypatch.setattr(control, "_spot", lambda x, y: (x, y)); return now


def test_menu_names_match_the_way_people_say_them(): assert control.same("Export as PDF…", "export as pdf") and control.same("Save", "Save") and not control.same("Save As…", "Save") and not control.same("Quit", "") and control.SPLIT.split("File > Export → PDF") == ["File", "Export", "PDF"]


def test_menus_follow_the_same_rules_as_buttons(front):
    tools = {t.name: t for t in control.tools(Bag(blocked=lambda: ()))}; may = lambda path: tools["choose_menu"].judge(path=path, cloud=True).what
    assert may("File > Export as PDF") == "go" and may("Finder > Empty Trash") == "never" and may("Message > Send") == "ask" and tools["run_shortcut"].judge(name="x", cloud=True).what == "ask" and tools["new_note"].judge(title="x", words="card 4242 4242 4242 4242", cloud=True).what == "never"


def test_it_asks_when_it_cant_tell_what_a_click_would_do(front, monkeypatch):
    label = [""]; monkeypatch.setattr(control, "_under", lambda x, y: label[0]); may = lambda: control.may_click(5, 5).what; assert may() == "go"
    front.app, front.place = "Google Chrome", "Quiz https://app.schoology.com/x"; assert may() == "ask"; label[0] = "Submit"; assert may() == "never"; front.place = "Inbox https://mail.example.com"; label[0] = "Send"; assert may() == "ask"
    for app in ("SecurityAgent", "UserNotificationCenter", "Vector"):
        for words in ("Allow", "", "OK"): front.app, front.place, label[0] = app, "", words; assert may() == "never", (app, words)


def test_tabs_are_listed_without_banks(monkeypatch):
    monkeypatch.setattr(control, "script", lambda s: "1.1\tBio notes\thttps://www.docs.example/x\n1.2\tChase Online Banking\thttps://chase.com\n"); assert control.tabs() == "1.1: Bio notes (docs.example/x)"
    with pytest.raises(Trouble): control.tab("three")


def test_a_note_cant_carry_code_into_notes(monkeypatch): said = []; monkeypatch.setattr(control, "script", said.append); control.note("A <b>", "one\n<script>"); assert "&lt;b>" in said[0] and "<script>" not in said[0]
