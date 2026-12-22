"""Reads settings.toml."""
from __future__ import annotations

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load(path: Path | None = None) -> dict:
    with open(path or ROOT / "settings.toml", "rb") as f:
        return tomllib.load(f)


def resolve(path: str) -> Path:
    """Paths in settings are relative to the Vector folder."""
    p = Path(path).expanduser()
    return p if p.is_absolute() else ROOT / p
