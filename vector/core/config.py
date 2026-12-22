"""Reads settings.toml."""
from __future__ import annotations

import os
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("VECTOR_DATA") or ROOT / "data")  # your choices, alert list, memory and routines


def load(path: Path | None = None) -> dict:
    with open(path or ROOT / "settings.toml", "rb") as f:
        return tomllib.load(f)


def resolve(path: str) -> Path:
    """Paths in settings are relative to the Vector folder."""
    p = Path(path).expanduser()
    return p if p.is_absolute() else ROOT / p
