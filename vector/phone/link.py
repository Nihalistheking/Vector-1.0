"""The private link to your phone, through Tailscale. Only devices signed in to your own Tailscale account can reach the page, and it's never put on the open internet."""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from .server import PORT

APPS = (Path("/Applications/Tailscale.app"), Path.home() / "Applications/Tailscale.app")
GET_IT = "https://tailscale.com/download"
NAME = "vector"  # what this Mac is called there. The name goes on a public list of web addresses, so it must not be yours


def app() -> Path | None:
    return next((p for p in APPS if p.exists()), None)


def _run(*words: str, patience: float = 20) -> subprocess.CompletedProcess:
    return subprocess.run([str(app() / "Contents/MacOS/Tailscale"), *words], capture_output=True, text=True, timeout=patience, env={**os.environ, "TAILSCALE_BE_CLI": "1"})


def status() -> dict:
    """`step` is what's left to do: install, sign_in, connect, or ready."""
    if not app():
        return {"step": "install", "url": ""}
    try:
        now = json.loads(_run("status", "--json").stdout or "{}")
        name = str((now.get("Self") or {}).get("DNSName") or "").rstrip(".")
        if now.get("BackendState") != "Running" or not name:
            return {"step": "sign_in", "url": ""}
        served = f"127.0.0.1:{PORT}" in _run("serve", "status", "--json").stdout
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        return {"step": "sign_in", "url": ""}
    return {"step": "ready" if served else "connect", "url": f"https://{name}/"}


def rename() -> None:
    """Gives this Mac a plain name in Tailscale, before anything about it is made public."""
    try:
        _run("set", f"--hostname={NAME}")
    except (OSError, subprocess.SubprocessError):
        pass


def serve(patience: float = 20) -> str:
    """Carries the page to your own devices. If Tailscale wants something switched on first, this is the address where you do that."""
    try:
        done = _run("serve", "--bg", f"http://127.0.0.1:{PORT}", patience=patience)
        said = done.stdout + done.stderr
    except subprocess.TimeoutExpired as e:  # it waits while you switch it on, so its words are in what it had said so far
        said = "".join(x.decode() if isinstance(x, bytes) else x or "" for x in (e.stdout, e.stderr))
    except OSError:
        return ""
    found = re.search(r"https://(?:login|console)\.tailscale\.com/\S+", said)
    return found[0] if found else ""


def off() -> None:
    try:
        _run("serve", "--https=443", "off")
    except (AttributeError, TypeError, OSError, subprocess.SubprocessError):
        pass
