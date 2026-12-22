"""What every voice must be able to do."""
from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np

SAMPLE_RATE = 24000


class Voice(ABC):
    def __init__(self, settings: dict) -> None:
        self.settings = settings

    def start(self) -> None:
        """Load the model."""

    @abstractmethod
    def speak(self, text: str) -> np.ndarray:
        """Turn one sentence into 24 kHz mono float audio."""
