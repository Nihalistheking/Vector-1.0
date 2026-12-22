"""Where this Mac's sound goes and how loud it is, asked from macOS itself.

The sound library only looks for speakers and microphones once, when it starts. So when something is plugged in, taken out
or switched, everything that uses it lets go, it starts over, and they carry on. That's what `Sound` is for.
"""
from __future__ import annotations

import ctypes
import logging
import re
import struct
from collections.abc import Callable
from contextlib import contextmanager
from threading import RLock, Thread
from typing import NamedTuple

log = logging.getLogger("vector.sound")
_core = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
_strings = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
_strings.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
_strings.CFRelease.argtypes, _strings.CFRelease.restype = [ctypes.c_void_p], None
_MAC = 1  # the Mac itself, which knows about all the devices
TOO_QUIET = .13  # below this you'd have to lean in to hear a voice
_WORN = re.compile(r"airpod|headphone|headset|earphone|earbud|\bbuds\b|beats|\bw[hf]-\d|\bqc ?\d|bose q|jabra|soundcore", re.I)


class _Where(ctypes.Structure):
    _fields_ = [("what", ctypes.c_uint32), ("side", ctypes.c_uint32), ("part", ctypes.c_uint32)]


def _code(four: str) -> int:
    return struct.unpack(">I", four.encode())[0]


def _ask(device: int, what: str, side: str = "glob", kind=ctypes.c_uint32):
    found, size, where = kind(), ctypes.c_uint32(ctypes.sizeof(kind)), _Where(_code(what), _code(side), 0)
    return found.value if _core.AudioObjectGetPropertyData(device, ctypes.byref(where), 0, None, ctypes.byref(size), ctypes.byref(found)) == 0 else None


def _name(device: int) -> str:
    held = _ask(device, "lnam", kind=ctypes.c_void_p)
    if not held:
        return "your speakers"
    room = ctypes.create_string_buffer(256)
    ok = _strings.CFStringGetCString(held, room, 256, 0x08000100)
    _strings.CFRelease(held)
    return room.value.decode("utf-8", "replace") if ok else "your speakers"


def _all() -> tuple[int, ...]:
    where, size = _Where(_code("dev#"), _code("glob"), 0), ctypes.c_uint32()
    if _core.AudioObjectGetPropertyDataSize(_MAC, ctypes.byref(where), 0, None, ctypes.byref(size)) != 0:
        return ()
    found = (ctypes.c_uint32 * (size.value // 4))()
    return tuple(found) if _core.AudioObjectGetPropertyData(_MAC, ctypes.byref(where), 0, None, ctypes.byref(size), ctypes.byref(found)) == 0 else ()


class Speakers(NamedTuple):
    name: str
    volume: float | None  # from 0 to 1, or None if they have their own knob
    muted: bool
    worn: bool            # headphones, so the microphone can't hear Vector's own voice

    @property
    def silent(self) -> bool:
        return self.muted or (self.volume is not None and self.volume < TOO_QUIET)


_where = "mac"  # "mac" is always the Mac's own speakers. "follow" is whatever the Mac is using, such as headphones


def talk_through(where: str) -> None:
    global _where
    _where = where


def _plays(device: int) -> bool:
    size = ctypes.c_uint32()
    return _core.AudioObjectGetPropertyDataSize(device, ctypes.byref(_Where(_code("stm#"), _code("outp"), 0)), 0, None, ctypes.byref(size)) == 0 and size.value > 0


def _device() -> int:
    """The speakers Vector talks through."""
    own = next((d for d in _all() if _ask(d, "tran") == _code("bltn") and _plays(d) and not _WORN.search(_name(d))), None) if _where == "mac" else None
    return own or _ask(_MAC, "dOut") or 0


def set_volume(level: float) -> bool:
    """Turns up the speakers Vector uses, from 0 to 1, and unmutes them."""
    out, sides = _device(), _code("outp")
    loud, on = ctypes.c_float(max(0.0, min(1.0, level))), ctypes.c_uint32(0)
    _core.AudioObjectSetPropertyData(out, ctypes.byref(_Where(_code("mute"), sides, 0)), 0, None, 4, ctypes.byref(on))
    return _core.AudioObjectSetPropertyData(out, ctypes.byref(_Where(_code("vmvc"), sides, 0)), 0, None, 4, ctypes.byref(loud)) == 0


def for_library() -> int | None:
    """Those same speakers, the way the sound library counts them. None means whatever the Mac is using."""
    import sounddevice as sd
    name = _name(_device())
    return next((i for i, d in enumerate(sd.query_devices()) if d["max_output_channels"] > 0 and d["name"] == name), None)


def speakers() -> Speakers:
    out = _device()
    volume, name = _ask(out, "vmvc", "outp", ctypes.c_float), _name(out)
    return Speakers(name, None if volume is None else round(volume, 3), bool(_ask(out, "mute", "outp")), bool(_WORN.search(name)))


def plugged_in() -> tuple:
    """Changes whenever a device comes or goes, or you pick another one."""
    return _ask(_MAC, "dOut"), _ask(_MAC, "dIn "), _all()


class Sound:
    """Everything that holds a speaker or a microphone does it through this, so they can all let go together."""
    def __init__(self, look: Callable[[], tuple] = plugged_in) -> None:
        self.lock = RLock()
        self._look, self._seen = look, look()
        self._last, self._busy = self._seen, False
        self._users: list = []

    def add(self, user) -> None:
        """`user` has let_go(), which frees its device, and carry_on(), which takes the new one if it was using one."""
        self._users.append(user)

    @contextmanager
    def using(self):
        with self.lock:
            yield

    @property
    def changed(self) -> bool:
        return self._look() != self._seen

    def tick(self) -> bool:
        """Call this about once a second. Plugging something in sets off a burst of changes, so it waits for them to settle."""
        now = self._look()
        settled, self._last = now == self._last, now
        if now == self._seen or not settled or self._busy:
            return False
        self._busy = True
        Thread(target=self._again, name="sound", daemon=True).start()
        return True

    def _again(self) -> None:
        try:
            self.start_over()
        except Exception:
            log.exception("The sound couldn't start over")
        finally:
            self._busy = False

    def start_over(self) -> None:
        import sounddevice as sd
        with self.lock:
            for user in self._users:
                user.let_go()
            try:
                sd._terminate()
            finally:
                sd._initialize()
                self._seen = self._look()
                for user in self._users:
                    try:
                        user.carry_on()
                    except Exception:
                        log.exception("%s couldn't carry on after the sound changed", type(user).__name__)
        log.info("The sound changed. Speaking through %s", speakers().name)


sound = Sound()
