"""Plays speech, and can go silent instantly."""
from __future__ import annotations

import logging
from collections import deque
from queue import SimpleQueue
from threading import Condition, Thread
from typing import Callable

import numpy as np
import sounddevice as sd

from .base import SAMPLE_RATE
from .played import Played
from .speakers import for_library, sound

log = logging.getLogger("vector.player")


class Player:
    def __init__(self) -> None:
        self._queue: deque[tuple[np.ndarray, Callable | None]] = deque()
        self._at = 0
        self._change = Condition()
        self._stream: sd.OutputStream | None = None
        self.level = 0.0
        self.played = Played()  # so its own voice can be taken out of what the microphone hears
        self._was_open = self._unrecorded = False
        self._started: SimpleQueue = SimpleQueue()
        Thread(target=self._announce, name="player", daemon=True).start()
        sound.add(self)

    def _announce(self) -> None:
        # Callbacks run here, because slow work on the audio thread would make the voice crackle.
        while True:
            self._started.get()()

    def _fill(self, out, frames, time, status) -> None:
        out.fill(0)
        with self._change:
            i = 0
            while i < frames and self._queue:
                audio, on_start = self._queue[0]
                if self._at == 0 and on_start:
                    self._started.put(on_start)
                n = min(frames - i, len(audio) - self._at)
                out[i:i + n, 0] = audio[self._at:self._at + n]
                i += n
                self._at += n
                if self._at >= len(audio):
                    self._queue.popleft()
                    self._at = 0
            if not self._queue:
                self._change.notify_all()
        self.level = float(np.sqrt(np.mean(out**2)))
        try:
            when, now = time.outputBufferDacTime, time.currentTime
            self.played.add(out[:, 0], when if abs(when - now) < 5 else now)  # some devices don't say when
        except Exception:  # never worth a crackle
            if not self._unrecorded:
                self._unrecorded = True
                log.exception("Couldn't keep track of what was played")

    def play(self, audio: np.ndarray, on_start: Callable | None = None, wanted: Callable[[], bool] = lambda: True) -> None:
        with self._change:
            if not len(audio) or not wanted():
                return
            self._queue.append((audio, on_start))
        with sound.using():
            if self._stream is None:
                try:
                    self._open()
                except sd.PortAudioError:  # those speakers just went away
                    sound.start_over()
                    if self._stream is None:
                        self._open()

    def _open(self) -> None:
        self._stream = sd.OutputStream(device=for_library(), samplerate=SAMPLE_RATE, channels=1, dtype="float32", callback=self._fill)
        self._stream.start()

    def let_go(self) -> None:
        """Frees the speakers in the middle of a sentence, and remembers the place."""
        self._was_open = self._shut()

    def carry_on(self) -> None:
        if self._was_open:
            self._open()

    def _shut(self) -> bool:
        stream, self._stream = self._stream, None
        self.level = 0.0
        if stream:
            stream.abort()
            stream.close()
        return bool(stream)

    def wait(self) -> None:
        """Returns when everything has been played, or was silenced."""
        with self._change:
            while self._queue:
                self._change.wait(0.5)

    def silence(self) -> None:
        with self._change:
            self._queue.clear()
            self._at = 0
            self._change.notify_all()

    def close(self) -> None:
        """Lets go of the speakers, so a newly chosen output is picked up next time."""
        self.silence()
        with sound.using():
            self._shut()
