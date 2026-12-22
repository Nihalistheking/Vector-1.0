"""Vector's voice, made on this Mac with Kokoro."""
from __future__ import annotations

import numpy as np

from ..core.config import resolve
from ..core.mlx_thread import mlx_thread
from .base import SAMPLE_RATE, Voice


def louder(audio: np.ndarray, by: float = 1.7) -> np.ndarray:
    """Brings a voice up to about the loudness of music and videos. Quiet parts are simply turned up, and only the peaks are rounded off."""
    x = audio * by
    over = np.abs(x) > .6
    x[over] = np.sign(x[over]) * (.6 + .38 * np.tanh((np.abs(x[over]) - .6) / .38))
    return x


class KokoroVoice(Voice):
    _tts = None

    def start(self) -> None:
        mlx_thread.submit(self._load).result()

    def _load(self) -> None:
        if self._tts is None:
            from kokoro_mlx import KokoroTTS
            path = resolve(self.settings["model"])
            if not path.is_dir():
                raise FileNotFoundError(f"The voice model isn't in {path}")
            self._tts = KokoroTTS.from_pretrained(path)
            self._run("Good day.")  # the first run is slow, so do it now

    def _run(self, text: str) -> np.ndarray:
        import mlx.core as mx
        s = self.settings
        audio = self._tts.generate(text, voice=s.get("voice", "bm_george"), speed=float(s.get("speed", 1.0)),
                                   sample_rate=SAMPLE_RATE).audio
        mx.clear_cache()
        return louder(np.asarray(audio, dtype=np.float32).reshape(-1) * float(s.get("volume", 1.0)))

    def speak(self, text: str) -> np.ndarray:
        return mlx_thread.submit(self._run, text).result()
