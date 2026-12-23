"""The second brain, with made-up notes in a throwaway folder."""
import os
from datetime import date
from pathlib import Path

import pytest

from vector.mind.find import Finder, words
from vector.mind.mind import Mind
from vector.mind.notes import Fact, Note, parse, tidy_name
from vector.mind.taste import never


@pytest.fixture
def mind(tmp_path):
    m = Mind(tmp_path / "brain")
    m.learn([{"name": "Chemistry", "kind": "class", "branch": "School", "about": "Junior year chemistry with Ms. Rivera.", "facts": ["Limiting reactants quiz is on Friday", "The titration lab report is due January 8"], "links": ["Ms. Rivera"]},
             {"name": "Ms. Rivera", "kind": "person", "facts": ["Teaches chemistry and likes neat lab notebooks"]},
             {"name": "Path following", "kind": "topic", "branch": "Robotics", "facts": ["The robot drifts at high speed", "Heading PID was tuned to 0.8"], "links": [{"to": "Eli", "how": "wrote the code"}]},
             {"name": "Eli", "kind": "person", "facts": ["Codes for the robotics team", "Plays guitar"]},
             {"name": "Gatsby essay", "branch": "School", "about": "An essay on the American Dream in The Great Gatsby.", "facts": ["The thesis is about the green light"]},
             {"name": "Grandma", "kind": "person", "facts": ["Her birthday is March 4"]}], "said", "2026-12-20")
    return m


def test_notes_survive_the_trip_to_a_file_and_back():
    n = Note("Path following", "topic", "Robotics", "How it follows a path. Two sentences.", [Fact("Tuned (twice) to 0.8", "2026-12-20", "mac"), Fact("No date", "", "said")], {"Eli": "wrote the code", "Drive code": ""}, ["Pathing", "Auto"], "2026-12-01", "2026-12-20", "~/x.pdf")
    assert parse(n.text(), n.name) == n
    byhand = parse("# Anything\n\nJust words I typed.\n\n## What I know\n- a plain fact\n\n## Linked\n- [[Eli|my friend]]\n", "Anything"); assert (byhand.about, byhand.facts[0].text, byhand.links) == ("Just words I typed.", "a plain fact", {"Eli": ""})
    assert tidy_name('a/b: "c" [[d]]') == "a b c d" and tidy_name("  ") == "Untitled" and tidy_name("../../etc/passwd") == "etc passwd" and len(tidy_name("x" * 200)) == 78


@pytest.mark.parametrize("asked, first", [("What's coming up in chem?", "Chemistry"), ("why does our bot swerve when it goes fast", "Path following"), ("who do I know that makes music?", "Eli"), ("what was my English paper on the Gatsby book", "Gatsby essay"),
                                          ("when is my grandmother's bday", "Grandma"), ("who teaches chemistry", "Ms. Rivera"), ("heading tuning", "Path following"), ("lab reports due", "Chemistry")])
def test_it_finds_the_right_note(mind, asked, first): assert mind.search(asked)[0][0].name == first, [(n.name, round(s, 1)) for n, s in mind.search(asked)]


def test_it_finds_nothing_when_theres_nothing(mind): assert mind.search("how do volcanoes erupt") == [] and mind.search("") == [] and words("the of and") == [] and Finder().search("x") == []


def test_learning_joins_up_instead_of_repeating(mind):
    before = len(mind); mind.learn([{"name": "chemistry", "facts": ["There is a limiting reactants quiz on Friday", "Seat is by the window"], "links": ["Gatsby essay"]}], "school", "2026-12-22")
    c = mind.get("CHEMISTRY"); assert len(mind) == before and [f.text for f in c.facts][-1] == "Seat is by the window" and len(c.facts) == 3 and c.facts[-1].source == "school" and c.seen == "2026-12-22" and set(c.links) == {"Ms. Rivera", "Gatsby essay"}
    assert mind.around(mind.get("Ms. Rivera")) == {"Chemistry": ""} and mind.get("Eli").branch == "People" and mind.branches()["School"] == 3


def test_changes_you_make_by_hand_count(mind, tmp_path):
    p = tmp_path / "brain" / "People" / "Eli.md"; assert p.exists(); p.write_text(p.read_text().replace("Plays guitar", "Plays the cello")); import os; os.utime(p, (1, 1))
    (tmp_path / "brain" / "Ideas").mkdir(exist_ok=True); (tmp_path / "brain" / "Ideas" / "Kite camera.md").write_text("A camera on a kite, linked to [[Eli]].\n")
    assert mind.reload() == 2 and mind.search("cello")[0][0].name == "Eli" and mind.search("kite")[0][0].name == "Kite camera" and mind.reload() == 0
    p.unlink(); assert mind.reload() == 1 and mind.get("Eli") is None and len(Mind(tmp_path / "brain")) == len(mind)


@pytest.mark.parametrize("text, why", [("I have the flu this week", "health"), ("Mom was diagnosed with asthma", "health"), ("Has a dentist appointment on Tuesday", "health"), ("Alex has anxiety about tests", "health"), ("He takes medication", "health"), ("My therapist said to rest", "health"),
    ("The new laptop cost $900", "money"), ("Alex owes me 20 bucks", "money"), ("Gets an allowance every week", "money"), ("They can't afford the trip", "money"), ("Paid by Venmo", "money"), ("Sam and Jo broke up", ""), ("Had an argument with Dad", ""), ("Mia hates Leo", ""),
    ("There's a rumor about the coach", ""), ("Got detention on Monday", ""), ("The wifi password is robots", "secret"), ("card 4242 4242 4242 4242", "secret"), ("Logs in to Chase online banking", "money"), ("Mia hates Leo because he owes her $40", "money"), ("Fought with Dad, then got the flu", "health"),
    ("Studied how vaccines work", ""), ("Wants an internship in a medical lab", ""), ("The essay's argument is about free will", ""), ("Interested in depression-era history", ""), ("Reading about cancer cells for biology", ""), ("The Great Depression caused bank failures", ""), ("Learned about supply, demand and price in economics", ""),
    ("Promised to send Alex the lab data by Friday", ""), ("The robot fights friction at the wheels", ""), ("Volunteers at the hospital on Saturdays", ""), ("Wrote about how the immune system fights the flu virus", ""), ("Dr. Lin runs a sleep lab", "")])
def test_what_it_never_saves(text, why): assert never(text) == why


def test_private_things_never_reach_the_files(mind, tmp_path):
    mind.learn([{"name": "Sam", "kind": "person", "about": "Has the flu", "facts": ["Sam and Jo broke up", "Likes chess"], "links": [{"to": "Chess club", "how": "owes them $5"}]}, {"name": "Mom's surgery", "facts": ["It's on Monday"]}, {"name": "x", "facts": []}])
    s = mind.get("Sam"); assert s.about == "" and [f.text for f in s.facts] == ["Sam and Jo broke up", "Likes chess"] and s.links == {"Chess club": ""}
    everything = "".join(p.read_text() for p in (tmp_path / "brain").rglob("*.md")); assert not any(w in everything for w in ("flu", "$5"))


def test_pruning_waits_30_days_and_can_be_undone(mind):
    n = len(mind); assert mind.prune(["Eli"], date(2026, 12, 1)) == ["Eli"] and mind.get("Eli") is None and mind.search("guitar") == [] and len(mind) == n - 1
    assert mind.restore([mind.pruned()[0]["file"]]) == ["Eli"] and mind.search("guitar")[0][0].name == "Eli" and mind.pruned() == []
    gone = mind.prune(["School"], date(2026, 12, 1)); assert set(gone) == {"School", "Chemistry", "Gatsby essay"} and "School" not in mind.branches() and mind.prune(["You", "nobody"]) == []
    trashed = []; assert mind.sweep(trashed.append, date(2026, 12, 20)) == 0 and mind.sweep(trashed.append, date(2027, 1, 2)) == 3 and [Path(t).name for t in trashed] == ["Pruned from my second brain, 2026-12-01"] and len(list(Path(trashed[0]).iterdir())) == 3 and mind.pruned() == []


def test_it_joins_a_pruned_note_with_what_it_has_learned_since(mind):
    mind.prune(["Eli"]); mind.learn([{"name": "Eli", "kind": "person", "facts": ["Moved to the build team"]}]); mind.restore([mind.pruned()[0]["file"]])
    assert {f.text for f in mind.get("Eli").facts} == {"Codes for the robotics team", "Plays guitar", "Moved to the build team"}


def test_it_only_suggests_what_makes_sense_to_prune(mind, tmp_path):
    mind.learn([{"name": "Old idea", "branch": "Ideas", "facts": ["A thing nobody mentioned again"]}], "said", "2025-06-01"); mind.learn([{"name": "Lost file", "kind": "file", "branch": "School", "about": "Notes on rivers and their many deltas", "file": str(tmp_path / "gone.pdf")}])
    why = {x["name"]: x["why"] for x in mind.worth_pruning(date(2026, 12, 22))}; assert why["Lost file"] == "Its file is gone." and "months" in why["Old idea"] and "Chemistry" not in why and "You" not in why


def test_the_map_connects_everything_to_you(mind):
    g = mind.graph(); names = [n["name"] for n in g["nodes"]]; assert names[0] == "You" and g["nodes"][0]["kind"] == "me" and len(names) == len(mind) + 1
    reach, todo = {0}, [0]
    while todo:
        i = todo.pop()
        for a, b in g["links"]:
            for x, y in ((a, b), (b, a)):
                if x == i and y not in reach: reach.add(y); todo.append(y)
    assert len(reach) == len(names), "nothing floats off on its own"; d = mind.details("eli"); assert d["facts"][0]["when"] == "December 20, 2026" and d["links"] == {"Path following": "wrote the code"}


def test_branches_stay_few_enough_to_read(mind):
    for i in range(40): mind.learn([{"name": f"Thing {i}", "branch": f"Zone{chr(97 + i % 26)}{i}", "facts": [f"number {i} is here"]}])
    assert len(mind.branches()) <= 17 and mind._branch("school stuff") == "School"


def test_a_question_gets_the_notes_it_needs_and_no_more(mind):
    from vector.mind.recall import MAYBE, recall
    mind.learn([{"name": "Priya", "kind": "person", "about": "A friend from biology.", "facts": ["You promised to send Priya your half of the poster by Thursday"]}])
    for asked, has in (("what do I owe people right now", "half of the poster"), ("who plays an instrument", "") , ("who do I know that plays music", "guitar"), ("when's the chem quiz", "Friday"), ("tell me about Eli", "robotics team")): assert has in recall(mind, asked), (asked, recall(mind, asked))
    for asked in ("why is the sky blue", "what's the capital of Peru", "explain how volcanoes work", "translate good morning into French"): assert recall(mind, asked) == "", (asked, recall(mind, asked))
    lost = recall(mind, "what should I do about my kayak"); assert "What's in it: " in lost and "School: Chemistry" in lost, "it says what there is, so Claude knows where to look"
    assert "Friday" in recall(mind, "class test exam grade", sure=MAYBE) and len(recall(mind, "tell me everything about me and my life")) > 40 and recall(Mind(mind.shelf.folder / "empty"), "what do I owe") == ""


def test_what_came_from_texts_can_be_held_back_from_claude(tmp_path):
    """You can stop Claude using notes made from texts. Nothing from them may slip through: not a fact, a summary, a name or a link."""
    from vector.mind.recall import MAYBE, recall
    m = Mind(tmp_path / "b"); m.learn([{"name": "Robotics", "kind": "topic", "branch": "Projects", "about": "Your robotics team.", "facts": ["The robot weighs forty pounds"], "links": ["Sam", "Eli"]}, {"name": "Eli", "kind": "person", "facts": ["Eli codes for robotics"]}], "mac", "2026-12-01")
    m.learn([{"name": "Sam", "kind": "person", "about": "Sam is moving to Ohio.", "facts": ["Sam wants to quit robotics"], "links": ["Robotics"]}, {"name": "Robotics", "facts": ["Practice is secretly at the park"]}], "texts", "2026-12-20")
    everything = recall(m, "tell me about robotics", sure=MAYBE); assert all(w in everything for w in ("Ohio", "quit", "park", "forty", "Eli"))
    for asked in ("tell me about robotics", "who is Sam", "what about Ohio", "tell me about me", "what should I do about my kayak"):
        held = recall(m, asked, sure=MAYBE, leave=("texts",)); assert not any(w in held for w in ("Sam", "Ohio", "quit", "park")), (asked, held)
    assert "forty" in recall(m, "robotics", sure=MAYBE, leave=("texts",)) and "Eli" in recall(m, "robotics", sure=MAYBE, leave=("texts",))
    again = Mind(tmp_path / "b"); assert again.get("Sam").about_from == "texts" and "Sam" not in recall(again, "who is Sam", sure=MAYBE, leave=("texts",)), "it's still known after closing Vector"


def test_newer_facts_win_when_two_fit_equally(tmp_path):
    from vector.mind.recall import recall
    m = Mind(tmp_path / "b")
    for i in range(1, 10): m.learn([{"name": "Chess club", "kind": "topic", "branch": "School", "facts": [f"Meeting {i} was about opening {i}"]}], "said", f"2026-0{i}-01")
    assert len(m.get("chess club").facts) == 9; said = recall(m, "chess club"); assert "2026-09-01" in said and "2026-01-01" not in said and said.index("2026-09-01") < said.index("2026-08-01")


def test_a_change_is_news_and_a_repeat_is_not(tmp_path):
    from vector.mind.find import alike
    for new, old in (("Robotics practice moved to 5 PM on Thursday", "Robotics practice moved to 5 PM on Tuesday"), ("The essay is due January 12", "The essay is due January 9"), ("Practice is at 5 PM in the big gym", "Practice is at 6 PM in the big gym"), ("You no longer play trumpet in the school band", "You play trumpet in the school band"),
                     ("Zoe is the driver for the spring competition team", "Eli is the driver for the spring competition team"), ("You want to learn rock climbing this winter", "You want to learn rock climbing this summer"), ("Priya can't come to the poster session", "Priya can come to the poster session"), ("Dinner is at 7 pm", "Dinner is at 7 am"), ("你喜欢下棋", "你喜欢唱歌")): assert not alike(new, old), (new, old)
    for new, old in (("The essay is due January 9", "The essay is due on January 9, in English 10"), ("You play the trumpet", "you play trumpet"), ("Eli codes for robotics.", "Eli codes for the robotics team"), ("José likes chess", "Jose likes chess")): assert alike(new, old), (new, old)
    m = Mind(tmp_path / "b"); say = lambda *f: m.learn([{"name": "Essay", "facts": list(f)}], "said", "2026-12-01"); say("The essay is due January 9"); say("The essay is due January 9 at noon in English 10"); assert [f.text for f in m.get("essay").facts] == ["The essay is due January 9 at noon in English 10"], "the fuller one takes its place"
    say("The essay is due January 12"); assert len(m.get("essay").facts) == 2, "a moved date is kept"
    m.learn([{"name": "José", "kind": "person", "facts": ["Plays the drums"]}, {"name": "国际象棋", "facts": ["每周三下棋"]}]); assert m.search("jose")[0][0].name == "José" and m.search("国际象棋")[0][0].name == "国际象棋"


def test_what_a_changed_file_no_longer_says_goes(tmp_path):
    m = Mind(tmp_path / "b"); kept = []; m.learn([{"name": "Recital", "facts": ["The recital is on January 5", "It's on Main Street"]}], "calendar", kept=kept); assert kept == [("Recital", "The recital is on January 5"), ("Recital", "It's on Main Street")]
    assert m.unlearn([kept[0], ("Nobody", "x")]) == 1 and [f.text for f in m.get("recital").facts] == ["It's on Main Street"] and m.unlearn([kept[0]]) == 0
    m.unlearn([kept[1]]); assert m.worth_pruning()[0]["why"] == "There's nothing left in it."
    old = tmp_path / "old.txt"; old.write_text("x"); m.learn([{"name": "Lab", "kind": "file", "file": str(old)}]); m.learn([{"name": "Lab", "file": str(tmp_path / "copy.txt")}]); assert m.get("lab").file == str(old), "a copy changes nothing"
    old.unlink(); m.learn([{"name": "Lab", "file": str(tmp_path / "new.txt")}]); assert m.get("lab").file.endswith("new.txt"), "a moved file is followed"


def test_what_you_prune_never_grows_back_by_itself(tmp_path):
    m = Mind(tmp_path / "b"); m.learn([{"name": "Eli", "kind": "person", "facts": ["Codes for robotics"]}, {"name": "Zoe", "kind": "person", "facts": ["Drives the robot"]}], "texts"); m.prune(["Eli"]); assert m.gone("eli") and not m.gone("zoe")
    again = Mind(tmp_path / "b"); again.learn([{"name": "Eli", "kind": "person", "facts": ["Likes chess"]}], "texts"); assert again.get("Eli") is None, "reading about it again doesn't bring it back, even after closing Vector"
    again.learn([{"name": "Eli", "kind": "person", "facts": ["Is my lab partner"]}], "said"); assert again.get("Eli") and not again.gone("Eli"), "but telling it yourself does"
    again.prune(["Zoe"]); again.restore(again.pile()[0]["files"]); assert again.get("Zoe") and not again.gone("Zoe")


def test_a_cut_branch_is_one_thing_in_the_pile_and_all_of_it_comes_back(tmp_path):
    m = Mind(tmp_path / "b"); m.learn([{"name": f"Lab {i}", "branch": "School", "facts": [f"Lab {i} was about acid {i}"]} for i in range(300)] + [{"name": "Kite", "branch": "Ideas", "facts": ["Build a kite"]}])
    m.prune(["Lab 7"]); assert len(m.prune(["School"])) == 300; pile = m.pile(); assert [(g["name"], g["notes"]) for g in pile] == [("School", 299), ("Lab 7", 1)] and len(pile[0]["files"]) == 300
    m.learn([{"name": "Lab 400", "branch": "School", "facts": ["A new one"]}], "mac"); assert m.get("Lab 400") and m.get("School"), "new things can still grow there"
    assert len(m.restore(pile[0]["files"])) == 300 and len(m) == 303 and [g["name"] for g in m.pile()] == ["Lab 7"] and m.get("Lab 7") is None, "what was cut before stays cut"


def test_a_folder_named_like_a_branch_doesnt_break_it(tmp_path):
    m = Mind(tmp_path / "b"); m.learn([{"name": "School", "kind": "topic", "branch": "School", "file": "~/Documents/School"}, {"name": "Essay", "kind": "file", "branch": "School", "file": "~/Documents/School/Essay.docx", "links": ["School"]}], "mac")
    assert m.get("School").kind == "branch" and m.branches() == {"School": 2}; g = m.graph(); at = {n["name"]: i for i, n in enumerate(g["nodes"])}; assert sorted(map(sorted, g["links"])) == sorted([[0, at["School"]], sorted([at["School"], at["Essay"]])])


def test_reading_a_file_settles_where_it_belongs(tmp_path):
    m = Mind(tmp_path / "b"); m.learn([{"name": "Draft 3", "kind": "file", "branch": "Files", "file": "~/Documents/Draft 3.docx"}], "mac"); assert m.get("Draft 3").branch == "Files"
    m.learn([{"name": "Draft 3", "kind": "file", "branch": "School", "about": "An essay on Gatsby.", "file": "~/Documents/Draft 3.docx"}], "mac"); assert m.get("Draft 3").branch == "School" and not (tmp_path / "b" / "Files" / "Draft 3.md").exists() and Mind(tmp_path / "b").get("Draft 3").about == "An essay on Gatsby."


def test_looking_for_changes_opens_only_what_changed(tmp_path, monkeypatch):
    from vector.mind import mind as module
    m = Mind(tmp_path / "b"); m.learn([{"name": f"Note {i}", "branch": "Ideas", "facts": [f"Idea {i}"]} for i in range(50)]); opened = []; real = module.parse; monkeypatch.setattr(module, "parse", lambda text, name: opened.append(name) or real(text, name))
    assert m.reload() == 0 and opened == []; p = tmp_path / "b" / "Ideas" / "Note 3.md"; p.write_text(p.read_text().replace("Idea 3", "A better idea")); os.utime(p, (1, 1)); assert m.reload() == 1 and opened == ["Note 3"] and m.get("Note 3").facts[0].text == "A better idea"
    p.unlink(); assert m.reload() == 1 and m.get("Note 3") is None


def test_names_of_health_and_money_things_are_left_out_but_school_isnt():
    from vector.mind.taste import never_named
    for name in ("Therapy", "Physical therapy", "Dentist", "Orthodontist appt", "Dr. Lee appointment", "Doctor", "Eye exam", "Annual physical", "sports_physical_form", "Medical-Release-Form", "Immunization record", "Flu shot", "vaccine card", "Health insurance card", "IEP meeting", "Blood work"): assert never_named(name) == "health", name
    for name in ("Bank statement", "bank_statement_nov", "Tax return 2025", "W-2", "Pay stub", "Invoice 0042", "FAFSA", "Student loan", "2025 taxes", "Robotics budget"): assert never_named(name) == "money", name
    for name in ("Biology", "How vaccines work", "Gene therapy essay", "Therapy dogs club", "Hospital volunteering", "Physical therapy internship", "Cancer research lab", "AP Psychology", "Physical science", "Basketball clinic", "Anatomy exam", "Counselor meeting", "College counseling", "Chem lab results", "SAT test results", "Economics notes",
                 "Bill Nye worksheet", "Physics", "Doctors Without Borders essay", "Medical internship", "Stats project", "Bio honors", "English 10", "Shadowing Dr. Lee"): assert never_named(name) == "", (name, never_named(name))
    for said in ("You had the flu last week", "Priya has physical therapy on Mondays", "Sam sees a therapist", "On Monday you were sick", "You went to the doctor"): assert never(said) == "health", said
    for said in ("You wrote about gene therapy for biology", "You want to intern at a hospital", "Dr. Lin studies sleep and memory", "You volunteer at the hospital on Saturdays", "You have a therapy dog project"): assert never(said) == "", said


def test_notes_that_name_each_other_are_linked(tmp_path):
    m = Mind(tmp_path / "b"); m.learn([{"name": "Priya Shah", "kind": "person", "about": "You text each other."}, {"name": "Sam Lee", "kind": "person", "about": "A friend."}, {"name": "Sam Ortiz", "kind": "person", "about": "A cousin."}, {"name": "Plan", "kind": "topic", "facts": ["Notes for later"]}, {"name": "Spring musical", "kind": "event", "facts": ["Auditions are in January"]}])
    m.learn([{"name": "Bio poster", "kind": "project", "facts": ["You promised Priya your half", "Sam is printing it", "The plan is to finish before the spring musical"]}]); assert set(m.get("Bio poster").links) == {"Priya Shah", "Spring musical"}, "two people are called Sam, and “plan” is only a word here"
    m.learn([{"name": "Robotics", "kind": "project", "facts": ["Ava drives the robot"]}]); m.learn([{"name": "Ava", "kind": "person", "facts": ["Likes chess"]}]); assert m.get("Robotics").links == {} and m.join_up() == 1 and "Ava" in m.get("Robotics").links and m.join_up() == 0
    assert m.without(m.get("Robotics"), ("texts",)).links == {"Ava": ""}


def test_every_cluster_hangs_from_its_branch(tmp_path):
    m = Mind(tmp_path / "b"); m.learn([{"name": "Labs", "kind": "topic", "branch": "School", "file": "~/labs"}] + [{"name": f"Lab {i}", "kind": "file", "branch": "School", "file": f"~/labs/{i}", "links": ["Labs"]} for i in range(5)] + [{"name": "Lone", "kind": "file", "branch": "School", "file": "~/lone"}, {"name": "Eli", "kind": "person", "facts": ["Did Lab 3 with you"], "links": ["Lab 3"]}])
    g = m.graph(); name = [n["name"] for n in g["nodes"]]; ties = {frozenset((name[a], name[b])) for a, b in g["links"]}; assert name[0] == "You"
    assert {frozenset(x) for x in (("School", "Labs"), ("School", "Lone"), ("You", "School"), ("You", "People"), ("People", "Eli"), ("Labs", "Lab 3"), ("Eli", "Lab 3"))} <= ties and frozenset(("School", "Lab 3")) not in ties


def test_a_trash_that_says_no_loses_nothing(tmp_path):
    m = Mind(tmp_path / "b"); m.learn([{"name": "Kite", "branch": "Ideas", "facts": ["Build a kite"]}]); m.prune(["Kite"], date(2026, 11, 1))
    def refuse(path): raise OSError("no")
    assert m.sweep(refuse, date(2026, 12, 20)) == 0 and len(m.pile()) == 1 and m.restore(m.pile()[0]["files"]) == ["Kite"] and m.get("Kite").facts[0].text == "Build a kite"


def test_things_about_you_come_up_one_at_a_time(tmp_path):
    from vector.mind.recall import recall
    m = Mind(tmp_path / "b"); m.learn([{"name": "You", "facts": ["You're switching to AP Biology next year", "You like rock climbing", "You want to be a neuroscientist", "Your locker is number 214", "You're learning CAD from Zoe"]}], "texts", "2026-12-17")
    for asked, has, hasnt in (("which bio class am I taking next year", "AP Biology", "locker"), ("what's my locker number", "214", "climbing"), ("what am I learning from Zoe", "CAD", "locker")): said = recall(m, asked); assert has in said and hasnt not in said, (asked, said)
    assert "- You: " in recall(m, "what's my locker number") and recall(m, "why is the sky blue") == "" and all(w in recall(m, "tell me about me") for w in ("climbing", "214")) and "214" not in recall(m, "what's my locker number", leave=("texts",))


YOURS = [{"name": "You", "facts": ["You're switching to AP Biology next year", "You like rock climbing", "You want to be a neuroscientist", "Your locker is number 214", "You're learning CAD from Zoe", "You prefer studying at night", "Your favorite food is biryani", "You're in charge of the engineering notebook"]},
         {"name": "Zoe Park", "kind": "person", "about": "A friend from robotics.", "facts": ["Zoe got into a summer program at a marine lab", "Zoe's birthday is March 3", "You promised to bring Zoe the drill on Saturday, December 19, 2026"]}, {"name": "Chemistry", "kind": "class", "branch": "School", "about": "Junior chemistry with Ms. Rivera.", "facts": ["The limiting reactants quiz is on January 9"]},
         {"name": "Robotics", "kind": "topic", "branch": "Projects", "facts": ["The qualifier is on January 17 in San Jose", "Eli still has to tune the heading lock"]}, {"name": "Gatsby essay", "kind": "file", "branch": "School", "about": "An essay on the green light.", "file": "~/Documents/Gatsby essay.docx"}]


@pytest.mark.parametrize("asked, has", [("when is Zoe's birthday", "March 3"), ("what did I promise people", "drill"), ("what food do I like", "biryani"), ("what do I want to be", "neuroscientist"), ("when's our next competition", "January 17"), ("where's my essay about gatsby", "Gatsby essay.docx"), ("when do I study best", "night"), ("what's due in chem", "January 9"),
    ("who could help me with CAD", "Zoe"), ("what's left to do on the robot", "heading lock"), ("which bio class am I taking next year", "AP Biology"), ("tell me about Zoe", "marine lab"), ("what is Zoe doing this summer", "marine lab"), ("what are my hobbies", "climbing"), ("who teaches my chemistry class", "Rivera"), ("find me my gatsby essay", "Gatsby essay.docx"),
    ("what is the speed of light", ""), ("write me a haiku about winter", ""), ("how tall is mount everest", ""), ("what's 5 factorial", ""), ("tell me a joke", ""), ("translate hello to Spanish", ""), ("who won the world cup in 2018", ""), ("how do I say good night in French", None), ("why do cats purr at night", ""), ("give me three facts about the number 9", ""), ("what's a neuron", "")])
def test_everyday_questions_get_the_right_notes(tmp_path, asked, has):
    from vector.mind.recall import recall
    m = Mind(tmp_path / "b"); m.learn(YOURS, "mac", "2026-12-20"); said = recall(m, asked)
    assert has is None or (has in said if has else said == ""), said
