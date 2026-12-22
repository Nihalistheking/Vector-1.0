"""How hard this Mac is working, for the small dials on screen."""
from __future__ import annotations

import ctypes
import os
import re
import subprocess
import time

from .memory import free_memory_gb

_LIBC = ctypes.CDLL(None)
_HOST_CPU_LOAD_INFO, _TICKS = 3, 4  # user, system, idle, nice


def _run(*command: str) -> str:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


class MacStats:
    def __init__(self) -> None:
        self._total = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e9
        self._ticks = self._read_ticks()
        self._battery: int | None = None
        self._battery_at = 0.0

    def read(self) -> dict:
        """Takes about 30 ms, so call it away from the main thread."""
        before, self._ticks = self._ticks, self._read_ticks()
        spent = [now - then for now, then in zip(self._ticks, before)]
        gpu = re.search(r'"Device Utilization %"=(\d+)', _run("/usr/sbin/ioreg", "-r", "-d", "1", "-c", "IOAccelerator", "-w", "0"))
        if time.monotonic() - self._battery_at > 60 or not self._battery_at:
            self._battery_at = time.monotonic()
            left = re.search(r"(\d+)%", _run("/usr/bin/pmset", "-g", "batt"))
            self._battery = int(left[1]) if left else None
        return {"memory": round(100 * (1 - min(self._total, free_memory_gb()) / self._total)),
                "cpu": round(100 * (1 - spent[2] / sum(spent))) if sum(spent) else 0,
                "gpu": int(gpu[1]) if gpu else 0, "battery": self._battery}

    @staticmethod
    def _read_ticks() -> list[int]:
        ticks, count = (ctypes.c_uint32 * _TICKS)(), ctypes.c_uint32(_TICKS)
        _LIBC.host_statistics(_LIBC.mach_host_self(), _HOST_CPU_LOAD_INFO, ctypes.byref(ticks), ctypes.byref(count))
        return list(ticks)
