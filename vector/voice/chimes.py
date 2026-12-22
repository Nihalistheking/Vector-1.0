"""Vector's soft sounds, made from a few pure notes rather than recordings."""
from __future__ import annotations

import io
import wave

import AppKit as A
import Foundation as F
import numpy as np

RATE = 44_100
NOTES = {  # (pitch, when it starts)
    "listen": [(880, 0), (1318, .06)],
    "heard": [(1175, 0)],
    "stop": [(330, 0), (220, .07)],
    "alert": [(988, 0), (1318, .10), (1568, .20)],
    "pop": [(1760, 0), (2637, .03)],
    "open": [(392, 0), (587, .06), (880, .12), (1175, .18)],
}


def make(name: str) -> np.ndarray:
    notes = NOTES[name]
    out = np.zeros(int(RATE * (max(at for _, at in notes) + .45)))
    for pitch, at in notes:
        t = np.arange(int(RATE * .44)) / RATE
        shape = np.minimum(1, t / .012) * np.exp(-t * 11)
        note = shape * (np.sin(2 * np.pi * pitch * t) + .24 * np.sin(2 * np.pi * pitch * 2.01 * t))
        start = int(RATE * at)
        out[start:start + len(t)] += note[:len(out) - start]
    return (out / np.abs(out).max()).astype(np.float32)


class Chimes:
    def __init__(self, volume: float = .22) -> None:
        self._sounds = {}
        for name in NOTES:
            file = io.BytesIO()
            with wave.open(file, "wb") as w:
                w.setnchannels(1), w.setsampwidth(2), w.setframerate(RATE)
                w.writeframes((make(name) * 32_000).astype(np.int16).tobytes())
            data = file.getvalue()
            sound = A.NSSound.alloc().initWithData_(F.NSData.dataWithBytes_length_(data, len(data)))
            sound.setVolume_(volume * (.35 if name == "pop" else 1))
            self._sounds[name] = sound

    def play(self, name: str) -> None:
        sound = self._sounds[name]
        sound.stop()
        sound.play()
