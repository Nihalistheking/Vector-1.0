import json
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Event, Thread, Timer

import pytest

from vector.brain.base import Brain, BrainError
from vector.brain import llama
from vector.brain.llama import LlamaBrain, choose_mode
from vector.brain.switchboard import Switchboard, free_memory_gb
from vector.core import config
from vector.core.registry import ENGINES, build
from vector.core.text import Sentences, speakable, without_working
from vector.keys.logic import KeyLogic


def split(text, size=3):
    s, out = Sentences(), []
    for i in range(0, len(text), size):
        out += s.feed(text[i:i + size])
    return out + ([r] if (r := s.rest()) else [])


@pytest.mark.parametrize("size", [1, 3, 50])
def test_sentences(size):
    assert split("Good evening to you. It is 3.5 miles away! Shall we go?", size) == [
        "Good evening to you.", "It is 3.5 miles away!", "Shall we go?"]
    assert split("Please ask Dr. Smith about it. Then call me.", size) == ["Please ask Dr. Smith about it.", "Then call me."]
    assert split("Yes. Of course it is.", size) == ["Yes. Of course it is."]
    assert split("The answer is two x. Ask J. Smith why.", size) == ["The answer is two x.", "Ask J. Smith why."]
    assert split("no ending", size) == ["no ending"]


def test_quick_start_speaks_at_the_first_pause():
    s = Sentences(quick_start=True)
    assert s.feed("Well, I am still here and listening, though it is late. Good night to you. ") == ["Well, I am still here and listening, though it is late.", "Good night to you."]
    s = Sentences(quick_start=True); out = []
    for c in "Well, I am still here and listening, though it is late, sir. ": out += s.feed(c)
    assert out == ["Well, I am still here and listening,", "though it is late, sir."]


@pytest.mark.parametrize("size", [1, 2, 4, 100])
def test_working_is_never_spoken(size):
    def run(text, seen=None): return "".join(without_working((text[i:i + size] for i in range(0, len(text), size)), started=lambda: seen is not None and seen.append(1)))
    seen = []
    assert run("<work>2 < 3 so x</work>It is nine.", seen) == "It is nine." and seen == [1]
    assert run("Is 2 < 3? Yes, w") == "Is 2 < 3? Yes, w"
    assert run("Sure. <work>a</work>Six.<") == "Sure. Six.<"
    assert run("<work>never finished") == ""


def test_speakable():
    assert speakable("**Hello** `you`, see [the page](https://x.com/a)") == "Hello you, see the page"
    assert speakable("- one\n- two") == "one two"
    assert speakable("It costs 3 * 4 😀") == "It costs 3 4"
    assert speakable("Go to https://www.example.com/a/b now") == "Go to example.com now"


def test_settings_and_registry():
    s = config.load()
    assert s["brain"]["active"] in ("auto", *s["brains"])
    for kind in ("ears", "voice", "screen"):
        assert s[kind]["engine"] in ENGINES[kind]
    with pytest.raises(ValueError, match="Unknown voice engine"):
        build("voice", {"engine": "nope"})
    assert build("brain", {"engine": "tests.test_parts:FakeBrain", "label": "Mine"}).label == "Mine"


def keys():
    seen = []
    k = KeyLogic("right_option", "control+escape", *[lambda n=n: seen.append(n) for n in ("down", "up", "abort", "stop")])
    return k, seen


def test_talk_key():
    k, seen = keys()
    k.modifier(58, 0x20)  # the left option key does nothing
    k.modifier(61, 0x80040); k.modifier(61, 0x80040); k.modifier(61, 0)
    assert seen == ["down", "up"]


def test_typing_a_symbol_is_not_talking():
    k, seen = keys()
    k.modifier(61, 0x80040); k.key(14, 0x80040); k.modifier(61, 0)
    assert seen == ["down", "abort"]


def test_stop_key():
    k, seen = keys()
    k.key(53, 0)
    assert seen == []
    k.key(53, 1 << 18)
    assert seen == ["stop"]
    with pytest.raises(ValueError):
        KeyLogic("right_option", "banana", *[lambda: None] * 4)


class FakeBrain(Brain):
    running = 0
    broken = False

    def start(self):
        if self.broken:
            raise BrainError("broken")
        self.running = 1

    def stop(self): self.running = 0
    def reply(self, messages, cancel, effort=None): yield "ok"


def test_a_loaded_brain_is_not_counted_twice():
    """10 GB free, 6 of them then used by the small brain: a 16 GB brain must still be refused."""
    left = iter([10, 4, 4])
    b = board(free=0); b._free_gb = lambda: next(left)
    b.start()
    with pytest.raises(BrainError, match="6 more gigabytes"):
        b.switch("big")


def board(free):
    fake = "tests.test_parts:FakeBrain"
    b = Switchboard({"brain": {"active": "small"}, "brains": {
        "small": {"engine": fake, "label": "Small", "needs_gb": 6}, "big": {"engine": fake, "label": "Big", "needs_gb": 16},
        "claude": {"engine": "claude"}}}, free_gb=lambda: free)
    b.start()
    return b


def test_switching_brains():
    b = board(free=17)
    b.switch("big")
    assert (b.active, b.brains["small"].running, b.brains["big"].running) == ("big", 0, 1)


def test_no_room_keeps_the_old_brain():
    b = board(free=5)
    with pytest.raises(BrainError, match="11 more gigabytes"):
        b.switch("big")
    assert b.active == "small" and b.brains["small"].running


def test_broken_brain_brings_the_old_one_back():
    b = board(free=20)
    b.brains["big"].broken = True
    with pytest.raises(BrainError):
        b.switch("big")
    assert b.active == "small" and b.brains["small"].running
    b.brains["claude"].signed_in = False
    with pytest.raises(BrainError, match="isn't signed in"):
        b.switch("claude")


def test_free_memory_is_sensible():
    assert 0 < free_memory_gb() < 26


class FakeServer(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        assert self.headers["Authorization"].startswith("Bearer ")
        self.send_response(200); self.end_headers()
        for word in ("Hello ", "there."):
            self.wfile.write(f"data: {json.dumps({'choices': [{'delta': {'content': word}}]})}\n\n".encode())
        self.wfile.flush()
        if self.server.hang:
            time.sleep(3)
        self.wfile.write(b"data: [DONE]\n\n")

    def log_message(self, *a): pass


@pytest.mark.parametrize("hang", [False, True])
def test_llama_streams_and_cancels(hang, monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), FakeServer); server.hang = hang
    Thread(target=server.serve_forever, daemon=True).start()
    brain = LlamaBrain({"label": "Test", "model": "x"})
    brain._server = type("S", (), {"mode": "full", "port": server.server_port, "key": "k", "users": 0})()
    monkeypatch.setattr(brain, "start", lambda: None)
    cancel = Event()
    if hang:
        Timer(0.3, cancel.set).start()
    began = time.monotonic()
    assert "".join(brain.reply([], cancel)) == "Hello there."
    assert time.monotonic() - began < 1


@pytest.mark.parametrize("free,mode", [(20, "full"), (17.5, "full"), (17, "balanced"), (10.5, "balanced"), (8.5, "balanced"), (8, "low"), (0.5, "low")])
def test_choosing_a_mode(free, mode):
    assert choose_mode(free, 16.5)[0] == mode


class FakeCopy:
    made = []
    broken = False
    def __init__(self, command, label, mode, using): self.mode, self.using_gb, self.label, self.users, self.ended = mode, using, label, 0, False; FakeCopy.made.append(self)
    def alive(self): return not self.ended
    def wait_until_ready(self):
        if FakeCopy.broken: raise BrainError("no")
    def end(self): self.ended = True


@pytest.fixture
def auto(monkeypatch):
    FakeCopy.made, FakeCopy.broken = [], False
    monkeypatch.setattr(llama, "_Server", FakeCopy); monkeypatch.setattr(llama, "_stop_leftovers", lambda: None)
    b = LlamaBrain({"label": "Big", "model": "settings.toml", "needs_gb": 16.5, "memory": "auto"}, free_gb=lambda: b.free)
    monkeypatch.setattr(b, "_ask", lambda *a: iter(()))
    b.free = 5; b.start()
    return b


def test_it_speeds_up_only_when_memory_stays_free(auto):
    assert auto.mode == "low"
    auto.free = 12; assert auto.retune([]) is None                       # first sighting
    auto.free = 5; assert auto.retune([]) is None                        # gone again
    auto.free = 12; assert auto.retune([]) is None
    assert auto.retune([]) == "balanced" and FakeCopy.made[0].ended and not FakeCopy.made[1].ended
    auto.free = 5; assert auto.retune([]) is None                        # its own use doesn't count against it


def test_it_steps_through_low_to_reach_full(auto):
    auto.free = 12; auto.retune([]); auto.retune([]); auto.free = 11
    assert auto.retune([]) is None and auto.retune([]) == "low"
    auto.free = 18; assert auto.retune([]) in (None, "full"); auto.retune([]); assert auto.mode == "full"


def test_it_gives_memory_back_and_does_not_flap(auto):
    auto.free = 18; auto.retune([]); auto.retune([]); assert auto.mode == "full"
    auto.free = 1; assert auto.retune([]) == "low"
    auto.free = 18; assert [auto.retune([]) for _ in range(5)] == [None] * 5


def test_a_failed_change_keeps_the_old_copy(auto):
    FakeCopy.broken = True; auto.free = 18; auto.retune([])
    assert auto.retune([]) is None and auto.mode == "low" and not FakeCopy.made[0].ended and FakeCopy.made[1].ended
    assert auto._next is None


def test_closing_during_a_change_leaves_nothing_running(auto):
    auto.free = 18; auto.retune([])
    auto._ask = lambda *a: (auto.stop(), iter(()))[1]
    assert auto.retune([]) is None and all(c.ended for c in FakeCopy.made) and auto.mode is None


def test_every_part_loads():
    """The app loads some parts by name, so a mistake in one would only show when it opens."""
    import importlib
    from pathlib import Path
    root = Path(__file__).parents[1]
    names = [str(f.relative_to(root).with_suffix("")).replace("/", ".").removesuffix(".__init__") for f in (root / "vector").rglob("*.py") if f.name != "__main__.py"]
    assert len(names) > 40
    for name in names:
        importlib.import_module(name)


def test_every_name_used_exists():
    """Python only notices a missing import when that line runs, which for some of these is once a week."""
    import builtins
    import dis
    import importlib
    import types
    from pathlib import Path
    root, missing = Path(__file__).parents[1], []
    for f in (root / "vector").rglob("*.py"):
        if f.name == "__main__.py":
            continue
        where = importlib.import_module(str(f.relative_to(root).with_suffix("")).replace("/", ".").removesuffix(".__init__"))
        inside = [compile(f.read_text(), str(f), "exec")]
        while inside:
            code = inside.pop()
            inside += [c for c in code.co_consts if isinstance(c, types.CodeType)]
            missing += [f"{where.__name__}: {s.argval}" for s in dis.get_instructions(code) if s.opname == "LOAD_GLOBAL" and not (hasattr(where, s.argval) or hasattr(builtins, s.argval))]
    assert not missing, sorted(set(missing))
