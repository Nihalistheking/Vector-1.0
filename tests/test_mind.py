"""The second brain, with made-up notes in a throwaway folder."""
from datetime import date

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
    ("The new laptop cost $900", "money"), ("Alex owes me 20 bucks", "money"), ("Gets an allowance every week", "money"), ("They can't afford the trip", "money"), ("Paid by Venmo", "money"), ("Sam and Jo broke up", "drama"), ("Had an argument with Dad", "drama"), ("Mia hates Leo", "drama"),
    ("There's a rumor about the coach", "drama"), ("Got detention on Monday", "drama"), ("The wifi password is robots", "secret"), ("card 4242 4242 4242 4242", "secret"), ("Logs in to Chase online banking", "money"),
    ("Studied how vaccines work", ""), ("Wants an internship in a medical lab", ""), ("The essay's argument is about free will", ""), ("Interested in depression-era history", ""), ("Reading about cancer cells for biology", ""), ("The Great Depression caused bank failures", ""), ("Learned about supply, demand and price in economics", ""),
    ("Promised to send Alex the lab data by Friday", ""), ("The robot fights friction at the wheels", ""), ("Volunteers at the hospital on Saturdays", ""), ("Wrote about how the immune system fights the flu virus", ""), ("Dr. Lin runs a sleep lab", "")])
def test_what_it_never_saves(text, why): assert never(text) == why


def test_private_things_never_reach_the_files(mind, tmp_path):
    mind.learn([{"name": "Sam", "kind": "person", "about": "Has the flu", "facts": ["Sam and Jo broke up", "Likes chess"], "links": [{"to": "Chess club", "how": "owes them $5"}]}, {"name": "Mom's surgery", "facts": ["It's on Monday"]}, {"name": "x", "facts": []}])
    s = mind.get("Sam"); assert s.about == "" and [f.text for f in s.facts] == ["Likes chess"] and s.links == {"Chess club": ""}
    everything = "".join(p.read_text() for p in (tmp_path / "brain").rglob("*.md")); assert not any(w in everything for w in ("flu", "broke up", "$5"))


def test_pruning_waits_30_days_and_can_be_undone(mind):
    n = len(mind); assert mind.prune(["Eli"], date(2026, 12, 1)) == ["Eli"] and mind.get("Eli") is None and mind.search("guitar") == [] and len(mind) == n - 1
    assert mind.restore([mind.pruned()[0]["file"]]) == ["Eli"] and mind.search("guitar")[0][0].name == "Eli" and mind.pruned() == []
    gone = mind.prune(["School"], date(2026, 12, 1)); assert set(gone) == {"School", "Chemistry", "Gatsby essay"} and "School" not in mind.branches() and mind.prune(["You", "nobody"]) == []
    trashed = []; assert mind.sweep(trashed.append, date(2026, 12, 20)) == 0 and mind.sweep(trashed.append, date(2027, 1, 2)) == 3 and len(trashed) == 3 and mind.pruned() == []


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
