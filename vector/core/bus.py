"""Lets modules hear about events without knowing about each other."""
from __future__ import annotations

import logging
from collections import defaultdict
from typing import Callable

log = logging.getLogger("vector.bus")


class Bus:
    def __init__(self) -> None:
        self._listeners: dict[str, list[Callable]] = defaultdict(list)

    def on(self, topic: str, listener: Callable) -> None:
        self._listeners[topic].append(listener)

    def send(self, topic: str, value=None) -> None:
        for listener in list(self._listeners[topic]):
            try:
                listener(value)
            except Exception:
                log.exception("A listener for %r failed", topic)
