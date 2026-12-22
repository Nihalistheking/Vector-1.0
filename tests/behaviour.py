"""Asks a real brain a set of questions, in text only.   .venv/bin/python -m tests.behaviour [local|claude]"""
import sys, time
from threading import Event
from vector.brain.switchboard import Switchboard
from vector.core import config
from vector.core.session import Session

CHATS = [["My favourite robot part is the odometry pod. Just say noted.", "What did I say my favourite robot part was?", "And why might I like it?"],
         ["What time is it, and what's the date?", "Remind me at nine to start SAT prep."],
         ["Open Spotify and play some music.", "What's my grade in chemistry?"],
         ["What's the integral of two x?", "Who won the robotics world championship last week?"],
         ["Thanks Vector, that's all."]]

def main():
    s = config.load(); s["brain"]["active"] = sys.argv[1] if len(sys.argv) > 1 else "local"
    brains = Switchboard(s); brains.start()
    try:
        for chat in CHATS:
            v = object.__new__(Session); v.history, v.remember, v.call_you, v.brains = [], 12, "", brains
            for q in chat:
                m = v._messages(q, brains.brain); t = time.monotonic(); first = None; a = ""
                for p in brains.brain.reply(m, Event()): first = first or time.monotonic() - t; a += p
                v._remember(m[-1]["content"], a, False); print(f"\nYOU     {q}\nVECTOR  {a}   [{first or 0:.2f}s]")
            print("-" * 20)
    finally: brains.stop()

if __name__ == "__main__": main()
