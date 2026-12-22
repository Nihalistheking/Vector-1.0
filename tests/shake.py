"""Shakes the conversation hard: random presses, interruptions, questions, timers and stops, all at once.   .venv/bin/python -m tests.shake [seconds] [seed]"""
import random, sys, threading, time

import numpy as np

from tests.test_session import Brains, Ears, Mic, Voice
from vector.brain.base import BrainError
from vector.core.bus import Bus
from vector.core.session import Session
from vector.hands.approvals import Approvals


class QuickPlayer:
    level = 0
    def __init__(self): self.queue, self.lock = 0, threading.Lock()
    def play(self, audio, on_start, wanted=lambda: True):
        if wanted(): time.sleep(random.random() * .002); on_start()
    def wait(self): time.sleep(random.random() * .004)
    def silence(self): pass
    def close(self): pass


def main() -> None:
    seconds, seed = float(sys.argv[1]) if len(sys.argv) > 1 else 10, int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(10**6)
    random.seed(seed); bus, brains, ears = Bus(), Brains(), Ears(); errors, spoken = [], []
    s = Session({"keys": {"min_hold_seconds": 0}, "brain": {"remember_turns": 3, "fill_silence_after": .01}}, bus, ears, Voice(), brains, Mic(), QuickPlayer())
    s.gap = .01; s.approvals = a = Approvals(say=s.interject, patience=.2); bus.on("said", spoken.append)

    def think(messages, cancel, effort=None):
        for _ in range(random.randrange(4)):
            if cancel.is_set(): return
            time.sleep(random.random() * .004); yield random.choice(("Well, that is a fine question. ", "<work>2+2</work>", "Four.\n", "I should say so, yes. "))
        if random.random() < .15: raise BrainError("I lost my train of thought.")
        if random.random() < .25: yield "Sent. " if a.ask("Shall I send it?") else "Left it. "
    brains.reply, brains.ready, brains.slow = think, True, False
    s.load()
    while not s._ready: time.sleep(.005)
    sound = np.ones(16000, dtype=np.float32)
    moves = [s.talk_down, s.talk_up, s.talk_abort, s.stop, s.woke, s.gave_up, lambda: s.heard_request(sound), lambda: s.ask(random.choice(("why?", "yes", "no", "tell me more"))), lambda: s.announce("Your timer is done."),
             lambda: a.answer(random.random() < .5), lambda: setattr(ears, "text", random.choice(("yes", "no", "Hey Vector, why is that?", "", "never mind"))), s.reread, lambda: s.call(random.choice(("Sam", "")))]
    end, done = time.monotonic() + seconds, [0]

    def shake():
        while time.monotonic() < end:
            random.choice(moves)(); done[0] += 1; time.sleep(random.random() * .006)
    threads = [threading.Thread(target=shake) for _ in range(4)]
    [t.start() for t in threads]; [t.join() for t in threads]
    s.stop(); a.answer(False); until = time.monotonic() + 5
    while time.monotonic() < until and (s.state not in ("idle", "stopped") or s._jobs.qsize()): time.sleep(.01)
    settled = s.state in ("idle", "stopped"); time.sleep(.5); ears.text = "are you there"; brains.reply = lambda m, c, e=None: iter(["Right here, as ever."]); spoken.clear()
    s.ask("are you there"); until = time.monotonic() + 5
    while time.monotonic() < until and "Right here, as ever." not in spoken: time.sleep(.01)
    alive = "Right here, as ever." in spoken; time.sleep(.6); left = sorted({t.name.split("-")[0] for t in threading.enumerate()} - {"MainThread", "session"})
    print(f"seed {seed}: {done[0]} moves in {seconds:.0f}s | settled: {settled} ({s.state}) | still answers: {alive} | threads left: {threading.active_count()} {left}")
    sys.exit(0 if settled and alive else 1)


main()
