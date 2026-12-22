"""Speech to text with NVIDIA's Parakeet, running on this Mac."""
from __future__ import annotations

import numpy as np

from ..core.config import resolve
from ..core.mlx_thread import mlx_thread
from .base import SAMPLE_RATE, Ears


class ParakeetEars(Ears):
    _model = None

    def start(self) -> None:
        mlx_thread.submit(self._load).result()

    def _load(self) -> None:
        if self._model is None:
            from parakeet_mlx import from_pretrained
            path = resolve(self.settings["model"])
            if not (path / "model.safetensors").exists():
                raise FileNotFoundError(f"The hearing model isn't in {path}")
            self._model = from_pretrained(str(path))
            self._run(np.zeros(SAMPLE_RATE, dtype=np.float32))  # the first run is slow, so do it now

    def _run(self, audio: np.ndarray) -> str:
        import mlx.core as mx
        from parakeet_mlx.audio import get_logmel
        mel = get_logmel(mx.array(audio).astype(mx.float32), self._model.preprocessor_config)
        text = self._model.generate(mel)[0].text.strip()
        mx.clear_cache()
        return text

    def transcribe(self, audio: np.ndarray) -> str:
        return mlx_thread.submit(self._run, audio).result()
