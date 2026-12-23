"""What you choose inside the app. It sits on top of settings.toml, in data/, and stays on this Mac."""
from __future__ import annotations

import json
import os
from pathlib import Path

CORNERS = ("bottom_right", "bottom_left", "top_right", "top_left")
BRAINS = ("auto", "local", "claude")
VOICES = ("bm_george", "bm_daniel", "bm_fable", "bm_lewis", "bf_emma", "bf_isabella", "bf_alice", "bf_lily")
PACES = ("slower", "normal", "faster")
TALK_KEYS = ("right_option", "right_command", "right_control")
LISTS = {"corner": CORNERS, "brain": BRAINS, "voice": VOICES, "pace": PACES, "talk": TALK_KEYS, "speaker": ("mac", "follow"), "qwen": ("away", "always")}


def save_file(path: Path, data) -> None:
    """Writes the whole file or nothing, readable only by you."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_suffix(".new")
    fresh.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    os.chmod(fresh, 0o600)
    fresh.replace(path)


def read_file(path: Path, otherwise):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return otherwise


class Choices:
    def __init__(self, path: Path, settings: dict) -> None:
        self._path = path
        self.now = {"panels": True, "name": str(settings["brain"].get("call_you", "")).strip(), "use_name": True,
                    "sounds": True, "calm": False, "wake": False, "nap": False, "mail": True, "voice": settings.get("voice", {}).get("voice", VOICES[0]), "pace": "normal", "talk": settings.get("keys", {}).get("talk", TALK_KEYS[0]), "brain": settings["brain"].get("active", "auto"), "corner": settings["screen"].get("corner", "bottom_right"), "sample": False,
                    "blocked": [], "big_read": True, "brain_texts": True, "at_login": True, "speaker": "mac", "phone": False, "phone_awake": True, "texts": False, "qwen": "away"}  # more apps Claude must never see, on top of the ones in hands/safety.py
        for key, value in read_file(path, {}).items():
            if self._fits(key, value):
                self.now[key] = value

    def _fits(self, key: str, value) -> bool:
        if key in LISTS:
            return value in LISTS[key]
        if key == "blocked":
            return isinstance(value, list) and len(value) <= 60 and all(isinstance(x, str) and 1 <= len(x.strip()) <= 60 for x in value)
        return key in self.now and type(value) is type(self.now[key]) and (key != "name" or len(value) <= 40)

    def set(self, key: str, value) -> bool:
        if not self._fits(key, value):
            return False
        self.now[key] = value
        save_file(self._path, self.now)
        return True

    @property
    def call_you(self) -> str:
        return self.now["name"] if self.now["use_name"] else ""
