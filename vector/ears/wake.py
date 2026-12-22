"""Listens for "Hey Vector", on this Mac only.

A tiny model notices when someone starts talking. Only then are the first two seconds turned into text and checked for
the name. If it isn't there, the sound is thrown away at once. Nothing is ever saved or sent.

While Vector talks, it only listens for "stop" and its name, with Vector's own voice taken out (see interrupt.py).
"""
from __future__ import annotations

import importlib.util
import logging
import re
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path
from queue import Queue
from threading import Lock, Thread

import numpy as np

from ..voice.played import Clock
from ..voice.speakers import sound
from .base import SAMPLE_RATE
from .interrupt import STOP, Interrupt

log = logging.getLogger("vector.wake")
FRAME = 512                       # 32 thousandths of a second
PER_SECOND = SAMPLE_RATE / FRAME
NAME = re.compile(r"^\W*(?:(?:hey|hi|high|hello|yo|ok|okay|a|hay|good morning|good evening)\W+)?(?:vector|victor|vectors|vecter|vektor|vector's)\b[\s,.!?]*", re.I)
NOTHING = re.compile(r"^\W*(?:u+[hm]+|h?m+|mm+[\s-]?h?m+|e+r+m*|ah+|oh)?\W*$", re.I)  # sounds people make, which aren't requests
CALLED = re.compile(r"^\W*(?:hey|hi|high|hello|yo|ok|okay|hay)\W+(?:vector|victor|vectors|vecter|vektor)\b", re.I)


class Talking:
    """Says how likely it is that someone is talking, one frame at a time."""
    def __init__(self) -> None:
        import onnxruntime
        folder = Path(next(iter(importlib.util.find_spec("silero_vad").submodule_search_locations)))
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1
        self._model = onnxruntime.InferenceSession(str(folder / "data" / "silero_vad.onnx"), options, providers=["CPUExecutionProvider"])
        self.reset()

    def reset(self) -> None:
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._before = np.zeros(64, dtype=np.float32)

    def __call__(self, frame: np.ndarray) -> float:
        heard = np.concatenate((self._before, frame))[None]
        self._before = frame[-64:]
        out, self._state = self._model.run(None, {"input": heard, "state": self._state, "sr": np.array(SAMPLE_RATE, dtype=np.int64)})
        return float(out[0, 0])


class Wake:
    """`woke` is called the moment it hears its name, and `asked` with the sound of the whole request.

    With a `player`, you can also cut in while Vector is `speaking`: its name works as always, and "stop" calls `stopped`.
    """
    call = False                  # on a hands-free call, everything you say is for Vector, with no need for its name
    ALONE = 120                   # seconds of nothing before it hangs up, so a call you forgot doesn't keep listening
    hung_up = staticmethod(lambda: None)

    def __init__(self, ears, woke: Callable[[], None], asked: Callable[[np.ndarray], None], gave_up: Callable[[], None] = lambda: None, busy: Callable[[], bool] = lambda: False,
                 speaking: Callable[[], bool] = lambda: False, stopped: Callable[[], None] = lambda: None, player=None) -> None:
        self._ears, self._woke, self._asked, self._gave_up, self._busy = ears, woke, asked, gave_up, busy
        self._speaking, self._stopped = speaking, stopped
        self._over = Interrupt(ears, player.played) if player else None
        self._clock = Clock(SAMPLE_RATE)
        self._was_speaking = False
        self._deaf = False      # something failed, so it leaves this answer alone and tries again with the next
        self._cut_in = 0        # frames left for Vector to notice that you said its name over it
        self._after_cut_in = False
        self._talking: Talking | None = None
        self._stream = None
        self._frames: Queue = Queue()
        self._lock = Lock()
        self.level = 0.0
        self._was_on = False
        self._start_over()
        sound.add(self)

    def let_go(self) -> None:
        self._was_on = self.on
        self.stop()

    def carry_on(self) -> None:
        if self._was_on:
            self.start()

    def _start_over(self) -> None:
        self._mode = "quiet"      # quiet, checking, ignoring, taking or waiting
        self._recent: deque = deque(maxlen=16 if self.call else 10)
        self._kept: list[np.ndarray] = []
        self._loud = self._silent = self._waited = self._alone = 0
        self._after_cut_in = False

    # The microphone
    @property
    def on(self) -> bool:
        return self._stream is not None

    def start(self) -> None:
        import sounddevice as sd
        with sound.using(), self._lock:
            if self._stream:
                return
            self._talking = self._talking or Talking()
            self._frames = Queue()
            self._start_over()
            if self._over:
                self._over.new_speakers()
            Thread(target=self._work, args=(self._frames,), name="wake", daemon=True).start()
            self._stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, blocksize=FRAME, dtype="float32", callback=self._hear)
            self._stream.start()
        log.info("Listening for its name")

    def _hear(self, data, count, when, status) -> None:
        self._frames.put((data[:, 0].copy(), when.inputBufferAdcTime))

    def stop(self) -> None:
        with sound.using():
            with self._lock:
                stream, self._stream = self._stream, None
            if stream:
                stream.stop()
                stream.close()
                self._frames.put(None)
                log.info("Stopped listening for its name")

    def _work(self, frames: Queue) -> None:
        while (got := frames.get()) is not None:
            frame, when = got
            try:
                now = time.monotonic()  # the same clock the sound library uses, for devices that don't say when
                self.feed(frame, when if abs(when - now) < 5 else now - FRAME / SAMPLE_RATE)
            except Exception:
                log.exception("Listening for the name failed")
                self._start_over()

    def listen_now(self) -> None:
        """Vector just asked you something, so for a few seconds you can answer without saying its name."""
        if self.on and self._mode in ("quiet", "ignoring"):
            self._start_over()
            self._mode = "waiting"
            self._woke()

    # The listening itself
    def feed(self, frame: np.ndarray, when: float = 0.0) -> None:
        if self._over:
            when = self._clock(when, FRAME)
            speaking = self._speaking()
            self._cut_in = self._cut_in - 1 if speaking and self._cut_in else 0
            if speaking and not self._cut_in:
                self._talked_over(frame, when, first=not self._was_speaking)
                self._was_speaking = True
                return
            self._was_speaking = False
            frame = self._cleaned(frame, when)  # the end of its voice is still in the room for a moment
        if self._busy() and not self._cut_in:  # you're holding the key, or Vector is talking
            if self._mode != "quiet":
                self._start_over()
            return
        self.level = float(np.sqrt(np.mean(frame ** 2))) if self._mode in ("taking", "waiting") else 0.0
        speech = self._talking(frame) > .5
        self._silent = 0 if speech else self._silent + 1
        self._loud = self._loud + 1 if speech else max(0, self._loud - 1)
        getattr(self, f"_{self._mode}")(frame)

    def _cleaned(self, frame: np.ndarray, when: float) -> np.ndarray:
        if not self._deaf:
            try:
                return self._over.clean(frame, when)
            except Exception:
                self._leave_it()
        return frame

    def _leave_it(self) -> None:
        log.exception("Listening while it talks failed, so you can't cut in on this one")
        self._deaf = True
        self._over.new_speakers()

    def _talked_over(self, frame: np.ndarray, when: float, first: bool) -> None:
        """Vector is talking, so only "stop" and its name count. If this ever fails, Vector just carries on talking."""
        try:
            if first:
                self._deaf = False
                self._start_over()
                self._talking.reset()
                self._over.start_over()
            if self._deaf:
                return
            found = self._over.hear(self._over.clean(frame, when), when, self._talking)
        except Exception:
            self._leave_it()
            return
        if found:
            log.info("You cut in with %s", "\"stop\"" if found == "stop" else "its name")
            kept = self._over.kept
            self._over.start_over()
            self._start_over()
            if found == "stop":
                self._stopped()
            else:
                self._mode, self._kept, self._cut_in, self._after_cut_in = "taking", kept, int(PER_SECOND), True
                self._woke()

    def _long(self, seconds: float) -> bool:
        return len(self._kept) >= seconds * PER_SECOND

    def _hushed(self, seconds: float) -> bool:
        return self._silent >= seconds * PER_SECOND

    def _quiet(self, frame) -> None:
        self._recent.append(frame)
        if self.call:
            self._alone = 0 if self._loud else self._alone + 1
            if self._loud >= 9:  # a moment longer than usual, so a cough isn't taken for a request
                self._mode, self._kept = "taking", list(self._recent)
                self._woke()
            elif self._alone > self.ALONE * PER_SECOND:
                self._alone = 0
                self.hung_up()
        elif self._loud >= 3:
            self._mode, self._kept = "checking", list(self._recent)

    def _checking(self, frame) -> None:
        self._kept.append(frame)
        if self._long(1.7) or self._hushed(.35):
            if CALLED.match(self._ears.transcribe(np.concatenate(self._kept))):
                self._mode = "taking"
                self._woke()
            else:
                self._mode, self._kept = "ignoring", []

    def _ignoring(self, frame) -> None:
        if self._hushed(.6):
            self._start_over()

    def _taking(self, frame) -> None:
        self._kept.append(frame)
        if self._hushed(.85) or self._long(20):
            sound = np.concatenate(self._kept)
            said = self._ears.transcribe(sound)
            if self._after_cut_in and STOP.search(said):  # "Vector, stop"
                self._start_over()
                self._stopped()
            elif NAME.sub("", said).strip() and not (self.call and NOTHING.match(said)):
                self._start_over()
                self._asked(sound)
            elif self.call and not NAME.match(said):  # just a noise, so carry on as before
                self._start_over()
                self._gave_up()
            else:  # only the name so far, so wait for the rest
                self._mode, self._kept, self._waited, self._loud = "waiting", [], 0, 0

    def _waiting(self, frame) -> None:
        self._waited += 1
        self._recent.append(frame)
        if self._loud >= 3:
            self._mode, self._kept = "taking", list(self._recent)
        elif self._waited > 7 * PER_SECOND:
            self._start_over()
            self._gave_up()


def without_name(text: str) -> str:
    """"Hey Vector, what's next?" -> "what's next?\""""
    rest = NAME.sub("", text).strip()
    return rest[:1].upper() + rest[1:] if rest else text
