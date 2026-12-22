"""Vector's voice, made on this Mac with Kokoro."""
from __future__ import annotations

import numpy as np

from ..core.config import resolve
from ..core.mlx_thread import mlx_thread
from .base import SAMPLE_RATE, Voice


def louder(audio: np.ndarray, by: float = 1.7, top: float = .9) -> np.ndarray:
    """Brings a voice up to about the loudness of music and videos. The volume dips smoothly for a moment around each peak, so the sound itself
    is never bent, and each sentence starts and ends softly, so there are no clicks."""
    if not len(audio):
        return audio
    reach = 144  # six thousandths of a second either way
    around = np.lib.stride_tricks.sliding_window_view(np.pad(np.abs(audio), reach), 2 * reach + 1).max(axis=1)
    gain = np.minimum(by, top / np.maximum(around, 1e-6))
    smooth = np.hanning(2 * reach + 3)[1:-1]
    gain = np.convolve(np.pad(gain, reach, mode="edge"), smooth / smooth.sum(), mode="valid")
    out = (audio * gain).astype(np.float32)
    n = min(len(out) // 2, 120)
    if n:
        out[:n] *= np.linspace(0, 1, n, dtype=np.float32)
        out[-n:] *= np.linspace(1, 0, n, dtype=np.float32)
    return np.clip(out, -1.0, 1.0)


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
