"""No test may make a sound. The player still keeps its timing, but nothing reaches the speakers."""
import time

import pytest


class Silent:
    def __init__(self, device=None): pass
    def say(self, audio): return time.monotonic() + .01
    def close(self): pass


@pytest.fixture(autouse=True)
def no_sound(monkeypatch):
    from vector.voice import player
    monkeypatch.setattr(player, "SpeakerQueue", Silent)
