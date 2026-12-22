"""A real conversation with the real models, without the microphone and without making a sound.

    .venv/bin/python -m tests.conversation [local|claude] [spoken question.wav]
"""
import logging
import subprocess
import sys
import time
import wave
from threading import Event

import numpy as np

from vector.brain.switchboard import Switchboard, free_memory_gb
from vector.core import config
from vector.core.bus import Bus
from vector.core.registry import build
from vector.core.session import Session
from vector.voice.player import Player


class QuietPlayer(Player):
    """Uses the real speakers at zero volume, so timing is real."""
    def play(self, audio, on_start=None, wanted=lambda: True): super().play(audio * 0, on_start, wanted)


class RecordedMic:
    level = 0.0
    def __init__(self, path):
        with wave.open(path) as w: self.audio = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
    def open(self): pass
    def close(self): return self.audio


def main():
    logging.basicConfig(level=logging.WARNING)
    which = sys.argv[1] if len(sys.argv) > 1 else "local"
    recording = sys.argv[2] if len(sys.argv) > 2 else None
    s = config.load(); s["brain"]["active"] = which
    bus, done = Bus(), Event()
    bus.on("heard", lambda t: print(f"\nYOU     {t}"))
    bus.on("turn_done", lambda t: done.set())
    bus.on("caption", lambda c: c and print(f"VECTOR  {c}"))
    brains = Switchboard(s)
    print(f"free memory before: {free_memory_gb():.1f} GB")
    session = Session(s, bus, build("ears", s["ears"]), build("voice", s["voice"]), brains,
                      RecordedMic(recording) if recording else None, QuietPlayer())
    began = time.monotonic(); session.load()
    while session.state != "idle" or not session._ready:
        time.sleep(0.05)
        if session._brain_problem or time.monotonic() - began > 120: print("PROBLEM", session._brain_problem); return 1
    print(f"loaded in {time.monotonic() - began:.1f}s")

    def turn(start, label):
        done.clear(); start()
        if not done.wait(60): print("TIMED OUT"); return
        m = session.last_turn.marks; at = lambda k: f"{m[k] - m['released']:.2f}s" if k in m else "-"
        print(f"        [{label}: heard {at('heard')}, first word {at('first_word')}, speaking {at('speaking')}, answering {at('answering')}]")

    def until(state, limit=30):
        end = time.monotonic() + limit
        while session.state != state and time.monotonic() < end: time.sleep(0.002)
        return session.state == state

    try:
        if recording:
            def hold(): session.talk_down(); time.sleep(0.4); session.talk_up()
            turn(hold, "spoken")
        turn(lambda: session.ask("My favourite robot part is the odometry pod. Just say noted."), "typed")
        turn(lambda: session.ask("What did I say my favourite robot part was?"), "memory")
        turn(lambda: session.ask("Open Spotify and play some music."), "honesty")
        session.ask("Tell me a long story about a lighthouse, at least ten sentences."); until("speaking"); time.sleep(1)
        t = time.monotonic(); session.stop()
        while session.player._queue: time.sleep(0.001)
        print(f"\nstop: silent after {(time.monotonic() - t) * 1000:.0f} ms, state reached: {until('stopped', 2)}")
        time.sleep(1); print("still stopped a second later:", session.state == "stopped")
        turn(lambda: session.ask("Are you still there?"), "after stop")
        pids = {"brain": brains.brain._server.process.pid, "vector": __import__("os").getpid()}
        for name, pid in pids.items():
            out = subprocess.run(["footprint", str(pid)], capture_output=True, text=True).stdout
            print(name, next((l.strip() for l in out.splitlines() if "Footprint:" in l), "footprint unavailable"))
        print(f"free memory while loaded: {free_memory_gb():.1f} GB")
    finally:
        session.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
