"""The free models online, against a pretend OpenRouter on this Mac. Nothing is ever sent to the real one."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event
from types import SimpleNamespace as Bag

import pytest

from vector.brain import free as module, picker
from vector.brain.base import Brain, BrainError
from vector.brain.free import FreeBrain
from vector.brain.switchboard import Switchboard
from vector.core.session import Session


@pytest.fixture
def router(tmp_path, monkeypatch):
    """`says` maps a model to what it does: words, a status code, or "slow"."""
    monkeypatch.setattr(module, "LIST", tmp_path / "free.json"); box = Bag(says={}, seen=[], key=200, left=41, offers=["fast:free", "smart:free", "spare:free"], extra={})
    class Pretend(BaseHTTPRequestHandler):
        log_message = lambda *a: None
        def give(self, code, body, **head): self.send_response(code); [self.send_header(k.replace("_", "-"), v) for k, v in head.items()]; self.end_headers(); self.wfile.write(body)
        def do_GET(self):
            if self.path.endswith("/models"): box.seen.append(("models", self.headers.get("Authorization"))); return self.give(200, json.dumps({"data": [{"id": m, "name": f"Maker: {m[:-5].title()} (free)", "reasoning": {"mandatory": m.startswith("smart")}, **box.extra.get(m, {})} for m in box.offers]}).encode())
            self.give(box.key, json.dumps({"data": {"free_model_daily_requests": {"used": 9, "limit": 50, "remaining": box.left}}}).encode())
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); box.seen.append((body["model"], self.headers["Authorization"], body)); does = box.says.get(body["model"], "Hello there.")
            if does == "slow": time.sleep(1.2); does = "late"
            if isinstance(does, tuple): return self.give(does[0], json.dumps({"error": {"message": does[1]}}).encode(), **(does[2] if len(does) > 2 else {}))
            chunks = "".join(f"data: {json.dumps({'choices': [{'delta': {'content': w + ' '}}]})}\n\n" for w in does.split()); self.give(200, f": OPENROUTER PROCESSING\n\n{chunks}data: [DONE]\n\n".encode())
    server = ThreadingHTTPServer(("127.0.0.1", 0), Pretend); threading.Thread(target=server.serve_forever, daemon=True).start()
    b = box.brain = FreeBrain({"label": "Free", "address": f"http://127.0.0.1:{server.server_port}/api/v1", "quick": ["fast:free", "spare:free"], "strong": ["smart:free", "spare:free"], "keep_back": 15}); b.key = lambda: "sk-or-test"
    box.ask = lambda effort="easy": "".join(b.reply([{"role": "user", "content": "hi"}], Event(), effort)).strip(); yield box; server.shutdown()


def test_it_answers_and_counts(router):
    b = router.brain; b.refresh(); assert router.seen[0] == ("models", None), "looking at the list says nothing about you"; assert b.check() == "" and (b.left, b.limit) == (41, 50); assert router.ask() == "Hello there." and b.left == 40 and router.seen[-1][1] == "Bearer sk-or-test"
    assert router.seen[-1][2]["reasoning"] == {"enabled": False}; router.ask("strong"); assert router.seen[-1][0] == "smart:free" and router.seen[-1][2]["reasoning"] == {"effort": "low", "exclude": True} and b.named("strong") == "Smart"


def test_the_next_one_steps_in(router, monkeypatch):
    b = router.brain; router.says = {"fast:free": (503, "down"), "spare:free": "<think>hmm</think> From the spare."}; assert router.ask() == "From the spare."; router.seen.clear(); assert router.ask() == "From the spare." and [s[0] for s in router.seen] == ["spare:free"], "one that just failed is left alone for a bit"
    router.says["spare:free"] = (502, "down"); b._tired.clear()
    with pytest.raises(BrainError, match="busy"): router.ask()


def test_a_model_that_stops_being_free_is_dropped(router):
    b = router.brain; b.refresh(); router.extra["smart:free"] = {"expiration_date": "2020-01-01"}; b.refresh(); assert b.models("strong") == ["spare:free"]; router.offers = ["other:free"]; b.refresh(); assert b.models("strong") == [module.ANY] and b.named("strong") == "a free model"
    fresh = FreeBrain({"label": "x"}); assert "other:free" in fresh._there, "remembered for next time"


@pytest.mark.parametrize("answer, says", [((401, "no"), "didn't accept your key"), ((402, "no"), "out of credit"), ((429, "Rate limit exceeded: free-models-per-day", {"X_RateLimit_Remaining": "0", "X_RateLimit_Reset": str(int((time.time() + 9000) * 1000))}), "used up for today")])
def test_it_says_plainly_what_is_wrong(router, answer, says):
    router.says = {"fast:free": answer}
    with pytest.raises(BrainError, match=says): router.ask()
    assert router.brain.unavailable_reason() and not router.brain.spare()


def test_it_asks_nothing_without_a_key(router):
    b = router.brain; b.key = lambda: ""; assert b.check() == module.NO_KEY
    with pytest.raises(BrainError, match="no key"): router.ask()
    assert not router.seen; b.key = lambda: "bad"; router.key = 401; assert "accept" in b.check() and "accept" in b.unavailable_reason()


def test_stopping_and_waiting(router, monkeypatch):
    router.says = {"fast:free": "slow"}; stop = Event(); t = time.monotonic(); threading.Timer(.15, stop.set).start(); assert "".join(router.brain.reply([], stop, "easy")) == "" and time.monotonic() - t < .9
    real = FreeBrain._ask; monkeypatch.setattr(FreeBrain, "_ask", lambda s, m, msgs, c, patience, plain=False: real(s, m, msgs, c, .2, plain)); assert router.ask() == "Hello there." and router.seen[-1][0] == "spare:free", "too slow, so the next one"


def test_one_that_wont_be_told_how_to_think_still_answers(router):
    real = router.says; calls = []
    class Fussy(dict):
        def get(self, m, d=None): calls.append(m); return (400, "reasoning not supported") if len(calls) == 1 else "Fine."
    router.says = Fussy(); assert router.ask() == "Fine." and "reasoning" not in router.seen[-1][2]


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
    cloud, trusted, reason, left = True, False, None, 40
    def unavailable_reason(self): return self.reason
    def spare(self): return not self.reason and self.left > 15
    def named(self, effort): return "Nemo 3" if effort == "easy" else "GLM 5"
    def reply(self, m, c, e=None): yield "free"


def board():
    here = "tests.test_free:"; b = Switchboard({"brain": {"active": "auto"}, "brains": {"local": {"engine": here + "Local", "label": "Qwen4 35B"}, "free": {"engine": here + "Free", "label": "Free"}, "claude": {"engine": here + "Claude", "label": "Claude"}}}, free_gb=lambda: 20); return b


def test_who_answers_what():
    b = board(); assert b.pick("Tell me a joke").label == "Nemo 3" and b.pick("Explain osmosis").brain is b.cloud and b.pick("Use Qwen: tell me a joke").brain is b.brains["local"]
    b.free.left = 12; assert b.pick("Tell me a joke").brain is b.brains["local"], "the last ones are kept for when Claude runs out"; b.cloud.reason = "Claude is nearly used up."; p = b.pick("Explain osmosis"); assert (p.label, p.effort, p.notice) == ("GLM 5", "strong", "Claude is nearly used up. I'll use GLM for now.") and b.cloud_can_cover()
    b.free.reason = "x"; p = b.pick("Explain osmosis"); assert p.brain is b.brains["local"] and not b.cloud_can_cover()


def test_who_steps_in_for_whom():
    b = board(); easy = b.pick("Tell me a joke"); assert b.after(easy, "busy").brain is b.cloud; b.cloud.reason = "gone"; assert b.after(easy, "busy").brain is b.brains["local"]; b.cloud.reason = None
    claude = b.pick("Explain osmosis"); second = b.after(claude, "lost"); assert second.brain is b.free; third = b.after(second, "busy"); assert third.brain is b.brains["local"] and b.after(third, "x") is None


def test_a_free_model_never_hears_anything_about_you():
    b = board(); s = Session.__new__(Session); s.brains, s.history, s.call_you, s.rules, s.remember = b, [], "Sam", ("Their scale is A 92",), 12; s.notebook = Bag(for_brain=lambda: "Plays trumpet"); s._remember("what do I have today", "Dentist at four.", False, personal=True); s._remember("read my texts", "Mia says hi", False, private=True); s._remember("what is osmosis", "Water moving.", False)
    told = json.dumps(s._messages("and in plants?", b.free)); assert "Water moving" in told and "and in plants?" in told
    for secret in ("Dentist", "Mia", "Sam", "trumpet", "A 92", "today\\"): assert secret not in told, secret
    claude = json.dumps(s._messages("x", b.cloud)); assert "Dentist" in claude and "Sam" in claude and "Mia" not in claude
