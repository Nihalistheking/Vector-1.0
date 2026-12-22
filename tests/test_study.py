"""The study part, with made-up classes, notes and videos. Nothing is spoken, sent or looked up."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta

import pytest

from tests.fake_host import FakeHost
from vector.hands.school import Course, Work
from vector.parts.study import Study, make, review, times, youtube
from vector.parts.study.marking import choice, normal, same, spoken

NOW = datetime(2026, 12, 22, 16, 0)  # a Tuesday


def item(q, a, kind="card", exact=False, choices=(), about="cells", why="", hint=""):
    return {"kind": kind, "q": q, "a": a, "choices": list(choices), "accept": [], "hint": hint, "why": why, "exact": exact, "about": about}


def deck(name="Cell biology", *items):
    return {"name": name, "subject": "Biology", "items": list(items) or [
        item("What organelle makes ATP?", "mitochondrion", exact=True, why="The mitochondrion runs cellular respiration."),
        item("How many strands does DNA have?", "two", why="DNA is a double helix."),
        item("Why do cells divide?", "To grow and to replace damaged cells.")]}


@pytest.fixture
def host(tmp_path):
    return FakeHost(tmp_path, "study", NOW)


def build(host):
    study = Study(host)
    study.spawn = lambda job: job()
    study.shuffle = lambda ids: None
    return study


@pytest.fixture
def study(host):
    return build(host)


def current(study):
    return study._items()[study.quiz["current"]]


# ---- marking
@pytest.mark.parametrize("expected, said", [
    ("two", "to"), ("2", "Too."), ("4", "for"), ("one", "won"), ("25", "twenty five"), ("1945", "nineteen forty five"), ("3.5", "three point five"), ("-5", "negative five"),
    ("mitochondrion", "um, it's the mitochondrion"), ("mitochondria", "Mitochondrias"), ("photosynthesis", "photo synthesis"), ("PV = nRT", "P V equals n R T"),
    ("PV = nRT", "pee vee equals en are tee"), ("a^2 + b^2 = c^2", "a squared plus b squared equals c squared"), ("22.4 L", "22.4 liters"), ("el niño", "el nino"),
    ("electronegativity", "electronegtivity")])
def test_what_speech_to_text_does_is_forgiven(expected, said):
    assert same(expected, said), (normal(expected), normal(said))


@pytest.mark.parametrize("expected, said", [
    ("sulfate", "sulfite"), ("affect", "effect"), ("chlorate", "chlorite"), ("el perro", "el pero"), ("mitosis", "meiosis"), ("25", "26"), ("PV = nRT", "PV = nR"), ("two", "three")])
def test_different_words_are_not(expected, said):
    assert not same(expected, said)


def test_multiple_choice_by_letter_words_or_place():
    picks = ["Paris", "Lima", "Quito"]
    assert choice(picks, "bee") == 1 and choice(picks, "B.") == 1 and choice(picks, "option C") == 2
    assert choice(picks, "I think it's Lima") == 1 and choice(picks, "the second one") == 1 and choice(picks, "Bogota") is None


def test_said_out_loud_has_no_symbols():
    assert spoken("Solve x² + 3/4 = y") == "Solve x squared plus 3 over 4 equals y"


def test_exact_wording_and_ideas_are_marked_differently(study, host):
    exact = {**item("Powerhouse of the cell?", "mitochondrion", exact=True), "id": "a"}
    idea = {**item("Why do cells divide?", "To grow and repair."), "id": "b"}
    assert study.judge(exact, "the mitochondrion", True)[0] is True and not host.tasks  # settled in code
    host.answers = [{"right": False, "why": "That's a different organelle."}, {"right": True, "why": "Growth and repair is the idea."}]
    assert study.judge(exact, "the nucleus", True) == (False, "That's a different organelle.")
    assert study.judge(idea, "so your body can get bigger and fix itself", True)[0] is True
    assert "Exact wording is needed" in host.tasks[0][0] and "The idea is what matters" in host.tasks[1][0]
    assert host.tasks[0][1]["model"] == "haiku"


def test_nobody_to_ask_means_it_does_not_count(study):
    assert study.judge({**item("Why?", "Because."), "id": "a"}, "something else entirely", True) == (None, "")


# ---- review
def test_a_miss_comes_back_until_right_twice():
    today = date(2026, 12, 22)
    e = review.mark(None, False, today)
    assert e["due"] == "2026-12-23"
    assert review.mark(e, True, today)["run"] == 0  # the same evening doesn't count
    e = review.mark(e, True, today + timedelta(1))
    assert e["due"] == "2026-12-26" and e["run"] == 1  # three days later
    e = review.mark(e, True, today + timedelta(4))
    assert e["due"] is None and e["run"] == 2


def test_missed_again_starts_over_and_comes_back_sooner():
    today = date(2026, 12, 22)
    e = review.mark(review.mark(None, False, today), True, today + timedelta(1))
    e = review.mark(e, False, today + timedelta(4))
    assert e["due"] == "2026-12-27" and e["run"] == 0 and e["wrong"] == 2
    e = review.mark(e, True, today + timedelta(5))
    assert e["due"] == "2026-12-29"  # two days, not three


def test_right_with_a_hint_does_not_count_toward_twice():
    today = date(2026, 12, 22)
    e = review.mark(review.mark(None, False, today), True, today + timedelta(1), helped=True)
    assert e["run"] == 0 and e["due"] == "2026-12-26"
    e = review.mark(e, True, today + timedelta(4))
    assert e["run"] == 1 and e["due"] == "2027-01-02"  # a week


# ---- a whole spoken quiz
def test_a_spoken_quiz_from_start_to_stop(study, host):
    host.answers = [deck()]
    first = study.answer("Quiz me on cell biology.")
    assert first == "Give me a moment to write questions on cell biology."
    assert host.jobs[0][2] == "Okay, Cell biology. What organelle makes ATP?"
    assert host.tasks[0][1]["shape"] is make.DECK and "cell biology" in host.tasks[0][0]
    assert study.wants("the mitochondrion")

    line = study.reply("the mitochondrion")
    assert line == "Right, the mitochondrion runs cellular respiration. How many strands does DNA have?"
    assert study.answer("repeat that") == "How many strands does DNA have?"
    assert "starts with T" in study.answer("can I get a hint")
    assert study.answer("um, to") is None  # not a command, so it's marked
    assert study.reply("to").startswith("Right, DNA is a double helix. Why do cells divide?")

    host.answers = [{"right": False, "why": "Dividing isn't for making energy."}]
    line = study.reply("to make energy")
    assert line.startswith("Not quite, it's to grow and to replace damaged cells. Dividing isn't for making energy.")
    assert "go round again" in line and len(study.quiz["missed"]) == 1

    skipped = study.answer("skip")
    assert skipped.startswith("Skipped.")
    assert study.answer("I don't know").startswith("It's ")
    done = study.answer("okay, I'm done")
    assert done.startswith("Nice work, you got 2 of 4.") and "tomorrow" in done
    assert not study.wants("what time is it") and study.answer("stop") is None
    assert host.shown[-1]["quiz"] is None


def test_it_keeps_going_and_is_still_there_after_closing(study, host):
    study.add_deck("Spanish food", "Spanish", "text you gave me", make.items([item("the apple", "la manzana", exact=True)], "text you gave me"))
    assert study.answer("flashcards for Spanish") == "Okay, Spanish food. the apple."
    assert study.reply("la manzana") == "Right. the apple."  # round and round until you stop
    host.answers = [{"right": False, "why": "That's bread."}]
    study.reply("el pan")
    again = build(host)
    assert again.state["decks"][0]["items"][0]["source"] == "text you gave me"
    assert again.data()["due"]["count"] == 0 and again.data()["due"]["later"] == 1
    host.clock += timedelta(days=1)
    assert again.data()["due"]["count"] == 1
    assert "1 to review" in again.answer("what's due for review?")
    assert again.cards("what should I review today")[0]["id"] == "study:due"
    assert again.answer("review what's due").startswith("the apple")


def test_stopping_words_and_a_forgotten_quiz(study, host):
    study.add_deck("Cells", "", "x", make.items(deck()["items"], "x"))
    for words in ("stop", "I'm done", "that's enough", "stop the quiz", "we're done for now"):
        study.answer("quiz me on cells")
        assert study.answer(words) == "Okay, stopping there."
    study.answer("quiz me on cells")
    host.clock += timedelta(minutes=11)
    assert not study.wants("what's the weather")


def test_screen_and_voice_stay_in_step(study, host):
    study.add_deck("Cells", "", "x", make.items(deck()["items"], "x"))
    study.answer("quiz me on cells")
    study.told("flip", None)
    assert study.data()["quiz"]["flipped"]
    study.told("right", None)
    assert host.said == ["Marked right. How many strands does DNA have?"]
    assert study.data()["quiz"]["card"]["a"] == "two" and not study.data()["quiz"]["flipped"]

    # pressed on screen while Claude was still marking the spoken answer: the spoken one is dropped
    study.told("skip", None)
    def slow(task):
        study.told("wrong", None)
        return {"right": True, "why": "Fine."}
    host.answers = [slow]
    assert study.reply("because") == "Okay, you got that one on screen."


def test_started_on_screen_says_nothing(study, host):
    d = study.add_deck("Cells", "", "x", make.items(deck()["items"], "x"))
    study.told("quiz", d["id"])
    study.told("typed", {"answer": "mitochondrion"})
    assert host.said == [] and study.data()["quiz"]["last"]["right"] is True
    assert study.wants("two") and study.reply("two").startswith("Right")


def test_quiz_me_asks_what_about(study, host):
    study.add_deck("Cells", "", "x", make.items(deck()["items"], "x"))
    assert study.answer("quiz me") == "What should I quiz you on?"
    assert not study.wants("what time is it")
    assert study.wants("cells") and study.reply("cells").startswith("Okay, Cells.")


def test_commands_that_are_not_for_study(study):
    for words in ("what time is it", "quiz me on this", "stop", "yes", "make me a practice test on this chapter", "set a timer for ten minutes"):
        assert study.answer(words) is None, words


def test_a_chapter_with_no_notes_is_not_made_up(study, host):
    study.answer("quiz me on chapter 9")
    assert "don't have any notes on chapter 9" in host.jobs[0][2] and not host.tasks


def test_questions_come_from_your_notes(study, host):
    host.mind.learn([{"name": "Chemistry chapter 9", "branch": "School", "about": "Limiting reactants.",
                      "facts": [f"Chapter 9 fact {n}: the reactant that runs out first limits how much product forms, example {w}." for n, w in enumerate(("water", "salt", "rust", "ash", "glass"))]}])
    host.answers = [deck("Chapter 9")]
    study.answer("quiz me on chapter 9")
    task = host.tasks[0][0]
    assert "<material>" in task and "runs out first" in task
    assert study.state["decks"][0]["items"][0]["source"].startswith("your notes: Chemistry chapter 9")


def test_bad_items_are_left_out_and_choices_are_fixed():
    got = make.items([item("Capital of Peru?", "B", "choice", choices=["Quito", "Lima"]), item("", "x"), item("No answer", ""), item("Odd one", "z", "choice", choices=["only"])], "x")
    assert [(i["kind"], i["a"]) for i in got] == [("choice", "Lima"), ("short", "z")]


# ---- practice tests
def test_a_practice_test_is_marked_with_what_to_study_next(study, host):
    host.answers = [deck("Limiting reactants", item("Which reactant limits?", "The one that runs out first", "choice", choices=["The one that runs out first", "The heavier one"], about="the idea"),
                         item("Unit for amount of substance?", "mole", "short", exact=True, about="units"),
                         item("Moles of water from 2 mol hydrogen?", "2 mol", "worked", about="mole ratios", why="The ratio is 1 to 1.\n2 mol gives 2 mol."),
                         item("Why balance equations?", "Mass is conserved.", "short", about="conservation"))]
    assert study.answer("give me a 20 minute practice test on limiting reactants").startswith("Give me a moment")
    test = study.data()["test"]
    assert test["minutes"] == 20 and len(test["items"]) == 4 and all("a" not in i for i in test["items"])
    assert test["items"][-1]["kind"] == "worked"
    study.told("test_start", "20")
    assert study.data()["test"]["ends"] == NOW.timestamp() + 1200

    ids = {i["q"][:5]: i["id"] for i in test["items"]}
    study.told("answer", {"id": ids["Which"], "text": "a"})
    host.answers = [{"results": [{"n": 4, "right": False, "why": "The ratio is one to one."}], "next": "Practise mole ratios next."}]
    study.told("finish", {"answers": {ids["Unit "]: "moles", ids["Moles"]: "4 mol"}})
    result = study.data()["test"]["result"]
    assert (result["score"], result["of"], result["percent"]) == (2, 4, 50)  # one right by letter, one right in code, one wrong, one blank
    assert {m["about"] for m in result["misses"]} == {"mole ratios", "conservation"} and result["next"] == "Practise mole ratios next."
    assert len(host.tasks) == 2  # one job to write it, one to mark it
    assert study.data()["due"]["later"] == 2 and study.data()["results"][0]["score"] == 2
    assert host.said == ["You got 2 of 4 on the practice test. What to study next is on your Study page."]
    study.told("close_test", None)
    assert study.data()["test"] is None


def test_a_test_from_a_set_you_have_costs_nothing_to_write(study, host):
    d = study.add_deck("Cells", "", "x", make.items(deck()["items"], "x"))
    study.told("test", d["id"])
    assert len(study.data()["test"]["items"]) == 3 and not host.tasks


# ---- study times
class Day:
    def __init__(self, events=()):
        self.events, self.added = list(events), []

    def between(self, start, end):
        return self.events

    def add_event(self, what, start, end):
        self.added.append((what, start, end))
        return True


def event(day, hour, hours=2):
    start = datetime(2026, 12, day, hour)
    return {"what": "Practice", "start": start, "end": start + timedelta(hours=hours), "all_day": False, "kind": "event"}


def test_study_times_are_free_and_only_added_when_chosen(tmp_path):
    chem = Course("Chemistry", work=[Work("Unit 4 Test", "Tests", date(2026, 12, 28))])
    host = FakeHost(tmp_path, "study", NOW, courses=[chem], assignments=[Work("Lab report", "Labs", date(2026, 12, 24))])
    host.day = Day([event(22, 16, 3)])  # busy 4 to 7 today
    study = build(host)
    line = study.answer("when should I study?")
    assert line.startswith("You have Unit 4 Test on Monday.")
    card = host.cards[0]
    picks = [datetime.fromisoformat(b["value"]) for b in card["buttons"] if b["do"] == "book"]
    assert 2 <= len(picks) <= 3 and host.day.added == []
    assert all(NOW < p < datetime(2026, 12, 28) and times._free(p, host.day.events) for p in picks)
    assert picks[0] >= datetime(2026, 12, 22, 19, 15) and len({p.date() for p in picks}) == len(picks)
    study.told("book", card["buttons"][0]["value"])
    study.told("book", card["buttons"][0]["value"])
    assert len(host.day.added) == 1 and host.day.added[0][0] == "Study for Unit 4 Test"
    assert host.gone == ["study:times"] and "on your calendar" in host.said[-1]


def test_it_offers_times_once_on_its_own(tmp_path):
    host = FakeHost(tmp_path, "study", NOW, assignments=[Work("Vocab quiz", "", date(2026, 12, 23))])
    study = build(host)
    study.start()
    assert host.regular
    study.nudge()
    study.nudge()
    assert len(host.cards) == 1 and len(study.state["times"]["slots"]) == 2  # a test tomorrow still gets two choices
    assert "couldn't check your calendar" in host.cards[0]["more"]


def test_no_tests_no_times(study):
    assert study.answer("when should I study") == "I don't see any tests coming up."


# ---- videos
LINK = "https://www.youtube.com/watch?v=abcdefghijk"
NOTES = {"summary": "How cells make energy.", "ideas": [{"at": "0:05", "title": "Mitochondria", "idea": "They make ATP."}],
         "terms": [{"term": "ATP", "means": "The cell's energy molecule."}], "check": [{"q": "Where is ATP made?", "a": "In the mitochondria."}]}


def test_a_video_with_no_transcript_says_so(study, host):
    def nothing(vid):
        raise youtube.NoTranscript("A quiet video")
    study.transcript = nothing
    study.answer(f"take notes on {LINK}")
    assert host.jobs[0][2] == "That video has no transcript, so I can't take notes on it."
    assert study.state["videos"] == [] and len(study.host.mind) == 0 and not host.tasks


def test_video_notes_are_kept_and_quizzed(study, host):
    study.transcript = lambda vid: youtube.Video(vid, "Cell energy", "A teacher", 120, [(5.0, "Mitochondria make ATP.")])
    host.answers = [NOTES]
    study.answer(f"summarize {LINK}")
    assert host.jobs[0][2] == "I saved notes on Cell energy. Want me to quiz you on them?"
    assert "[0:05] Mitochondria make ATP." in host.tasks[0][0]
    note = host.mind.get("Cell energy")
    assert note and any(f.text.startswith("At 0:05") for f in note.facts)
    assert [b["do"] for b in host.cards[0]["buttons"]] == ["video_quiz", "no_quiz"]
    assert study.answer("yes") == "Okay. What does ATP mean?"
    assert study.data()["videos"][0]["ideas"][0]["at"] == "0:05"
    study.answer("stop")
    study.told("watch", "abcdefghijk 1:05")
    assert host.opened == ["https://www.youtube.com/watch?v=abcdefghijk&t=65s"]
    assert "already have notes" in study.take_notes(LINK)


def test_reading_youtube():
    for link in (LINK, "youtu.be/abcdefghijk?t=4", "see https://youtube.com/shorts/abcdefghijk now"):
        assert youtube.video_id(link) == "abcdefghijk"
    assert youtube.video_id("https://example.com/watch?v=abcdefghijk") is None
    player = {"playabilityStatus": {"status": "OK"}, "videoDetails": {"title": "T", "author": "C", "lengthSeconds": "90"},
              "captions": {"playerCaptionsTracklistRenderer": {"captionTracks": [
                  {"baseUrl": "https://www.youtube.com/api/timedtext?lang=ar", "languageCode": "ar"},
                  {"baseUrl": "https://www.youtube.com/api/timedtext?lang=en", "languageCode": "en", "kind": "asr"}]}}}
    xml = b'<timedtext><body><p t="1000"><s>Hello </s><s>there</s></p><p t="2000">[Music]</p><p t="61000">it&amp;#39;s done</p></body></timedtext>'
    asked = []

    def get(url, body=None):
        asked.append(url)
        return json.dumps(player).encode() if body else xml
    video = youtube.fetch("abcdefghijk", get)
    assert asked[1].endswith("lang=en") and video.lines == [(1.0, "Hello there"), (61.0, "it's done")]
    assert youtube.readable(video) == ("[0:01] Hello there\n[1:01] it's done", False)
    player["captions"] = {}
    with pytest.raises(youtube.NoTranscript):
        youtube.fetch("abcdefghijk", get)


# ---- for Claude, and the screen
def test_tools(study, host):
    tools = {t.name: t for t in study.tools()}
    assert set(tools) == {"study_quiz", "study_test", "study_video_notes", "study_due", "study_times"}
    assert all(t.judge(cloud=True).what == "go" for t in tools.values())
    host.answers = [deck()]
    tools["study_quiz"].run(topic="chapter 9", material="Cells make ATP in mitochondria.", source="chapter9.pdf")
    assert study.quiz and study.state["decks"][0]["source"] == "chapter9.pdf"
    assert "questions are due" in tools["study_due"].run()
    assert "Cell biology" in study.notes("how is my studying", True)


def test_the_screen_gets_plain_data(study):
    study.add_deck("Cells", "", "x", make.items(deck()["items"], "x"))
    study.answer("quiz me on cells")
    data = study.data()
    json.dumps(data)
    assert data["decks"][0] == {**data["decks"][0], "count": 3, "known": 0, "due": 0}
