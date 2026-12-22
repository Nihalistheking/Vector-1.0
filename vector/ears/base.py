"""What every pair of ears must be able to do."""
from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np

SAMPLE_RATE = 16000


class Ears(ABC):
    def __init__(self, settings: dict) -> None:
        self.settings = settings

    def start(self) -> None:
        """Load the model."""

    @abstractmethod
    def transcribe(self, audio: np.ndarray) -> str:
        """Turn 16 kHz mono float audio into text."""
