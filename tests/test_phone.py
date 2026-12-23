"""Texting and calling Vector from your phone. Nothing real is sent, heard or opened."""
import json
import re
import time
from threading import Event
from types import SimpleNamespace as Bag

import numpy as np
import pytest
from starlette.testclient import TestClient

from vector.brain.base import BrainError
from vector.hands.approvals import Approvals
from vector.phone import link, talk
from vector.phone.push import Push, b64, clean, lock, raw
from vector.phone.server import Doorkeeper, allowed_host, build
from vector.phone.talk import BYE, Call, Chat, for_phone, packed


class Brain:
    cloud, brain, trusted = True, None, True
    def __init__(self, *pieces, problem="", hold=None): self.pieces, self.problem, self.hold, self.seen = pieces, problem, hold, []
    def reply(self, messages, cancel, effort=None):
        self.seen.append(messages[-1]["content"])
        if self.problem: raise BrainError(self.problem)
        for p in self.pieces:
            if self.hold: self.hold.wait(3)
            yield p


class Session:
    _ready, fill_after, call_you, facts, state = True, 0, "Sam", None, "idle"
    def __init__(self): self.kept, self.learned, self._fillers, self.said, self.heard = [], [], {}, [], ""; self.voice, self.ears = Bag(speak=self.speak), Bag(transcribe=lambda sound: self.heard)
    def speak(self, words): self.said.append(words); return np.zeros(2400, np.float32)
    def before(self, text): return {"flip a coin": "Heads."}.get(text)
    def learned_from(self, asked, answered): self.learned.append((asked, answered))
    def _messages(self, asked, brain): return [{"role": "user", "content": asked}]
    def _remember(self, *a): self.kept.append(a)
    def reread(self): pass


class App:
    def __init__(self, *pieces, **more):
        self.brain, self.session, self.popped, self.pressed, self.jobs = Brain(*pieces, **more), Session(), [], [], Bag(stop=lambda: None)
        self.brains = Bag(auto=True, pick=lambda text: Bag(brain=self.brain, effort="medium", notice=""), after=lambda pick, why: Bag(brain=self.spare, effort=None, notice="Offline.") if pick.brain is not self.spare else None)
        self.spare = Brain("From the Mac."); self.spare.cloud = False; self.chat = Chat(self); self.approvals = Approvals(patience=2, away=2); self.approvals.elsewhere = self.chat.where_to_ask
    def cardsFor(self, text): return [{"id": "day", "kind": "day", "next": "Bio", "when": "3 PM", "minutes": 9, "buttons": [{"text": "Open", "do": "look"}]}] if "next" in text else []
    def popSoon(self, card): self.popped.append(card)
    def phoneChanged(self): pass
    def told(self, what, value): self.pressed.append((what, value))


class Line(list):
    def put(self, item): self.append(item)
    def of(self, what): return [v for w, v in self if w == what]


@pytest.fixture
def make():
    def go(*pieces, **more): app = App(*pieces, **more); line = Line(); app.chat.connect(line); return app, app.chat, line
    return go


def until(what, secs=2):
    ends = time.monotonic() + secs
    while not what() and time.monotonic() < ends: time.sleep(.005)
    assert what()


# Getting in
def test_a_phone_needs_the_code_once_and_then_its_own_key(tmp_path):
    now = [100.0]; door = Doorkeeper(tmp_path / "phones.json", lambda: now[0]); assert not door.pair("", "x") and not door.pair("000000", "x")
    code = door.new_code(); wrong = f"{(int(code) + 1) % 10 ** 6:06}"; assert not door.pair(wrong, "x"); key = door.pair(code, "iPhone<script>"); assert door.knows(key) and not door.knows("") and not door.knows(key + "x") and not door.pair(code, "again")
    kept = (tmp_path / "phones.json"); assert key not in kept.read_text() and code not in kept.read_text() and door.phones[0]["name"] == "iPhonescript" and kept.stat().st_mode & 0o77 == 0
    assert Doorkeeper(kept).knows(key), "it's still paired after Vector closes"; door.forget(); assert not door.knows(key) and not Doorkeeper(kept).knows(key)


def test_guessing_the_code_or_waiting_too_long_locks_it(tmp_path):
    now = [0.0]; door = Doorkeeper(tmp_path / "p.json", lambda: now[0]); code = door.new_code(); bad = f"{(int(code) + 7) % 10 ** 6:06}"
    for _ in range(5): assert door.pair(bad, "x") is None
    assert door.pair(code, "x") is None and door.code == ""; code = door.new_code(); now[0] = 601; assert door.pair(code, "x") is None


@pytest.mark.parametrize("host, ok", [("vector.tail12.ts.net", True), ("127.0.0.1:8740", True), ("localhost:8740", True), ("evil.com", False), ("vector.ts.net.evil.com", False), ("ts.net", False), ("", False), ("192.168.1.4:8740", False)])
def test_only_the_private_address_works(host, ok): assert allowed_host(host) is ok


@pytest.fixture
def web(make, tmp_path):
    app, chat, line = make("Hi."); door = Doorkeeper(tmp_path / "p.json"); key = door.pair(door.new_code(), "iPhone"); return Bag(app=app, chat=chat, line=line, door=door, auth={"Authorization": f"Bearer {key}"}, page=TestClient(build(chat, door), base_url="https://vector.tail12.ts.net"))


def test_nobody_gets_in_without_a_key(web):
    for r in (web.page.post("/do", json={"do": "say", "text": "x"}), web.page.post("/hear", content=b"00"), web.page.get("/events"), web.page.post("/do", json={"do": "say"}, headers={"Authorization": "Bearer nope"})): assert r.status_code == 401
    assert web.page.post("/pair", json={"code": "123456"}).status_code == 403 and not web.line.of("you")
    assert web.page.post("/do", json={"do": "say", "text": "x"}, headers={**web.auth, "Origin": "https://evil.com"}).status_code == 403 and web.page.get("/", headers={"Host": "evil.com"}).status_code == 403


def test_the_page_and_nothing_else_is_served(web):
    r = web.page.get("/"); assert r.status_code == 200 and "Text Vector" in r.text and "default-src 'self'" in r.headers["Content-Security-Policy"] and "server" not in r.headers
    for name in ("phone.js", "phone.css", "core.js", "cards.js", "cards.css", "ears.js", "sw.js", "manifest.json", "icon.png"): assert web.page.get(f"/{name}").status_code == 200, name
    for name in ("phones.json", "talk.py", "phone.html", "..%2Fserver.py", "%2e%2e/%2e%2e/settings.toml", "hud.js"): assert web.page.get(f"/{name}").status_code == 404, name


def test_a_paired_phone_can_text(web):
    assert web.page.post("/do", json={"do": "say", "text": "hello"}, headers=web.auth).status_code == 200; until(lambda: web.line.of("done")); assert web.line.of("you") == ["hello"] and "".join(web.line.of("piece")) == "Hi."
    assert web.page.post("/do", json=["nonsense"], headers=web.auth).status_code == 400 and web.page.post("/hear", content=b"0" * 300_000, headers=web.auth).status_code == 413; web.door.forget(); assert web.page.post("/do", json={"do": "say", "text": "x"}, headers=web.auth).status_code == 401


# Texting
def test_a_text_is_answered_in_writing_only(make):
    app, chat, line = make("It's at ", "three.\n", "- bring a pen"); chat.say("when is bio"); until(lambda: line.of("done")); assert "".join(line.of("piece")) == "It's at three.\n- bring a pen" and not line.of("audio") and not app.session.said
    assert "by text from their phone] when is bio" in app.brain.seen[0]; [(asked, said, cut, private, _)] = app.session.kept; assert said == "It's at three.\n- bring a pen" and not cut and not private and app.session.learned and chat.everything()["chat"][-1][:2] == ["vector", "It's at three.\n- bring a pen"]


def test_two_texts_in_a_row_both_get_an_answer(make):
    app, chat, line = make("ok"); chat.say("one"); chat.say("two"); until(lambda: len(line.of("done")) == 2); assert [s[-3:] for s in app.brain.seen] == ["one", "two"]


def test_stop_ends_what_its_writing_and_what_was_waiting(make):
    hold = Event(); app, chat, line = make("a ", "b ", "c", hold=hold); chat.say("one"); chat.say("two"); until(lambda: app.brain.seen); chat.say("stop"); hold.set(); until(lambda: line.of("done")); time.sleep(.05); assert len(app.brain.seen) == 1 and "".join(line.of("piece")) != "a b c"


def test_when_claude_cant_answer_the_mac_steps_in(make): app, chat, line = make(problem="Offline."); chat.say("hi"); until(lambda: line.of("done")); assert "".join(line.of("piece")) == "Offline. From the Mac."


def test_cards_go_where_you_are(make):
    app, chat, line = make('Sure. <card>{"kind": "number", "value": "42", "title": "Answer"}</card>'); chat.say("whats next"); until(lambda: line.of("done")); day, made = line.of("card"); assert day["buttons"] == [] and made["value"] == "42" and "card" not in "".join(line.of("piece")) and not app.popped
    chat.say("whats next", "mac"); until(lambda: len(line.of("done")) == 2); assert len(app.popped) == 2 and len(line.of("card")) == 2


def test_a_card_on_your_phone_can_only_do_what_it_shows(make):
    app, chat, line = make(); chat.show({"id": "a", "kind": "text", "part": "study", "buttons": [{"text": "Quiz", "do": "video_quiz"}, {"text": "Open", "do": "look"}], "items": [{"text": "x", "open": "/etc/hosts"}, {"text": "y", "open": "https://a.example"}]})
    [c] = line.of("card"); assert [b["do"] for b in c["buttons"]] == ["video_quiz"] and "open" not in c["items"][0] and c["items"][1]["open"]
    for id, what in (("a", "look"), ("a", "permit"), ("b", "video_quiz"), ("a", "choice")): chat.press(id, what, 1)
    assert not app.pressed; chat.press("a", "video_quiz", 1); chat.press("a", "stop_timer", "tea"); assert app.pressed == [("part", {"name": "study", "what": "video_quiz", "value": 1}), ("stop_timer", "tea")]


# Asking you first
def test_questions_come_to_your_phone_when_thats_where_you_are(make):
    app, chat, line = make("x"); spoken = []; app.approvals._say = spoken.append; got = []
    app.session.before = lambda text: got.append(app.approvals.ask("Shall I send this to Mia?", "“hi”")) or "Done."
    chat.say("text Mia hi"); until(lambda: line.of("ask")); assert chat.asking["text"] == "Shall I send this to Mia?" and not spoken and chat.everything()["asking"]; chat.say("yes"); until(lambda: line.of("done")); assert got == [True] and chat.asking is None and line.of("ask")[-1] is None
    chat.say("text Mia hi"); until(lambda: chat.asking); chat.say("what time is it"); until(lambda: len(got) == 2); assert got[1] is False, "anything but a yes is a no"
    chat.stop(); chat.spoke("voice"); app.approvals._patience = .05; assert app.approvals.ask("Shall I?") is False and spoken == ["Shall I?"]


def test_texts_stay_out_of_what_it_learns(make): app, chat, line = make("ok"); chat.say("read my texts"); until(lambda: line.of("done")); assert app.session.kept[0][3] is True and not app.session.learned


def test_news_reaches_your_phone_only_if_thats_where_you_were(make):
    app, chat, line = make("x"); assert chat.tell("Done.") is False and not line.of("vector"); chat.spoke("phone"); assert chat.tell("Your research is done.") is True and line.of("vector") == ["Your research is done."]; chat.leave(line); assert chat.tell("Later.") is False and chat.everything()["chat"][-1][1] == "Later."


# Calls
SPEECH, QUIET = np.full(512, .3, np.float32), np.zeros(512, np.float32)
def sound(*parts): return b"".join((np.tile(kind, n) * 32767).astype("<i2").tobytes() for kind, n in parts)


@pytest.fixture
def on_call(make, monkeypatch):
    monkeypatch.setattr(talk, "Talking", lambda: lambda frame: float(abs(frame).mean() > .1))
    def go(*pieces, **more): app, chat, line = make(*pieces, **more); chat.start_call(); line.clear(); app.session.said.clear(); return app, chat, line
    return go


def test_on_a_call_you_just_talk(on_call):
    app, chat, line = on_call("Bio is at three. ", "Bring a pen."); app.session.heard = "When is bio?"; chat.call.feed(sound((QUIET, 5), (SPEECH, 30), (QUIET, 30)), False); until(lambda: line.of("done"))
    assert line.of("you") == ["When is bio?"] and app.session.said == ["Bio is at three.", "Bring a pen."] and len(line.of("audio")) == 2 and "on a call" in app.brain.seen[0] and chat.state == "listening"


def test_stopping_to_think_keeps_the_first_half(on_call):
    hold = Event(); app, chat, line = on_call("Sunny.", hold=hold); app.session.heard = "What's the weather"; chat.call.feed(sound((SPEECH, 30), (QUIET, 30)), False); until(lambda: app.brain.seen); app.session.heard = "in Austin tomorrow?"; chat.call.feed(sound((SPEECH, 30), (QUIET, 30)), False); hold.set(); until(lambda: len(app.brain.seen) == 2)
    assert app.brain.seen[1].endswith("What's the weather In Austin tomorrow?") and [x[1] for x in chat.recent if x[0] == "you"] == ["What's the weather In Austin tomorrow?"]


@pytest.mark.parametrize("heard, stops", [("Stop.", True), ("Vector, stop.", True), ("Hey Vector, what about", True), ("Mom, where are my shoes?", False), ("Yeah, okay.", False)])
def test_only_stop_or_its_name_cuts_in(on_call, heard, stops):
    app, chat, line = on_call("x"); app.session.heard = heard; chat.call.feed(sound((SPEECH, 25), (QUIET, 15)), True); assert bool(line.of("hush")) is stops
    if heard.startswith("Hey"): app.session.heard = "Hey Vector, what about lunch?"; chat.call.feed(sound((QUIET, 20)), False); until(lambda: line.of("you")); assert line.of("you") == ["What about lunch?"]
    else: assert not line.of("you")


def test_answering_a_moment_early_still_counts(on_call): app, chat, line = on_call("ok"); app.session.heard = "Yes please, the second one."; chat.call.feed(sound((SPEECH, 10)), True); chat.call.feed(sound((SPEECH, 20), (QUIET, 30)), False); until(lambda: line.of("done")); assert line.of("you") == ["Yes please, the second one."]


def test_noise_and_mumbling_arent_requests(on_call): app, chat, line = on_call("x"); app.session.heard = "Mm-hmm."; chat.call.feed(sound((SPEECH, 12), (QUIET, 30), (SPEECH, 3), (QUIET, 30)), False); assert not line.of("you") and not app.brain.seen


@pytest.mark.parametrize("text, ends", [("Goodbye.", True), ("Okay, bye bye!", True), ("Thanks, that's all for now.", True), ("Hang up.", True), ("Bye, thanks Vector.", True), ("Say goodbye to the old plan and write a new one for me", False), ("That's all the milk we had, so add it to my list", False)])
def test_goodbye_ends_the_call(on_call, text, ends): assert bool(BYE.match(text)) is ends; app, chat, line = on_call("x"); app.session.heard = text; chat.call.feed(sound((SPEECH, 25), (QUIET, 30)), False); assert (chat.call is None) is ends and bool(line.of("ended")) is ends


def test_a_forgotten_call_hangs_up(on_call): app, chat, line = on_call("x"); chat.call.feed(sound((QUIET, int(121 * talk.PER_SECOND))), False); assert chat.call is None and line.of("ended")


def test_a_question_on_a_call_is_said_out_loud(on_call): app, chat, line = on_call("x"); app.approvals._away = .05; app.approvals.ask("Shall I send it?"); assert app.session.said == ["Shall I send it?"] and line.of("audio")


def test_the_voice_survives_the_trip():
    import base64
    t = np.arange(24000) / 24000; back = np.frombuffer(base64.b64decode(packed((.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float32))), "<i2") / 32_000; assert len(back) == 16000 and abs(back[2000:14000] - .5 * np.sin(2 * np.pi * 440 * np.arange(2000, 14000) / 16000)).max() < .01 and packed(np.zeros(0, np.float32)) == ""


# The private link
def test_the_link_knows_which_step_is_left(monkeypatch, tmp_path):
    monkeypatch.setattr(link, "app", lambda: None); assert link.status()["step"] == "install"; monkeypatch.setattr(link, "app", lambda: tmp_path); says = {}; monkeypatch.setattr(link, "_run", lambda *w, patience=20: Bag(stdout=says.get(w[0], ""), stderr=""))
    assert link.status()["step"] == "sign_in"; says["status"] = json.dumps({"BackendState": "NeedsLogin", "Self": {"DNSName": ""}}); assert link.status()["step"] == "sign_in"
    says["status"] = json.dumps({"BackendState": "Running", "Self": {"DNSName": "vector.tail12.ts.net."}}); assert link.status() == {"step": "connect", "url": "https://vector.tail12.ts.net/"}; says["serve"] = '{"Proxy": "http://127.0.0.1:8740"}'; assert link.status()["step"] == "ready"
    says["serve"] = "To enable, visit:\n  https://login.tailscale.com/f/serve?node=abc\n"; assert link.serve() == "https://login.tailscale.com/f/serve?node=abc"


# Hands-free calls on the Mac
def test_on_a_mac_call_it_doesnt_need_its_name(monkeypatch):
    from vector.ears.wake import PER_SECOND, Wake
    ears = Bag(text="What's next today?", transcribe=lambda s: ears.text); got = []; w = Wake(ears, lambda: got.append("woke"), lambda s: got.append("asked"), lambda: got.append("gave up")); w._talking = lambda f: float(abs(f).mean() > .1); w.hung_up = lambda: got.append("hung up")
    feed = lambda kind, n: [w.feed(kind) for _ in range(n)]; feed(SPEECH, 30); feed(QUIET, 40); assert got == [], "off a call, it needs its name"; w.call = True; w._start_over(); feed(SPEECH, 30); feed(QUIET, 40); assert got == ["woke", "asked"]; got.clear()
    feed(SPEECH, 4); feed(QUIET, 40); assert got == [], "a cough"; ears.text = "Mm-hmm."; feed(SPEECH, 14); feed(QUIET, 40); assert got == ["woke", "gave up"]; got.clear(); feed(QUIET, int(121 * PER_SECOND)); assert got == ["hung up"]


@pytest.mark.parametrize("said, value", [("let's talk", True), ("Hey Vector, start a call", True), ("hands free mode", True), ("end the call", False), ("hang up", False)])
def test_you_can_start_and_end_a_call_by_asking(said, value): from vector.core.commands import spot; c = spot(said); assert c.do == "call" and c.value is value


@pytest.mark.parametrize("said", ["call mom", "call me Sam", "let's talk about bio", "can you call the dentist"])
def test_other_calls_arent_mixed_up(said): from vector.core.commands import spot; c = spot(said); assert c is None or c.do != "call"


# Notifications
UA = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
def subscribed(at="https://web.push.apple.com/abc"): return {"endpoint": at, "keys": {"p256dh": UA, "auth": "BTBZMqHH6r4Tts7J_aSIgg"}}


def test_the_lock_matches_the_standards_own_example():
    from cryptography.hazmat.primitives.asymmetric import ec
    once = ec.derive_private_key(int.from_bytes(raw("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw")), ec.SECP256R1())
    assert b64(lock(b"When I grow up, I want to be a watermelon", raw(UA), raw("BTBZMqHH6r4Tts7J_aSIgg"), raw("DGv6ra1nlYgDCS1FRnbzlw"), once)) == "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"


@pytest.mark.parametrize("at, ok", [("https://web.push.apple.com/x", True), ("https://fcm.googleapis.com/fcm/send/x", True), ("https://updates.push.services.mozilla.com/x", True), ("http://web.push.apple.com/x", False), ("https://evil.com/x", False), ("https://web.push.apple.com.evil.com/x", False),
                                    ("https://web.push.apple.com@evil.com/x", False), ("https://127.0.0.1/x", False), ("https://evilpush.apple.com/x", False), ("https://web.push.apple.com:8740/x", False), (5, False)])
def test_they_only_ever_go_to_a_real_service(at, ok): assert bool(clean(subscribed(at))) is ok and not clean({"endpoint": "https://web.push.apple.com/x", "keys": {"p256dh": "AAAA", "auth": "AAAA"}}) and not clean(None)


@pytest.fixture
def push(tmp_path, monkeypatch):
    """A paired phone with notifications on, and a pretend Apple that keeps what it's sent."""
    import httpx
    door = Doorkeeper(tmp_path / "p.json"); key = door.pair(door.new_code(), "iPhone"); door.set_push(door.mark(key), clean(subscribed())); box = Bag(door=door, sent=[], answers=[], push=Push(tmp_path / "push.pem", door, lambda: "https://vector.tail12.ts.net/")); monkeypatch.setattr(Push, "WAIT", 0)
    def post(url, content, headers, timeout): box.sent.append((url, content, headers)); a = box.answers.pop(0) if box.answers else 201; return httpx.Response(a) if isinstance(a, int) else (_ for _ in ()).throw(a)
    monkeypatch.setattr(httpx, "post", post); return box


def test_a_notification_is_signed_and_says_nothing_about_you(push, tmp_path):
    import jwt
    from cryptography.hazmat.primitives.asymmetric import ec
    push.push.send("Your essay is done.", topic="ask", keep=60); push.push.send("Again."); until(lambda: len(push.sent) == 2); url, content, h = push.sent[0]; token, k = re.fullmatch(r"vapid t=(\S+), k=(\S+)", h["Authorization"]).groups(); who = jwt.decode(token, ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw(k)), algorithms=["ES256"], audience="https://web.push.apple.com")
    assert url == "https://web.push.apple.com/abc" and who["sub"].startswith("mailto:") and "nihal" not in who["sub"] and 0 < who["exp"] - time.time() < 24 * 3600 and h["TTL"] in ("60", "43200") and b"essay" not in content and len(content) < 4096 and k == push.push.public
    assert push.sent[0][2]["Authorization"] == push.sent[1][2]["Authorization"], "Apple wants the same pass reused"; assert Push(tmp_path / "push.pem", push.door).public == k and (tmp_path / "push.pem").stat().st_mode & 0o77 == 0


def test_it_tries_again_but_gives_up_on_a_phone_that_turned_them_off(push):
    import httpx
    push.answers[:] = [503, httpx.ConnectError("offline"), 201]; push.push.send("x"); until(lambda: len(push.sent) == 3); assert push.push.on; push.answers[:] = [410]; push.push.send("x"); until(lambda: not push.push.on); assert len(push.sent) == 4 and push.door.phones[0]["name"] == "iPhone"


@pytest.fixture
def pocket(make, monkeypatch):
    """The phone has notifications on. `buzzed` is what it was sent."""
    monkeypatch.setattr(talk, "SEEN_WITHIN", .06)
    def go(*pieces, **more): app, chat, line = make(*pieces, **more); buzzed = []; chat.buzz, chat.can_buzz = lambda text, title="Vector", keep=0, topic="": buzzed.append((title, text)), lambda: True; return app, chat, line, buzzed
    return go


def test_it_buzzes_only_if_your_phone_isnt_showing_it(pocket):
    app, chat, line, buzzed = pocket("It's **done**, see https://a.example/b."); chat.say("one"); until(lambda: line.of("seen")); chat.seen(line.of("seen")[0]); time.sleep(.12); assert not buzzed, "it was on the screen"
    chat.say("two"); until(lambda: buzzed); assert buzzed == [("Vector", "It's done, see a.example")] ; chat.leave(line); chat.say("three"); until(lambda: len(buzzed) == 2)
    chat.say("four", "mac"); until(lambda: len(app.brain.seen) == 4); time.sleep(.1); assert len(buzzed) == 2, "that one was asked on the Mac"


def test_private_things_stay_off_your_lock_screen(pocket): app, chat, line, buzzed = pocket("Mia says hi"); chat.say("read my texts"); until(lambda: buzzed); assert buzzed == [("Vector", "Your answer is ready.")]


def test_a_question_buzzes_you_unless_its_answered_first(pocket):
    from threading import Thread
    app, chat, line, buzzed = pocket(); chat.spoke("phone"); got = []; ask = lambda: got.append(app.approvals.ask("Shall I send this to Mia?")); Thread(target=ask).start(); until(lambda: buzzed); assert buzzed == [("I need a yes or no", "Shall I send this to Mia?")]; chat.say("yes"); until(lambda: got == [True])
    Thread(target=ask).start(); until(lambda: chat.asking); app.approvals.answer(True); time.sleep(.12); assert len(buzzed) == 1, "it was answered on the Mac"


def test_news_buzzes_your_phone_so_the_mac_can_stay_quiet(pocket): app, chat, line, buzzed = pocket(); chat.leave(line); assert chat.tell("Tea is done.") is False and not buzzed; chat.spoke("phone"); assert chat.tell("Tea is done.") is True and buzzed == [("Vector", "Tea is done.")]


def test_your_phone_can_turn_them_on_and_off(web):
    buzzed = []; web.chat.buzz = lambda text, **k: buzzed.append(text); do = lambda **given: web.page.post("/do", json={"do": "push", **given}, headers=web.auth).status_code; assert do(sub=subscribed(), first=True) == 200 and web.door.phones[0]["push"]["auth"] and len(buzzed) == 1 and do(sub=subscribed()) == 200 and len(buzzed) == 1
    assert do(sub=subscribed("https://evil.com/x")) == 400 and web.door.phones[0]["push"]["endpoint"].startswith("https://web.push"); assert do(sub=None) == 200 and "push" not in web.door.phones[0]; web.chat._unseen[3] = Bag(cancel=lambda: buzzed.append("cancelled")); web.page.post("/do", json={"do": "got", "n": 3}, headers=web.auth); assert buzzed[-1] == "cancelled" and not web.chat._unseen
