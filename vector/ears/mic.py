"""The microphone. It's only open while you hold the talk key."""
from __future__ import annotations

from threading import Lock

import numpy as np
import sounddevice as sd

from .base import SAMPLE_RATE

MAX_SECONDS = 120


class Microphone:
    def __init__(self) -> None:
        self._parts: list[np.ndarray] = []
        self._stream: sd.InputStream | None = None
        self._lock = Lock()
        self._samples = 0
        self.level = 0.0

    def _hear(self, data, frames, time, status) -> None:
        if self._samples < MAX_SECONDS * SAMPLE_RATE:
            self._parts.append(data[:, 0].copy())
            self._samples += frames
        self.level = float(np.sqrt(np.mean(data**2)))

    def open(self) -> None:
        with self._lock:
            self._close()
            self._parts, self._samples = [], 0
            self._stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", blocksize=512,
                                          callback=self._hear)
            self._stream.start()

    def close(self) -> np.ndarray:
        with self._lock:
            self._close()
            audio = np.concatenate(self._parts) if self._parts else np.zeros(0, dtype=np.float32)
            self._parts = []
            return audio

    def _close(self) -> None:
        stream, self._stream = self._stream, None
        self.level = 0.0
        if stream:
            stream.stop()
            stream.close()
