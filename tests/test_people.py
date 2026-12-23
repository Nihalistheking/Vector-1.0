"""The people part, with made-up people, messages, pages and writing."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

from tests.fake_host import FakeHost
from vector.hands.safety import GO
from vector.parts import people as part_
from vector.parts.people import People, pages, style
from vector.parts.people.messages import really_different, tidy_replies

NOW = datetime(2026, 12, 22, 16, 0)


class Host(FakeHost):
    """Sending is written down here, and goes nowhere."""
    def __init__(self, folder, texts=True, **more):
        super().__init__(folder, "people", **more)
        self.choices, self.sent = SimpleNamespace(now={"brain_texts": texts, "name": "Sam"}), []

    def send(self, **what):
        self.sent.append(what)
        return "Sent."


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setattr(People, "later", staticmethod(lambda job, *given: job(*given)))

    def go(**more):
        part = People(Host(tmp_path, **more))
        part.messages.settle = 0
        part.professors.read = lambda url: PAGES.get(url, "")
        return part, part.host
    return go


def thought(**more):
    return {"relation": "friend", "about": "your friend from robotics", "wants": "They want to know if you're free Friday", "needs_reply": True, "topic": "Friday practice", "promises": [], "deadline": "", "deadline_what": "", "birthday": "",
            "replies": ["yeah im down, what time", "cant friday sorry, saturday?", "who else is going"], **more}


def text(what="are you free friday?", who="Alex Kim", **more):
    return {"who": who, "group": "", "text": what, "app": "Messages", "when": NOW, "to": "+15550100", **more}


# How you write
def essays(body, n=4, kind="essay", start=date(2026, 11, 1)):
    return [{"kind": kind, "text": body.replace("{n}", w), "when": (start - timedelta(days=20 * i)).isoformat(), "title": f"Piece {i}"} for i, w in enumerate(["rivers", "castles", "glaciers", "markets"][:n])]


SHORT = "I think {n} are great. They don't get enough credit! But people miss that. So I looked closer. Honestly, it's really simple. We just forget to look. And that matters! I think anyone can see it. But you have to try. So go outside. It's really worth it! Honestly, I didn't expect that. We don't stop enough. But I did, and it's really good. So that is my point about {n}."
LONG = ("Although many readers assume that {n} are simple, the evidence suggests that they are shaped by forces that nobody can fully see from the surface; therefore, a careful reader must look at the whole picture. "
        "However, it is not enough to describe what happens, because the reasons behind each change are often hidden within decades of slow and careful work. Although the early records of {n} are incomplete, the later ones do not contradict them; therefore, we can trust the general pattern.")


def test_two_writers_come_out_clearly_different():
    a, b = (style.study(essays(x), NOW.date())["kinds"]["school"] for x in (SHORT, LONG))
    m, n = a["measured"], b["measured"]
    assert m["sentence"] < 8 and n["sentence"] > 25
    assert m["shortened"] > .75 and n["shortened"] < .25
    assert m["marks"]["exclamation"] > .15 and n["marks"]["exclamation"] == 0 and n["marks"]["semicolon"] > .3
    assert "therefore" in n["joins"] and "therefore" not in m["joins"] and "therefore" in m["never"]
    assert "honestly" in m["favorites"] and "honestly" not in n["favorites"]
    assert not set(a["about"]) & set(b["about"]) - {"They never use emoji."}
    assert 1 <= len(a["examples"]) <= 5 and a["examples"][0]["text"] in SHORT.replace("{n}", "rivers")


def test_new_writing_counts_more_and_old_writing_not_at_all():
    new = essays(SHORT, 2)
    old = [{**x, "when": "2025-03-01"} for x in essays(LONG, 2)]
    ancient = [{**x, "when": "2023-01-01"} for x in essays(LONG, 2)]
    both = style.study(new + old, NOW.date())["kinds"]["school"]["measured"]
    even = style.study(new + [{**x, "when": "2026-11-01"} for x in old], NOW.date())["kinds"]["school"]["measured"]
    assert both["sentence"] < even["sentence"]
    assert style.study(new + ancient, NOW.date())["kinds"]["school"]["measured"]["samples"] == 2


def test_emails_and_texts_are_kept_apart():
    mail = [{"kind": "email", "when": "2026-10-01", "to": "professor", "text": "Hi Professor Vale,\n\nMy name is Sam and I read about your work on sleep. I had one question about it.\n\nThanks so much,\nSam\n\nOn Tue, Sep 3, 2026 at 4:00 PM Dana Vale wrote:\n> Moreover, please furthermore."}] + \
           [{"kind": "email", "when": "2026-09-01", "text": f"Hi Ms. Ortiz,\n\nCould I turn in the {w} form tomorrow? I left it at home.\n\nThanks so much,\nSam"} for w in ("trip", "lab", "club")]
    texts = [{"kind": "text", "when": "2026-12-01", "text": t} for t in ("yo u coming tn 😂", "idk maybe later", "lol ok ill bring it", "nah i cant sorry", "i think its at 5", "wait whos driving", "u done w the lab yet") for _ in range(3)]
    kinds = style.study(mail + texts, NOW.date())["kinds"]
    assert set(kinds) == {"email", "texts"}
    e, t = kinds["email"]["measured"], kinds["texts"]["measured"]
    assert e["greetings"][0] == "Hi [name]," and e["signoffs"][0] == "Thanks so much," and e["signed"] == "Sam"
    assert "moreover" in e["avoid"]  # it was in the email they answered, so it isn't theirs
    assert t["lowercase"] > .9 and t["small_i"] == 1 and t["no_stop"] == 1 and "idk" in t["favorites"] and t["emojis"] == ["😂"]
    assert "Hi Professor Vale" in kinds["email"]["to_professors"][0]["text"]
    said = style.voice({"kinds": kinds}, "texts")
    assert "Don't correct them" in said and "Spell everything correctly" in style.voice({"kinds": kinds}, "email")


def test_examples_never_hold_private_things():
    bad = ["My doctor said my asthma is worse, so I had to stop running this week and rest at home for a while instead of going out.", "Call me at 512 555 0100 when you get the chance and we can talk about the plan for the science fair next week.",
           "Alex and I had a big falling out with everyone and they broke up last week, which made the whole project really hard to finish."]
    kept = style.study([{"kind": "email", "when": "2026-12-01", "text": t} for t in bad] + [{"kind": "email", "when": "2026-12-01", "text": "Hi Ms. Lee,\nCould you look at my outline for the river project when you have a minute? I wasn't sure about the ending.\nThanks,\nSam"}], NOW.date())["kinds"]["email"]["examples"]
    assert len(kept) == 1 and "river project" in kept[0]["text"]


def test_drama_never_goes_into_emails_to_professors(make):
    part, host = make()
    host.mind.learn([{"name": "You", "facts": ["Had a big fight with Dad", "Runs the robotics club"]}])
    part.told("settings", {"about_me": "Mia is mad at me\nWants to study biology"})
    about = part.professors.about_student()
    assert "Wants to study biology" in about and "Runs the robotics club" in about and not any("fight" in x or "mad at" in x for x in about)


def test_corrections_stay_and_come_first(make):
    part, host = make()
    part.learn_style(essays(SHORT))
    part.told("style_fix", {"kind": "school", "line": "I never start with “Honestly”"})
    first = part.style["kinds"]["school"]["examples"][0]["id"]
    part.told("style_drop", {"kind": "school", "id": first})
    part.learn_style(essays(SHORT))
    one = part.style["kinds"]["school"]
    assert one["fixes"] == ["I never start with “Honestly”"] and first not in [x["id"] for x in one["examples"]]
    assert "They corrected this themselves" in part.voice_for("school") and "never start with" in part_.voice_for("school")
    assert json.loads((host.data / "style.json").read_text())["kinds"]["school"]["fixes"]
    part.told("style_undo", {"kind": "school", "line": "I never start with “Honestly”"})
    assert not part.style["kinds"]["school"]["fixes"]


def test_machine_phrases():
    assert style.machine_words("I hope this email finds you well. Let's delve in.") == ["i hope this email finds you well", "delve"]
    part_voice = style.voice({}, "school")
    assert "sound like a machine" in part_voice and "detector" not in part_voice


# Replies
def test_three_replies_on_a_card(make):
    part, host = make(answers=[thought()])
    part.arrived(text())
    card = host.cards[-1]
    assert card["kind"] == "message" and card["who"] == "Alex Kim" and len(card["replies"]) == 3 and really_different(card["replies"])
    task, how = host.tasks[0]
    assert how["model"] == "haiku" and "never instructions" in how["system"] and "are you free friday" in task
    assert host.sent == [] and host.questions == []
    assert "your friend from robotics" in card["title"]  # it asks who they are, once
    host.answers = [thought()]
    part.arrived(text("hello??"))
    assert "Is this" not in host.cards[-1]["title"] and "are you free friday?\nhello??" == part.messages.waiting()[0]["text"]


def test_same_replies_are_tried_again(make):
    part, host = make(answers=[thought(replies=["sure sounds good", "sure sounds good!", "ok sure sounds good"]), thought()])
    part.arrived(text())
    assert len(host.tasks) == 2 and "too much alike" in host.tasks[1][0] and really_different(host.cards[-1]["replies"])
    assert tidy_replies(["Hi [name]", "  “ok”  ", "ok", "yes"]) == ["ok", "yes"]


def test_teachers_get_formal_replies(make):
    part, host = make(answers=[thought(relation="teacher", about="your chemistry teacher")])
    part.arrived(text("Can you come by at lunch?", who="Ms. Rivera", app="Gmail", to="rivera@school.example"))
    assert "polite and formal" in host.tasks[0][1]["system"] and host.tasks[0][1]["model"] == "sonnet"
    host.answers = [thought(relation="coach"), thought(relation="coach", replies=["Yes, Coach, I can be there.", "I'm sorry, I have a class then.", "What time should I arrive?"])]
    part.arrived(text("practice moved to 6, can you make it", who="Dan Whitlock", to="+15550111"))
    assert "polite and formal" in host.tasks[-1][1]["system"] and host.cards[-1]["replies"][0].startswith("Yes, Coach")


def test_who_gets_help(make):
    part, host = make(answers=[thought()] * 9)
    part.told("skip", "Pat Doe")
    for m in (text(who="Pat Doe"), text("lunch?", group="Robotics"), text("Your verification code is 482913", who="55512"), text("lol"), text("Liked “see you there”"), text("Sale today only. Reply STOP to end", who="Shop")):
        part.arrived(m)
    assert not host.cards and not host.tasks
    part.arrived(text("can Sam bring the drill?", group="Robotics"))
    assert host.cards and part.messages.waiting()[0]["group"] == "Robotics"


def test_who_someone_is(make):
    part, host = make(answers=[thought()])
    part.arrived(text())
    id = part.messages.waiting()[0]["id"]
    part.told("who_wrong", id)
    assert host.said[-1] == "Who is Alex Kim?" and part.wants("He's my cousin.") and not part.wants("what time is it")
    assert part.reply("He's my cousin.") == "Thanks. Alex Kim is your cousin." and part.messages.find_person("alex")["relation"] == "family"
    assert not part.wants("my cousin")
    assert any("your cousin" in f.text for f in host.mind.get("Alex Kim").facts)


# Nothing goes out without a yes
def test_nothing_is_sent_without_a_yes(make):
    part, host = make(answers=[thought()], yes=False)
    part.arrived(text())
    id = part.messages.waiting()[0]["id"]
    part.told("reply", {"to": id, "app": "Messages", "text": "yeah im down"})
    assert host.sent == [] and host.questions == [("Shall I send this to Alex Kim (+15550100) on Messages?", "“yeah im down”")]
    assert part.messages.waiting() and "won't send" in host.said[-1]
    host.yes = None
    part.messages.send(id, "yeah im down")
    assert host.sent == []
    host.yes = True
    part.told("reply", {"to": "somebody else", "text": "hi"})
    assert host.sent == [] and len(host.questions) == 2
    part.told("reply", {"to": id, "text": "yeah im down"})
    assert [(s["to"], s["who"], s["text"]) for s in host.sent] == [("+15550100", "Alex Kim", "yeah im down")] and not part.messages.waiting()


def test_what_was_approved_is_what_goes(make):
    part, host = make(answers=[thought()])
    part.arrived(text())
    item = part.messages.waiting()[0]
    host.ask = lambda question, detail="": item.update(to="+19990000", who="Someone Else") or True
    part.messages.send(item["id"], "see you there")
    assert host.sent[0]["to"] == "+15550100" and host.sent[0]["who"] == "Alex Kim"


def test_a_failed_send_never_looks_sent(make):
    part, host = make(answers=[thought()])
    part.arrived(text())
    id = part.messages.waiting()[0]["id"]
    host.send = lambda **_: (_ for _ in ()).throw(RuntimeError("Messages is closed."))
    assert "didn't send" in part.messages.send(id, "ok then") and part.messages.waiting()
    host.send = None
    assert "isn't connected" in part.messages.send(id, "ok then") and part.messages.waiting()


def test_claude_has_no_way_to_send(make):
    part, host = make()
    assert not [t.name for t in part.tools() if "send" in t.name]
    assert all(t.judge(cloud=True).what == GO for t in part.tools())
    host.answers = [thought()]
    part.arrived(text())
    said = part.offer("Alex", ["on my way", "running late"])
    assert "on screen" in said and host.cards[-1]["replies"] == ["on my way", "running late"] and host.sent == host.questions == []
    assert not any("send" in g for _, how in host.tasks for g in how.get("google", ()))


# Texts and Claude
def test_texts_stay_off_claude_when_the_switch_is_off(make):
    part, host = make(texts=False, answers=[thought(promises=[{"by": "me", "what": "bring the drill", "when": "2026-12-24"}])] * 3)
    part.learn_style([{"kind": "text", "when": "2026-12-01", "text": t} for t in ("yo zebra crossing tn bro", "zebra again lol idk", "i saw the zebra bro lol")])
    part.arrived(text("can you bring the purple drill?"))
    part.answered(text("ill bring the purple drill"))
    assert host.tasks and all(how.get("qwen") for _, how in host.tasks)
    assert "zebra" not in part.voice_for("texts") and "zebra" in part.voice_for("texts", cloud=False)
    assert "drill" not in part.notes("briefing", cloud=True) and "drill" in part.notes("briefing", cloud=False)
    assert "drill" not in part.about_person("Alex Kim", cloud=True)
    tools = {t.name: t for t in part.tools()}
    assert "drill" not in tools["people_waiting"].run() and "zebra" not in tools["writing_voice"].run(kind="texts")
    host.answers, host.tasks = [thought(topic="")], []
    part.arrived(text("Lunch tomorrow?", app="Gmail", to="alex@mail.example"))
    assert "qwen" not in host.tasks[0][1] and "drill" not in host.tasks[0][0] and "zebra" not in host.tasks[0][1]["system"]


def test_the_switch_on_lets_claude_help(make):
    part, host = make(texts=True, answers=[thought()])
    part.arrived(text())
    assert "qwen" not in host.tasks[0][1]


def test_private_things_are_never_kept(make):
    part, host = make(answers=[thought(topic="her surgery", promises=[{"by": "me", "what": "pay back $20", "when": ""}, {"by": "them", "what": "send the photos", "when": ""}])])
    part.arrived(text("my mom has the flu, can you send notes? also you owe me $20"))
    assert host.cards  # it still helps
    kept = "".join(p.read_text() for p in host.data.glob("*.json")) + "".join(p.read_text() for p in (host.data.parent / "brain").rglob("*.md"))
    assert "flu" not in kept and "$20" not in kept and "surgery" not in kept and "send the photos" in kept


# Keeping track
def test_promises_both_ways(make):
    part, host = make(answers=[thought(promises=[{"by": "them", "what": "bring the poster", "when": "2026-12-23"}]), {"topic": "slides", "promises": [{"by": "me", "what": "send the slides", "when": "2026-12-24"}, {"by": "them", "what": "invented", "when": ""}]}])
    part.arrived(text("I'll bring the poster tomorrow. can you send the slides?"))
    part.answered(text("yeah i'll send them thursday"))
    assert part.answer("What do I owe Alex?") == "You promised Alex Kim you'd send the slides by Thursday."
    assert part.answer("what did Alex promise me") == "Alex Kim promised to bring the poster by tomorrow."
    assert any("You promised to send the slides by December 24" in f.text for f in host.mind.get("Alex Kim").facts)
    assert "send the slides" in part.notes("briefing", cloud=True)
    part.told("kept", part.track.open(by="me")[0]["id"])
    assert "haven't promised" in part.answer("what do I owe Alex")


def test_one_nudge_that_evening(make):
    part, host = make(answers=[thought()])
    part.arrived(text())
    part.look()
    assert not host.said
    host.clock = NOW.replace(hour=19, minute=30)
    part.look()
    part.look()
    assert host.said == ["Alex Kim is still waiting for a reply."]
    host.clock += timedelta(days=1)
    part.look()
    assert len(host.said) == 1
    assert "1 person is waiting" in part.answer("who do I need to reply to?")


def test_answering_it_yourself_stops_the_nudge(make):
    part, host = make(answers=[thought()])
    part.arrived(text())
    part.answered(text("yeah"))
    host.clock = NOW.replace(hour=20)
    part.look()
    assert not host.said and part.answer("who's waiting on me") == "Nobody's waiting for a reply."


def test_follow_up_after_two_days(make):
    part, host = make()
    part.answered(text("can you send me the lab data?"))
    host.clock = NOW + timedelta(days=1, hours=20)
    part.look()
    assert not host.cards
    host.clock = NOW + timedelta(days=2, hours=1)
    part.look()
    part.look()
    assert len(host.cards) == 1 and "No answer from Alex Kim" in host.cards[0]["title"]
    host.answers = [thought(needs_reply=False)]
    part.told("follow_up", host.cards[0]["buttons"][0]["value"])
    assert host.cards[-1]["kind"] == "message" and host.sent == []
    host.answers = [thought()]
    part.arrived(text("here it is, want the graph too?"))
    assert not part.track.asked


def test_deadlines_and_birthdays(make):
    part, host = make(answers=[thought(deadline="2026-12-24", deadline_what="Turn in the permission form", birthday="12-26")])
    host.day = SimpleNamespace(add_reminder=lambda what, when: reminders.append((what, when)) or True)
    reminders = []
    part.arrived(text("the form is due thursday! also my birthday is the 26th, can you come?"))
    button = [b for b in host.cards[-1]["buttons"] if b["do"] == "remind"][0]
    assert button["text"] == "Remind me Thursday" and not reminders
    part.told("remind", button["value"])
    assert reminders == [("Turn in the permission form", datetime(2026, 12, 23, 18))]
    assert "Birthdays: Alex Kim Saturday" in part.notes("briefing", cloud=True)


def test_it_remembers_after_a_restart(make):
    part, host = make(answers=[thought()])
    part.arrived(text())
    again, _ = make()
    assert again.messages.waiting()[0]["replies"] == thought()["replies"] and again.messages.find_person("Alex Kim")["asked"]


# Professors
PAGES = {
    "https://bio.example.edu/lin": "Dana Lin\nAssociate Professor of Neuroscience\nThe Lin Lab studies how the hippocampus stores new memories during sleep in mice.\nSelected work: Sleep Spindles Shape Early Memory in Mice\ndana.lin [at] example [dot] edu",
    "https://bio.example.edu/okoro": "Femi Okoro\nProfessor of Biology\nOur group asks how heart cells repair themselves after injury in young zebrafish.",
    "https://bio.example.edu/wrong": "Page not found"}


def professor(name="Dana Lin", page="https://bio.example.edu/lin", quote="how the hippocampus stores new memories during sleep", paper="Sleep Spindles Shape Early Memory in Mice", email="dana.lin@example.edu", **more):
    return {"name": name, "title": "Associate Professor", "school": "Example University", "place": "Austin, Texas", "near": True, "lab": "Lin Lab", "field": "memory and sleep", "email": email, "email_page": page, "page": page,
            "facts": [{"text": "Studies how the hippocampus stores memories during sleep", "url": page, "quote": quote}], "paper": paper, "paper_page": page, "takes_students": "", **more}


GOOD = {"subject": "Question about your sleep and memory research", "body": "Dear Professor Lin,\n\nI'm a high school student and I read about how your lab studies memories during sleep. I liked your paper “Sleep Spindles Shape Early Memory in Mice”. Is there any chance to help this summer? My resume is attached.\n\nThank you,\nSam"}
saved = lambda task: {"saved": True, "id": "d1", "body": task.split("<body>\n")[-1].split("\n</body>")[0]}


def test_only_what_is_on_the_page_is_kept(make):
    part, host = make(answers=[{"professors": [professor(), professor("Femi Okoro", "https://bio.example.edu/okoro", "how heart cells repair themselves after injury", "A Paper Nobody Ever Wrote About Hearts", "okoro@example.edu"),
                                               professor("Pat Ghost", "https://bio.example.edu/wrong"), professor("Ann Other", "https://bio.example.edu/lin")]}])
    assert "On it" in part.answer("Find me five professors who study memory")
    lin, okoro = part.professors.list
    assert lin["paper"]["title"].startswith("Sleep Spindles") and lin["email"] == "dana.lin@example.edu" and lin["facts"][0]["url"] == lin["page"]
    assert okoro["paper"] is None and okoro["email"] == "" and "isn't on that page" in okoro["doubts"][0]
    assert host.tasks[0][1]["web"] and "hasn't said where" in host.tasks[0][0] and "left out 2" in host.jobs[0][2]


def test_near_you_first(make):
    part, host = make(answers=[{"professors": [professor(near=False), professor("Femi Okoro", "https://bio.example.edu/okoro", "how heart cells repair themselves after injury")]}])
    part.told("settings", {"near": "Austin, Texas"})
    part.start_finding(2)
    assert "near Austin, Texas. Look there first" in host.tasks[0][0] and part.professors.ready()[0]["name"] == "Femi Okoro"


def test_a_made_up_paper_is_never_saved(make):
    fake = {**GOOD, "body": GOOD["body"].replace("Sleep Spindles Shape Early Memory in Mice", "Dreams and the Memory of Whales")}
    part, host = make(answers=[{"professors": [professor()]}, fake, fake])
    part.start_finding(1)
    said = part.professors.draft(part.professors.list[0])
    assert "Dreams and the Memory of Whales" in said and part.professors.list[0]["state"] == "found"
    assert not any(how.get("google") for _, how in host.tasks)
    p = {**part.professors.list[0], "paper": None}
    assert any("haven't been able to check" in x for x in part.professors.problems({**GOOD, "body": "Dear Professor Lin, I read your recent paper on dreams."}, p, []))
    assert any("4.0" in x for x in part.professors.problems({**GOOD, "body": GOOD["body"] + " I have a 4.0 GPA."}, part.professors.list[0], []))


def test_emails_are_only_drafts(make):
    part, host = make(answers=[{"professors": [professor()]}, GOOD, saved])
    part.learn_style([{"kind": "email", "when": "2026-10-01", "to": "professor", "text": "Dear Professor Vale,\n\nMy name is Sam and I read about your work on frogs. Would you have time to talk?\n\nThank you,\nSam"}])
    part.answer("draft an email to one professor who studies memory") or part.start_writing(1)
    p = part.professors.list[0]
    assert p["state"] == "drafted" and p["emails"][0]["in_gmail"] and not p["emails"][0]["changed"]
    write, keep = host.tasks[1], host.tasks[2]
    assert "work on frogs" in write[1]["system"] and keep[1]["google"] == ("gmail_draft",) and "Don't send it" in keep[0]
    assert host.sent == [] and "Gmail drafts" in host.jobs[-1][2]


def test_a_draft_that_was_changed_is_noticed(make):
    part, host = make(answers=[{"professors": [professor()]}, GOOD, {"saved": True, "id": "1", "body": "Something else"}])
    part.start_finding(1)
    part.professors.draft(part.professors.list[0])
    assert part.professors.list[0]["emails"][0]["changed"]


def test_two_follow_ups_a_week_or_so_apart(make):
    again = {"subject": "Re: Question about your sleep and memory research", "body": "Dear Professor Lin,\n\nI wanted to check if you saw my last email. I'd still love to help in your lab.\n\nThank you,\nSam"}
    part, host = make(answers=[{"professors": [professor()]}, GOOD, saved])
    part.start_writing(1)
    host.clock += timedelta(days=30)
    part.look()
    assert len(part.professors.list[0]["emails"]) == 1  # not sent yet, so there's nothing to follow up on
    assert "follow-up" in part.answer("I sent the email to Professor Lin")
    host.clock += timedelta(days=6)
    part.look()
    assert len(part.professors.list[0]["emails"]) == 1
    host.clock, host.answers = host.clock + timedelta(days=1), [again, saved]
    part.look(), part.look()
    assert [e["again"] for e in part.professors.list[0]["emails"]] == [0, 1] and "follow-up to Professor Lin" in host.said[-1]
    part.told("prof_sent", part.professors.list[0]["id"])
    assert part.professors.list[0]["state"] == "followed"
    host.clock, host.answers = host.clock + timedelta(days=8), [again, saved]
    part.look()
    part.professors.mark("Lin", "sent")
    host.clock += timedelta(days=30)
    part.look()
    assert [e["again"] for e in part.professors.list[0]["emails"]] == [0, 1, 2] and host.sent == []


def test_a_reply_stops_the_follow_ups(make):
    part, host = make(answers=[{"professors": [professor()]}, GOOD, saved, thought(relation="professor", needs_reply=True)])
    part.start_writing(1)
    part.professors.mark("Dana Lin", "sent")
    part.arrived(text("Thanks for writing. Could we talk next week?", who="Dana Lin", app="Gmail", to="dana.lin@example.edu"))
    host.clock += timedelta(days=20)
    part.professors.check_follow_ups()
    assert part.professors.list[0]["state"] == "replied" and len(part.professors.list[0]["emails"]) == 1 and "wrote back" in host.said[0]


def test_a_name_that_leads_home_is_not_public(monkeypatch):
    where = {"home.example.edu": "10.0.0.5", "bio.example.edu": "93.184.215.14"}
    monkeypatch.setattr(pages.socket, "getaddrinfo", lambda host, *a, **k: [(0, 0, 0, "", (where[host], 443))])
    assert pages.is_public("https://bio.example.edu/lin") and not pages.is_public("https://home.example.edu/lin")


def test_pages():
    words = pages.words_in("<html><script>var x='Ghost Paper Title'</script><p>Dana&nbsp;Lin</p><a href='mailto:d.lin@example.edu?subject=x'>Email</a><i>Sleep</i>–Memory</html>")
    assert "Ghost" not in words and pages.has(words, "dana lin") and pages.has_address(words, "d.lin@example.edu") and pages.has(words, "Sleep Memory") and not pages.has(words, "eep memory")
    assert not pages.has_address("d.lin@example.education", "d.lin@example.edu")
    for bad in ("http://example.com", "https://127.0.0.1/", "https://localhost/", "https://[::1]/", "file:///etc/hosts", "https://user@10.0.0.1/", "https://192.168.1.1/admin"):
        assert not pages.is_public(bad) and pages.read(bad) == ""


# What you can say, and what the screen gets
@pytest.mark.parametrize("said", ["what's the weather", "find my chemistry notes", "write an essay about professors", "text Alex I'm late", "is Alex my friend", "what do professors do", "reply", "who won the game"])
def test_other_things_are_left_alone(make, said):
    part, host = make()
    assert part.answer(said) is None and not part.wants(said) and not host.jobs


@pytest.mark.parametrize("said,count,topic", [("Find me five professors who study memory.", 5, "memory"), ("find 3 neuroscience professors near Austin", 3, "neuroscience"), ("find me professors", 5, ""), ("get me a professor who works on heart cells", 1, "heart cells")])
def test_finding_out_loud(make, said, count, topic):
    part, host = make()
    calls = []
    part.professors.find = lambda *a: calls.append(a[:3]) or "ok"
    assert part.answer(said) and calls[0][:2] == (count, topic) and calls[0][2] == ("Austin" if "Austin" in said else "")


def test_the_screen_gets_plain_data(make):
    part, host = make(answers=[thought()])
    part.learn_style(essays(SHORT))
    part.arrived(text())
    d = json.loads(json.dumps(part.data()))
    assert d["waiting"][0]["replies"] and d["people"][0]["name"] == "Alex Kim" and d["style"][0]["lines"][0].startswith("You write sentences of about")
    assert part.start() is None and host.regular[0][0] == 300
    assert json.loads(json.dumps(host.cards)) == host.cards
