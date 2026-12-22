"""Takes Vector's own voice out of what the microphone hears, so you can be heard over it.

The player keeps the last few seconds of exactly what it played (see voice/played.py). `Echo` learns how that sounds by the time it has
crossed the room and reached the microphone, and subtracts it. What's left is you, plus a faint trace that it turns down.
"""
from __future__ import annotations

import numpy as np


FRAME = 512               # 32 thousandths of a second at 16 kHz
BLOCKS = 8                # so it can follow an echo for about a quarter of a second
HARD, FAINT = 8, .05       # how firmly a trace of Vector is turned down, and how far
TRACE = .1               # how much of Vector can be left over, next to how loud it was
EARLY = .02               # how far ahead of the microphone it reads, in case the clocks disagree a little
_WINDOW = np.sin(np.pi * (np.arange(2 * FRAME) + .5) / (2 * FRAME)).astype(np.float32)


def offset(heard: np.ndarray, played: np.ndarray) -> tuple[int, float]:
    """How many samples into `played` the sound in `heard` starts, and how sure it is. `played` is the longer one."""
    size = 1 << (len(played) + len(heard)).bit_length()
    both = np.fft.rfft(heard, size) * np.fft.rfft(played, size).conj()
    match = np.fft.irfft(both / (np.abs(both) + 1e-9), size)
    late = np.abs(np.concatenate((match[-(len(played) - len(heard)):], match[:1])))[::-1]
    best = int(late.argmax())
    return best, float(late[best] / (np.sqrt(np.mean(late ** 2)) + 1e-12))


class Echo:
    """An adaptive filter that works on many pitches at once, and slows its own learning while you're talking."""
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        """Forgets the room, such as when the sound moves to other speakers."""
        f = FRAME + 1
        self._room = np.zeros((BLOCKS, f), dtype=np.complex64)
        self._doubt = np.full((BLOCKS, f), 1, dtype=np.float32) * np.exp(-.4 * np.arange(BLOCKS, dtype=np.float32))[:, None]
        self._others = np.full(f, 1e-3, dtype=np.float32)
        self._leak = np.full(f, .3, dtype=np.float32)
        self.rest()

    def rest(self) -> None:
        """Vector went quiet. The room is remembered, and the sound isn't."""
        f, silence = FRAME + 1, np.zeros(FRAME, dtype=np.float32)
        self._sent = np.zeros((BLOCKS, f), dtype=np.complex64)
        self._before = self._heard_before = self._left_before = self._echo_before = self._half = silence
        self._echo_power, self._left_power = np.zeros(f, dtype=np.float32), np.zeros(f, dtype=np.float32)
        self._doubt = self._doubt + .05 * np.abs(self._room) ** 2  # things may have moved by the next time it talks
        self._alike, self.frames = np.zeros(f, dtype=np.complex64), 0
        self._echo_level = 0.0
        self.settled = 0    # frames of Vector's voice since it started, because the first few aren't lined up yet
        self.clear = True   # whether what's left is too loud to be only a trace of Vector
        self.rested = True

    def __call__(self, heard: np.ndarray, played: np.ndarray) -> np.ndarray:
        """Both are one frame. Returns what's left without Vector, one frame late."""
        self.rested = False
        self._sent = np.roll(self._sent, 1, axis=0)
        self._sent[0] = np.fft.rfft(np.concatenate((self._before, played)))
        self._before = played
        echo = np.fft.irfft((self._sent * self._room).sum(0))[FRAME:].astype(np.float32)
        left = heard - echo
        self._alike = .9 * self._alike + np.fft.rfft(_WINDOW * np.concatenate((self._heard_before, heard))) * np.fft.rfft(_WINDOW * np.concatenate((self._echo_before, echo))).conj()
        self._heard_before = heard
        loud = float(played @ played) > .5
        self.frames += loud
        self.settled += loud
        self._learn(left)
        return self._tidy(left, echo)

    def slip(self) -> float:
        """How many samples later the echo is now than the filter expects. Clocks drift, and each start is a little different."""
        self.frames, size = 0, 16 * FRAME
        match = np.fft.irfft(self._alike / (np.abs(self._alike) ** .5 + 1e-9), size)
        near = np.concatenate((match[-64:], match[:65]))
        best = int(near.argmax())
        if not 0 < best < 128 or near[best] < 6 * np.sqrt(np.mean(match ** 2)):
            return 0.0
        if best != 64:
            self._alike = np.zeros_like(self._alike)
        return (best - 64) / 8

    def _learn(self, left: np.ndarray) -> None:
        wrong = np.fft.rfft(np.concatenate((np.zeros(FRAME, dtype=np.float32), left)))
        loud = np.abs(self._sent) ** 2
        self._others = .8 * self._others + .2 * np.abs(wrong) ** 2
        gain = self._doubt / ((loud * self._doubt).sum(0) + 2 * self._others + 1e-6)
        change = np.fft.irfft(gain * self._sent.conj() * wrong, axis=1)
        change[:, FRAME:] = 0
        self._room = (.9995 * (self._room + np.fft.rfft(change, axis=1))).astype(np.complex64)
        self._doubt = np.clip(.999 * (1 - .5 * gain * loud) * self._doubt + .001 * np.abs(self._room) ** 2, 1e-9, 10).astype(np.float32)

    def _tidy(self, left: np.ndarray, echo: np.ndarray) -> np.ndarray:
        """Turns down the pitches where what's left is mostly a trace of Vector."""
        now = np.fft.rfft(_WINDOW * np.concatenate((self._left_before, left)))
        was = np.fft.rfft(_WINDOW * np.concatenate((self._echo_before, echo)))
        self._left_before, self._echo_before = left, echo
        self._left_power = .5 * self._left_power + .5 * np.abs(now) ** 2
        self._echo_power = np.maximum(.7 * self._echo_power, np.abs(was) ** 2)
        trace = np.minimum(self._left_power / (self._echo_power + 1e-6), 1)
        self._leak = np.where(trace < self._leak, .8 * self._leak + .2 * trace, np.minimum(self._leak * 1.01, 1)) + 1e-5
        keep = np.clip(1 - HARD * self._leak * self._echo_power / (self._left_power + 1e-9), FAINT, 1)
        whole = _WINDOW * np.fft.irfft(now * keep)
        out = (self._half + whole[:FRAME]).astype(np.float32)
        self._half = whole[FRAME:]
        self._echo_level = max(.8 * self._echo_level, float(np.sqrt(np.mean(echo ** 2))))
        self.clear = float(np.sqrt(np.mean(out ** 2))) > TRACE * self._echo_level
        return out
