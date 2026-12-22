"""The private link to your phone, through Tailscale. Only devices signed in to your own Tailscale account can reach the page, and it's never put on the open internet."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from .server import PORT

APP = next((p for p in (Path("/Applications/Tailscale.app"), Path.home() / "Applications/Tailscale.app") if p.exists()), Path("/Applications/Tailscale.app"))
GET_IT = "https://tailscale.com/download"


def _run(*words: str, patience: float = 20) -> subprocess.CompletedProcess:
    return subprocess.run([str(APP / "Contents/MacOS/Tailscale"), *words], capture_output=True, text=True, timeout=patience)


def status() -> dict:
    """{"step": install, sign_in, connect or ready, "url", "help"}"""
    if not APP.exists():
        return {"step": "install", "url": "", "help": ""}
    try:
        now = json.loads(_run("status", "--json").stdout or "{}")
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"step": "sign_in", "url": "", "help": ""}
    name = str((now.get("Self") or {}).get("DNSName") or "").rstrip(".")
    if now.get("BackendState") != "Running" or not name:
        return {"step": "sign_in", "url": "", "help": ""}
    try:
        served = f"127.0.0.1:{PORT}" in _run("serve", "status", "--json").stdout
    except (OSError, subprocess.SubprocessError):
        served = False
    return {"step": "ready" if served else "connect", "url": f"https://{name}/", "help": ""}


def connect() -> dict:
    """Carries the page to your own devices. If Tailscale wants something switched on first, `help` has its link."""
    try:
        done = _run("serve", "--bg", f"http://127.0.0.1:{PORT}", patience=25)
        said = done.stdout + done.stderr
    except subprocess.TimeoutExpired as e:  # it waits while you switch HTTPS on, so its words are in what it had said so far
        said = "".join(x.decode() if isinstance(x, bytes) else x or "" for x in (e.stdout, e.stderr))
    except OSError:
        said = ""
    found = re.search(r"https://login\.tailscale\.com/\S+", said)
    return {**status(), "help": found[0] if found else ""}


def disconnect() -> None:
    _run("serve", "--https=443", "off")
