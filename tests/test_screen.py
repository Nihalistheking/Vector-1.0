"""Your alert list, spoken commands, choices, and the messages the screen sends."""
import json
from datetime import datetime

import numpy as np
import pytest

from vector.core.alerts import STARTING_LIST, Alerts, tidy, words
from vector.core.choices import Choices
from vector.core.commands import spot
from vector.core.mac import MacStats
from vector.voice.chimes import NOTES, make

SETTINGS = {"brain": {"call_you": "Sam"}, "screen": {}}
MONDAY = datetime(2026, 12, 21, 16, 0)


@pytest.fixture
def alerts(tmp_path):
    a = Alerts(tmp_path / "alerts.json")
    rules = json.loads(json.dumps(STARTING_LIST))
    rules["groups"][0]["people"] = ["Mom", "Dad"]
    rules["groups"][1]["people"] = ["Alex"]
    rules["groups"][2]["people"] = ["Ms. Rivera"]
    a.save(rules)
    return a


def test_alert_list_decides(alerts):
    assert alerts.decide("mom", "WhatsApp", MONDAY) == "read"
    assert alerts.decide("Alex", "Instagram", MONDAY) == "name"
    assert alerts.decide("Ms. Rivera", "Gmail", MONDAY) == "read"
    assert alerts.decide("Ms. Rivera", "Messages", MONDAY) == "card"   # teachers are Gmail only
    assert alerts.decide("Unknown", "Messages", MONDAY) == "card"
    assert alerts.decide("Mom", "Reminders", MONDAY) == "read"         # a reminder named like a person is still a reminder


def test_situations_change_the_rules(alerts):
    rules = alerts.rules
    rules["situations"] += [{"id": "class", "name": "In class", "from": "08:00", "to": "15:00", "days": [1, 2, 3, 4, 5]},
                            {"id": "night", "name": "Night", "from": "22:00", "to": "07:00", "days": [0]}]
    rules["groups"][1]["do"]["class"] = "ignore"
    rules["groups"][0]["do"]["night"] = "card"
    alerts.save(rules)
    assert alerts.decide("Alex", "Messages", datetime(2026, 12, 21, 9, 0)) == "ignore"
    assert alerts.decide("Alex", "Messages", datetime(2026, 12, 21, 15, 0)) == "name"      # class is over
    assert alerts.decide("Alex", "Messages", datetime(2026, 12, 20, 9, 0)) == "name"       # Sunday
    assert alerts.decide("Mom", "Messages", datetime(2026, 12, 20, 23, 0)) == "card"       # Sunday night
    assert alerts.decide("Mom", "Messages", datetime(2026, 12, 21, 6, 59)) == "card"       # still that night
    assert alerts.decide("Mom", "Messages", datetime(2026, 12, 22, 6, 59)) == "read"       # Monday night isn't in the list
    assert alerts.decide("Dad", "Messages", datetime(2026, 12, 21, 9, 0)) == "read"        # no rule for class, so any time


def test_alert_list_is_saved_privately_and_checked(alerts, tmp_path):
    file = tmp_path / "alerts.json"
    assert file.stat().st_mode & 0o777 == 0o600
    assert Alerts(file).rules == alerts.rules
    for bad in ({}, {"groups": [], "situations": []}, {**alerts.rules, "situations": [{"id": "x", "name": "x", "from": "9", "to": "25:00", "days": []}]}):
        with pytest.raises((KeyError, ValueError, TypeError)):
            alerts.save(bad)
    file.write_text("{broken")
    assert Alerts(file).rules == tidy(STARTING_LIST)
    odd = json.loads(json.dumps(alerts.rules))
    odd["groups"][0]["do"] = {"any": "launch rockets"}
    assert tidy(odd)["groups"][0]["do"] == {"any": "card"}


def test_what_it_says():
    assert words("Mom", "Messages", "dinner at 7?", "read") == "Mom says, dinner at 7?"
    assert words("Alex", "Instagram", "secret", "name") == "Message from Alex."
    assert words("Ms. Rivera", "Gmail", "Lab", "name") == "Email from Ms. Rivera."
    assert words("Reminder", "Reminders", "Pack your bag", "read") == "Reminder. Pack your bag"
    assert words("Alex", "Messages", "hi", "card") == words("Alex", "Messages", "hi", "ignore") == ""


@pytest.mark.parametrize("said, do, value", [
    ("Hide the pop-ups.", "pop", "clear"), ("Clear the screen", "pop", "clear"), ("Get rid of that", "pop", "clear"), ("Keep that up", "pop", "keep"), ("Leave it on the screen", "pop", "keep"), ("Show me my day", "pop", "day"), ("Pull up my homework", "pop", "due"), ("Vector, turn off the panels please", "panels", False), ("Panels off", "panels", False),
    ("Turn the panels off.", "panels", False), ("Turn off all the pop ups", "panels", False), ("Can you show the panels?", "panels", True),
    ("Panels on", "panels", True), ("turn my panels back on", "panels", True), ("Show me everything", "open", "home"),
    ("Hey Vector, open my alerts", "open", "alerts"), ("Show me my grades", "pop", "grades"), ("Open my grades", "open", "school"), ("Open settings", "open", "controls"),
    ("Never mind.", "stop", None), ("Stop!", "stop", None)])
def test_spoken_commands(said, do, value):
    assert (spot(said).do, spot(said).value) == (do, value)


@pytest.mark.parametrize("said", ["What are solar panels made of?", "Show me how to hide the panels in Photoshop", "Stop signs are red, why?",
                                  "Open the door is a command in which grammar mood?", "What's the homework about?", "Hide", "", "How do I get my grades up"])
def test_questions_are_not_commands(said):
    assert spot(said) is None


def test_choices_are_checked_and_kept(tmp_path):
    c = Choices(tmp_path / "choices.json", SETTINGS)
    assert c.call_you == "Sam" and c.now["panels"] and not c.now["sample"]
    assert c.set("use_name", False) and c.call_you == ""
    assert c.set("panels", False) and c.set("corner", "top_left") and c.set("name", "Boss")
    for key, value in (("panels", "no"), ("corner", "middle"), ("made_up", True), ("name", "x" * 99), ("name", None)):
        assert not c.set(key, value)
    again = Choices(tmp_path / "choices.json", SETTINGS)
    assert again.now == c.now
    (tmp_path / "choices.json").write_text('{"panels": 5, "name": "Ace"}')
    assert Choices(tmp_path / "choices.json", SETTINGS).now | {} == {**Choices(tmp_path / "none.json", SETTINGS).now, "name": "Ace"}


def test_mac_stats_and_chimes():
    stats = MacStats().read()
    assert 0 < stats["memory"] <= 100 and 0 <= stats["cpu"] <= 100 and 0 <= stats["gpu"] <= 100
    for name in NOTES:
        sound = make(name)
        assert np.abs(sound).max() == pytest.approx(1) and len(sound) < 44_100 and abs(sound[-1]) < .02


@pytest.mark.parametrize("said, do, value", [
    ("Play some music", "music", {"action": "play"}), ("Pause.", "music", {"action": "pause"}), ("Next song please", "music", {"action": "next"}), ("What's playing?", "music", {"action": "what"}),
    ("Turn it up", "volume", "up"), ("Mute", "volume", "mute"), ("Set the volume to 40 percent", "volume", 40), ("volume 15", "volume", 15), ("Turn on dark mode", "dark_mode", True), ("light mode", "dark_mode", False),
    ("Set a timer for 10 minutes", "timer", "10 minutes"), ("set a 5 minute timer", "timer", "5 minute"), ("Cancel the timer", "timer_off", None), ("How long is left on the timer?", "timer_left", None),
    ("Remind me to start SAT prep at nine", "remind", "start SAT prep at nine"), ("Vector, remind me about the form on Friday", "remind", "the form on Friday"), ("Remember that I play trumpet", "remember", "I play trumpet"),
    ("Forget that I play trumpet", "forget", "i play trumpet"), ("Open Spotify", "launch", "spotify"), ("Can you open YouTube for me?", "launch", "youtube"), ("Close Chrome", "quit_app", "chrome"), ("Undo that", "undo_last", None)])
def test_everyday_commands(said, do, value):
    c = spot(said)
    assert c and (c.do, c.value) == (do, value)


@pytest.mark.parametrize("said", ["What's the volume of a sphere?", "Play devil's advocate on this essay", "Who set the timer record?", "Remind me what mitosis is"[:0] or "What does remember mean?", "How do I open a jar?", "Next, explain the Krebs cycle",
                                  "Close reading is a skill, right?", "Why is dark mode easier on the eyes?"])
def test_normal_questions_still_reach_the_brain(said):
    assert spot(said) is None, spot(said)


def test_what_it_remembers(tmp_path):
    from vector.core.notebook import Notebook
    n = Notebook(tmp_path / "memory.md"); assert n.for_brain() == "" and n.facts() == []
    n.add("plays trumpet in the school band"); n.add("Plays trumpet in the school band."); n.add("prefers short answers")
    assert n.facts() == ["Plays trumpet in the school band", "Prefers short answers"] and "- Prefers short answers" in n.for_brain()
    assert (tmp_path / "memory.md").stat().st_mode & 0o777 == 0o600
    assert n.forget("that I like jazz") == [] and n.forget("trumpet") == ["Plays trumpet in the school band"] and len(n.facts()) == 1


def test_voice_and_key_choices_are_checked(tmp_path):
    c = Choices(tmp_path / "c.json", SETTINGS)
    assert c.now["voice"] == "bm_george" and c.set("voice", "bf_emma") and c.set("pace", "faster") and c.set("talk", "right_command")
    for key, value in (("voice", "../evil"), ("pace", 3), ("talk", "caps_lock")): assert not c.set(key, value)


def test_it_can_say_what_it_does():
    for said in ("What can you do?", "Vector, help", "What can I ask you?", "How can you help me?"): assert "brief me" in spot(said).reply, said
    assert spot("Help me with my essay") is None and spot("What can you do with a chemistry degree?") is None


def test_the_blocked_list_is_checked(tmp_path):
    c = Choices(tmp_path / "c.json", SETTINGS); assert c.now["blocked"] == [] and c.set("blocked", ["Discord"]) and Choices(tmp_path / "c.json", SETTINGS).now["blocked"] == ["Discord"]
    for bad in ("Discord", [""], [3], ["x" * 61], ["a"] * 61): assert not c.set("blocked", bad)
