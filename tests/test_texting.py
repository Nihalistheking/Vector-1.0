import pytest

from vector.hands.mac import Trouble
from vector.hands.texting import People, aloud, wants_reading, wants_sending


@pytest.mark.parametrize("said, want", [
    ("Text Mom I'm on my way", ("Messages", "Mom", "I'm on my way")), ("Vector, text Alex that practice moved to five", ("Messages", "Alex", "Practice moved to five")),
    ("Send a message to Alex Chen saying see you at 6", ("Messages", "Alex Chen", "See you at 6")), ("Tell Dad I'm staying late by text", ("Messages", "Dad", "I'm staying late")),
    ("Let Mom know that I finished via text", ("Messages", "Mom", "I finished")), ("WhatsApp Alex did you finish the lab", ("WhatsApp", "Alex", "Did you finish the lab")), ("message my mom, dinner at 7?", ("Messages", "mom", "Dinner at 7?"))])
def test_sending(said, want): assert wants_sending(said) == want


def test_not_sending():
    for said in ("What's a text editor?", "Text me when it's done", "Tell me about Rome", "Tell Dad I said hi", "Message", "Why do people text so much?"): assert wants_sending(said) is None, said


def test_reading():
    for said in ("Any new texts?", "Read my messages", "Do I have any new messages", "Who texted me?", "Vector, check my texts"): assert wants_reading(said) == "", said
    assert wants_reading("What did Mom say?") == "mom" and wants_reading("What did Alex text me") == "alex"
    for said in ("Read my essay", "What does the text say about Rome?", "What did Lincoln say about slavery"): assert wants_reading(said) is None, said
    texts = [{"who": "Mom", "group": "", "text": "Dinner at 7?"}, {"who": "Coach", "group": "Robotics", "text": "Bring batteries."}]
    assert aloud(texts) == "Mom says, Dinner at 7?. Coach in Robotics says, Bring batteries.".replace("?.", "?.") and aloud(texts, "coach").startswith("Coach") and aloud([], "mom") == "Nothing from Mom lately." and aloud([]) == "No texts lately."


def test_it_never_guesses_who():
    book = [(["Mom", "Priya", "Priya B"], "+1 408 555 0100"), (["Alex", "Alex Chen"], "4085550101"), (["Alex", "Alex Diaz"], "4085550102"), (["Sam", "Sam Lee"], "4085550103")]
    p = People(lambda: book); assert p.find("mom") == ("Priya B", "+1 408 555 0100") and p.find("Alex Diaz")[1] == "4085550102" and p.find("Sam") == ("Sam Lee", "4085550103")
    with pytest.raises(Trouble, match="more than one Alex: Alex Chen or Alex Diaz"): p.find("Alex")
    with pytest.raises(Trouble, match="can't find Zoe"): p.find("Zoe")
