"""Google's and Groq's free models, against pretend ones on this Mac. Nothing is ever sent to the real services."""
import json
import threading
import time
import tomllib
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event
from types import SimpleNamespace as Bag

import pytest

from vector.brain import free as module
from vector.brain.base import Brain, BrainError
from vector.brain.free import FreeBrain
from vector.brain.switchboard import Switchboard
from vector.core.session import Session

SETTINGS = tomllib.loads((Path(__file__).parents[1] / "settings.toml").read_text())["brains"]
QWEN, SMALL, BIG, LITE, HELIUM, HYDROGEN = "qwen/qwen3.8-27b", "openai/gpt-oss-20b", "openai/gpt-oss-120b", "gemini-3.5-flash-lite", "gemini-helium", "gemini-4-hydrogen"


@pytest.fixture
def web():
    """Both services at once. `says` maps a model to words, "slow", or (status, body, headers). `keys` are the ones that work."""
    box = Bag(says={}, seen=[], keys={"google": "g-key", "groq": "q-key"}, offers={"google": [HELIUM, HYDROGEN, LITE], "groq": [QWEN, SMALL, BIG]}, heads={}, refuse=401, why="{}")
    class Pretend(BaseHTTPRequestHandler):
        log_message = lambda *a: None
        def give(self, code, body, heads={}): self.send_response(code); [self.send_header(k, v) for k, v in heads.items()]; self.end_headers(); self.wfile.write(body.encode())
        def who(self): return self.path.split("/")[1], self.headers["Authorization"].removeprefix("Bearer ")
        def do_GET(self):
            at, key = self.who(); box.seen.append((at, key, "models"))
            self.give(200, json.dumps({"data": [{"id": ("models/" if at == "google" else "") + m} for m in box.offers[at]]})) if key == box.keys[at] else self.give(box.refuse, box.why)
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); at, key = self.who(); box.seen.append((at, key, body["model"], body)); does = box.says.get(body["model"], "Hello there.")
            does = does(body) if callable(does) else does
            if key != box.keys[at]: does = (401, "bad key")
            if does == "slow": time.sleep(1.2); does = "late"
            if isinstance(does, tuple): return self.give(does[0], json.dumps({"error": {"message": does[1]}}), does[2] if len(does) > 2 else {})
            self.give(200, "".join(f"data: {json.dumps({'choices': [{'delta': {'content': w + ' '}}]})}\n\n" for w in does.split()) + "data: [DONE]\n\n", box.heads.get(body["model"], {}))
    server = ThreadingHTTPServer(("127.0.0.1", 0), Pretend); threading.Thread(target=server.serve_forever, args=(.02,), daemon=True).start(); s = json.loads(json.dumps(SETTINGS["free"]))
    for name in ("google", "groq"): s[name]["address"] = f"http://127.0.0.1:{server.server_port}/{name}"
    b = box.brain = FreeBrain(s); b.keys = dict(box.keys); box.ask = lambda effort="easy": "".join(b.reply([{"role": "user", "content": "hi"}], Event(), effort)).strip()
    box.asked = lambda: [x[2] for x in box.seen if x[2] != "models"]; yield box; server.shutdown()


# Which one answers
def test_groq_takes_easy_questions_without_stopping_to_think(web): assert web.ask("easy") == "Hello there." and web.asked() == [QWEN] and web.seen[-1][3]["reasoning_effort"] == "none"


def test_google_stands_in_for_claude(web): assert web.ask("strong") == "Hello there." and web.asked() == [HELIUM] and web.seen[-1][3]["reasoning_effort"] == "low"


def test_each_service_only_ever_sees_its_own_key(web): web.ask("easy"); web.ask("strong"); web.brain.check("google"); web.brain.check("groq"); assert {(x[0], x[1]) for x in web.seen} == {("google", "g-key"), ("groq", "q-key")}


def test_they_have_names_you_can_say(web): assert (web.brain.named("easy"), web.brain.named("strong")) == ("Qwen3.8 27B", "Gemini Helium")


def test_openrouter_is_gone(): assert "openrouter" not in json.dumps(SETTINGS).lower() and "openrouter" not in Path(module.__file__).read_text().lower()


# When one can't
def test_the_next_model_steps_in(web): web.says = {QWEN: (503, "down")}; assert web.ask() == "Hello there." and web.asked() == [QWEN, SMALL]


def test_one_that_just_failed_is_left_alone_for_a_bit(web): web.says = {QWEN: (503, "down")}; web.ask(); web.seen.clear(); web.ask(); assert web.asked() == [SMALL]


def test_groq_backs_up_google(web): web.says = {HELIUM: (503, "x"), HYDROGEN: (503, "x")}; assert web.ask("strong") == "Hello there." and web.asked()[-1] == BIG


def test_google_backs_up_groq(web): web.says = {QWEN: (503, "x"), SMALL: (503, "x")}; assert web.ask() == "Hello there." and web.asked()[-1] == LITE


def test_with_one_key_that_service_does_everything(web):
    web.brain.keys = {"groq": "q-key"}; web.ask("strong"); assert web.asked() == [BIG]
    web.brain.keys = {"google": "g-key"}; web.ask("easy"); assert web.asked()[-1] == LITE


def test_nothing_is_asked_without_a_key(web):
    web.brain.keys = {}
    with pytest.raises(BrainError, match="no key"): web.ask()
    assert not web.seen and not web.brain.spare() and web.brain.unavailable_reason()


def test_when_nobody_can_it_says_so(web):
    web.says = dict.fromkeys([QWEN, SMALL, LITE], (503, "x"))
    with pytest.raises(BrainError, match="busy"): web.ask()


def test_a_model_they_stop_offering_is_skipped(web): web.offers["google"] = [HYDROGEN, LITE]; assert web.brain.check("google") == "" and web.brain.named("strong") == "Gemini 4 Hydrogen"


def test_one_that_wont_be_told_how_to_think_still_answers(web): web.says = {QWEN: lambda body: (400, "no such setting") if "reasoning_effort" in body else "Fine."}; assert web.ask() == "Fine." and web.asked() == [QWEN, QWEN]


def test_thinking_out_loud_is_never_heard(web): web.says = {QWEN: "<think>hmm let me see</think> Lima."}; assert web.ask() == "Lima."


# Keys
def test_a_bad_key_only_stops_its_own_service(web):
    web.brain.keys["groq"] = "wrong"; assert web.ask() == "Hello there." and web.asked()[-1] == LITE and "Groq" in web.brain.trouble["groq"] and web.brain.unavailable_reason() is None


@pytest.mark.parametrize("code", [400, 401, 403])
def test_checking_a_key_says_if_it_is_wrong(web, code): web.refuse = code; web.brain.keys["google"] = "wrong"; assert "Google didn't accept" in web.brain.check("google"); web.brain.keys["google"] = "g-key"; assert web.brain.check("google") == "" and not web.brain.trouble


def test_google_says_a_key_is_bad_with_a_400(web):
    web.says = dict.fromkeys([HELIUM, HYDROGEN, LITE], (400, "Please pass a valid API key")); web.brain.keys = {"google": "stopped-working"}
    with pytest.raises(BrainError, match="Google didn't accept your key"): web.ask("strong")
    assert web.asked() == [HELIUM], "it doesn't try the same bad key on every model"


def test_a_new_key_starts_fresh(web): web.says = {HELIUM: (404, "x")}; web.ask("strong"); assert web.brain.resting(f"google:{HELIUM}"); web.brain.check("google"); assert not web.brain.resting(f"google:{HELIUM}")


def test_it_says_when_google_wants_you_verified_first(web): web.refuse, web.why = 403, '{"error": {"status": "FREE_TIER_VERIFICATION_REQUIRED"}}'; web.brain.keys["google"] = "new"; assert "verify" in web.brain.check("google") and "accept" not in web.brain.trouble["google"]


# Running out
def test_groq_says_how_many_are_left(web): web.heads = {QWEN: {"x-ratelimit-remaining-requests": "93"}}; web.ask(); assert web.brain.left["groq"] == 93


def test_a_used_up_day_rests_that_model_until_it_resets(web):
    web.says = {QWEN: (429, "Rate limit", {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "2h30m5.5s"})}; web.ask(); assert 8990 < web.brain.resting(f"groq:{QWEN}") < 9010 and web.asked() == [QWEN, SMALL]


def test_a_busy_minute_is_only_a_short_rest(web): web.says = {QWEN: (429, "Rate limit", {"x-ratelimit-remaining-requests": "50", "retry-after": "7"})}; web.ask(); assert 0 < web.brain.resting(f"groq:{QWEN}") <= 7


def test_googles_day_starts_over_at_midnight_in_california(web, monkeypatch):
    from zoneinfo import ZoneInfo
    monkeypatch.setattr(module, "now_there", lambda: datetime(2026, 12, 22, 21, 0, tzinfo=ZoneInfo("America/Los_Angeles"))); web.says = {HELIUM: (429, "Quota exceeded for quota metric GenerateRequestsPerDayPerProjectPerModel-FreeTier")}; web.ask("strong"); assert 10_700 < web.brain.resting(f"google:{HELIUM}") < 10_900 and web.asked() == [HELIUM, HYDROGEN]


def test_google_saying_no_again_and_again_rests_it_longer(web):
    web.says = {HELIUM: (429, "quota_exceeded")}; rests = []
    for _ in range(3): web.brain._tired.clear(); web.ask("strong"); rests.append(web.brain.resting(f"google:{HELIUM}"))
    assert rests[0] <= 60 < rests[1] < rests[2] and rests[2] > 3000


def test_used_up_everywhere_says_so(web):
    gone = (429, "x", {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "5h0m0s"}); web.says = {QWEN: gone, SMALL: gone, LITE: (429, "PerDay")}
    with pytest.raises(BrainError): web.ask()
    assert not web.brain.spare() and web.brain.unavailable_reason() is None, "the ones for when Claude runs out are still there"


# Stopping
def test_stopping_is_quick(web): web.says = {QWEN: "slow"}; stop = Event(); t = time.monotonic(); threading.Timer(.15, stop.set).start(); assert "".join(web.brain.reply([], stop, "easy")) == "" and time.monotonic() - t < .9


def test_one_that_takes_too_long_is_passed_over(web, monkeypatch): web.says = {QWEN: "slow"}; monkeypatch.setitem(module.PATIENCE, "easy", .2); assert web.ask() == "Hello there." and web.asked() == [QWEN, SMALL]


# Putting a key in
@pytest.fixture
def app(monkeypatch):
    from vector import app as V
    kept, said, shown = {}, [], []; monkeypatch.setattr(V.keychain, "save", lambda name, secret: kept.update({name: secret}) or True); monkeypatch.setattr(V.keychain, "forget", lambda name: kept.pop(name, None)); monkeypatch.setattr(V.AppHelper, "callAfter", lambda do, *a: do(*a))
    brain = Bag(keys={}, trouble={}, check=lambda which: "" if brain.keys[which] == "a-good-key-from-them" else f"{which} didn't accept that key.", forget=lambda which: brain.keys.pop(which, None), names={"google": "Google", "groq": "Groq"})
    me = Bag(brains=Bag(free=brain), bus=Bag(send=lambda what, words: said.append(words)), hud=Bag(hear=lambda *a: said.append(a[1])), showFree=lambda: shown.append(1), kept=kept, said=said, shown=shown); me.connect = lambda which, typed: (monkeypatch.setattr(V.login, "ask", lambda *a: typed and {"key": typed}), V.VectorApp.connectFree(me, which)); me.forget = lambda which: V.VectorApp.forgetFree(me, which); return me


def wait(what):
    ends = time.monotonic() + 2
    while not what() and time.monotonic() < ends: time.sleep(.01)
    assert what()


def test_a_key_that_works_is_kept(app): app.connect("groq", "a-good-key-from-them"); wait(lambda: app.said); assert app.kept == {"free-groq": {"key": "a-good-key-from-them"}} and app.brains.free.keys["groq"]


def test_a_key_that_doesnt_is_not(app): app.connect("google", "a-bad-key-from-somewhere"); wait(lambda: app.said); assert not app.kept and not app.brains.free.keys and "accept" in app.said[0]


def test_a_bad_new_key_leaves_the_good_old_one(app): app.connect("groq", "a-good-key-from-them"); wait(lambda: app.kept); app.said.clear(); app.connect("groq", "a-bad-key-from-somewhere"); wait(lambda: app.said); assert app.kept["free-groq"]["key"] == app.brains.free.keys["groq"] == "a-good-key-from-them"


def test_controls_shows_each_service_on_its_own(web):
    web.brain.keys = {"groq": "wrong"}; web.brain.check("groq"); google, groq = web.brain.state(); assert (google["id"], google["name"], google["on"], google["model"], google["job"]) == ("google", "Google", False, "Gemini Helium", "strong") and groq["on"] and "accept" in groq["says"] and groq["job"] == "easy" and "wrong" not in json.dumps(web.brain.state())


def test_removing_a_key(app): app.connect("groq", "a-good-key-from-them"); wait(lambda: app.kept); app.forget("groq"); assert not app.kept and not app.brains.free.keys


# Who answers
class Local(Brain):
    ready = True
    def reply(self, m, c, e=None): yield "local"
class Claude(Brain):
    cloud, reason = True, None
    signed_in = True
    def unavailable_reason(self): return self.reason
    def reply(self, m, c, e=None): yield "claude"
class Free(Brain):
    cloud, trusted, reason, easy = True, False, None, True
    def unavailable_reason(self): return self.reason
    def spare(self): return not self.reason and self.easy
    def named(self, effort): return "Nemo 3" if effort == "easy" else "Gemini 5"
    def reply(self, m, c, e=None): yield "free"


def board():
    here = "tests.test_free:"; b = Switchboard({"brain": {"active": "auto"}, "brains": {"local": {"engine": here + "Local", "label": "Qwen4 35B"}, "free": {"engine": here + "Free", "label": "Free"}, "claude": {"engine": here + "Claude", "label": "Claude"}}}, free_gb=lambda: 20); return b


def test_who_answers_what():
    b = board(); assert b.pick("Tell me a joke").label == "Nemo 3" and b.pick("Explain osmosis").brain is b.cloud and b.pick("Use Qwen: tell me a joke").brain is b.brains["local"]
    b.free.easy = False; assert b.pick("Tell me a joke").brain is b.brains["local"], "none left today"; b.cloud.reason = "Claude is nearly used up."; p = b.pick("Explain osmosis"); assert (p.label, p.effort, p.notice) == ("Gemini 5", "strong", "Claude is nearly used up. I'll use Gemini for now.") and b.cloud_can_cover()
    b.free.reason = "x"; p = b.pick("Explain osmosis"); assert p.brain is b.brains["local"] and not b.cloud_can_cover()


def test_who_steps_in_for_whom():
    b = board(); easy = b.pick("Tell me a joke"); assert b.after(easy, "busy").brain is b.cloud; b.cloud.reason = "gone"; assert b.after(easy, "busy").brain is b.brains["local"]; b.cloud.reason = None
    claude = b.pick("Explain osmosis"); second = b.after(claude, "lost"); assert second.brain is b.free; third = b.after(second, "busy"); assert third.brain is b.brains["local"] and b.after(third, "x") is None


def test_a_free_model_never_hears_anything_about_you():
    b = board(); s = Session.__new__(Session); s.brains, s.history, s.call_you, s.rules, s.remember = b, [], "Sam", ("Their scale is A 92",), 12; s.notebook = Bag(for_brain=lambda: "Plays trumpet"); s._remember("what do I have today", "Dentist at four.", False, personal=True); s._remember("read my texts", "Mia says hi", False, private=True); s._remember("what is osmosis", "Water moving.", False)
    told = json.dumps(s._messages("and in plants?", b.free)); assert "Water moving" in told and "and in plants?" in told
    for secret in ("Dentist", "Mia", "Sam", "trumpet", "A 92", "today\\"): assert secret not in told, secret
    claude = json.dumps(s._messages("x", b.cloud)); assert "Dentist" in claude and "Sam" in claude and "Mia" not in claude
