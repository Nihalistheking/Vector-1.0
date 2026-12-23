"""Turns an engine name from settings.toml into a module.

To add your own part, either list it here or write its import path directly in
settings.toml, for example: engine = "my_voice.robot:RobotVoice"
"""
from __future__ import annotations

from importlib import import_module

ENGINES = {
    "ears": {"parakeet": "vector.ears.parakeet:ParakeetEars"},
    "voice": {"kokoro": "vector.voice.kokoro:KokoroVoice"},
    "brain": {
        "llama": "vector.brain.llama:LlamaBrain",
        "claude": "vector.brain.claude:ClaudeBrain",
        "free": "vector.brain.free:FreeBrain",
    },
    "screen": {"hologram": "vector.hud.hologram:Hologram", "none": "vector.hud.base:NoHud"},
}


def build(kind: str, settings: dict):
    engine = settings["engine"]
    path = engine if ":" in engine else ENGINES[kind].get(engine)
    if path is None:
        raise ValueError(f"Unknown {kind} engine {engine!r}. Choose from: {', '.join(ENGINES[kind])}")
    module, name = path.split(":")
    return getattr(import_module(module), name)(settings)
