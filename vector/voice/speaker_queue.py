"""macOS's own player for sound that's ready in advance. A whole sentence is handed over at once and plays without any more help,
so nothing Vector is busy with can make it crackle. It can also say exactly when each one is heard."""
from __future__ import annotations

import ctypes
from ctypes import POINTER, byref, c_double, c_float, c_int16, c_int32, c_uint8, c_uint32, c_uint64, c_void_p

import numpy as np

from .base import SAMPLE_RATE

_box = ctypes.CDLL("/System/Library/Frameworks/AudioToolbox.framework/AudioToolbox")
_system = ctypes.CDLL("/usr/lib/libSystem.B.dylib")


class _Format(ctypes.Structure):
    _fields_ = [("rate", c_double), ("id", c_uint32), ("flags", c_uint32), ("packet", c_uint32), ("frames", c_uint32), ("frame", c_uint32), ("channels", c_uint32), ("bits", c_uint32), ("zero", c_uint32)]


class _Smpte(ctypes.Structure):
    _fields_ = [("a", c_int16), ("b", c_int16), ("c", c_uint32), ("d", c_uint32), ("e", c_uint32), ("f", c_int16 * 4)]


class _Stamp(ctypes.Structure):
    _fields_ = [("sample", c_double), ("host", c_uint64), ("scalar", c_double), ("word", c_uint64), ("smpte", _Smpte), ("flags", c_uint32), ("zero", c_uint32)]


class _Buffer(ctypes.Structure):
    _fields_ = [("room", c_uint32), ("data", c_void_p), ("size", c_uint32), ("mine", c_void_p), ("n", c_uint32), ("packets", c_void_p), ("count", c_uint32)]


class _Timebase(ctypes.Structure):
    _fields_ = [("numer", c_uint32), ("denom", c_uint32)]


_Done = ctypes.CFUNCTYPE(None, c_void_p, c_void_p, POINTER(_Buffer))
_done = _Done(lambda mine, queue, buffer: None)  # nothing to do: each sentence is one buffer, and they're thrown away with the queue
_base = _Timebase()
_system.mach_timebase_info(byref(_base))
_seconds = lambda host: host * _base.numer / _base.denom / 1e9  # the same clock as time.monotonic()
_box.AudioQueueNewOutput.argtypes = [POINTER(_Format), _Done, c_void_p, c_void_p, c_void_p, c_uint32, POINTER(c_void_p)]
_box.AudioQueueAllocateBuffer.argtypes = [c_void_p, c_uint32, POINTER(POINTER(_Buffer))]
_box.AudioQueueEnqueueBufferWithParameters.argtypes = [c_void_p, POINTER(_Buffer), c_uint32, c_void_p, c_uint32, c_uint32, c_uint32, c_void_p, c_void_p, POINTER(_Stamp)]
_box.AudioQueueStart.argtypes = [c_void_p, c_void_p]
_box.AudioQueueStop.argtypes = _box.AudioQueueDispose.argtypes = [c_void_p, c_uint8]
_box.AudioQueueSetProperty.argtypes = [c_void_p, c_uint32, c_void_p, c_uint32]
_box.AudioQueueGetCurrentTime.argtypes = [c_void_p, c_void_p, POINTER(_Stamp), c_void_p]
for f in ("NewOutput", "AllocateBuffer", "EnqueueBufferWithParameters", "Start", "Stop", "Dispose", "SetProperty", "GetCurrentTime"):
    getattr(_box, f"AudioQueue{f}").restype = c_int32


class NoSpeakers(OSError):
    pass


class SpeakerQueue:
    def __init__(self, device: c_void_p | None = None) -> None:
        """`device` is macOS's own name for the speakers (see speakers.uid), or None for whatever the Mac is using."""
        kind = _Format(SAMPLE_RATE, 0x6C70636D, 1 | 8, 4, 1, 4, 1, 32, 0)  # plain 32-bit samples, one channel
        self._queue = c_void_p()
        if _box.AudioQueueNewOutput(byref(kind), _done, None, None, None, 0, byref(self._queue)) != 0:
            raise NoSpeakers("macOS couldn't open the speakers")
        if device:
            name = c_void_p(device)
            _box.AudioQueueSetProperty(self._queue, 0x61716364, byref(name), ctypes.sizeof(name))  # "aqcd", which speakers
        if _box.AudioQueueStart(self._queue, None) != 0:
            _box.AudioQueueDispose(self._queue, 1)
            raise NoSpeakers("macOS couldn't start the speakers")

    def say(self, audio: np.ndarray) -> float:
        """Hands over a whole sentence. Returns when it will start to be heard, by time.monotonic()'s clock."""
        import time
        audio, buffer, start, now = np.ascontiguousarray(audio, dtype=np.float32), POINTER(_Buffer)(), _Stamp(), _Stamp()
        if _box.AudioQueueAllocateBuffer(self._queue, audio.nbytes, byref(buffer)) != 0:
            raise NoSpeakers("the speakers went away")
        ctypes.memmove(buffer.contents.data, audio.ctypes.data, audio.nbytes)
        buffer.contents.size = audio.nbytes
        if _box.AudioQueueEnqueueBufferWithParameters(self._queue, buffer, 0, None, 0, 0, 0, None, None, byref(start)) != 0:
            raise NoSpeakers("the speakers went away")
        if start.flags & 1 and _box.AudioQueueGetCurrentTime(self._queue, None, byref(now), None) == 0 and now.flags & 3 == 3:
            return _seconds(now.host) + (start.sample - now.sample) / SAMPLE_RATE
        return time.monotonic() + .03

    def close(self) -> None:
        """Silent at once, with everything that was waiting thrown away."""
        queue, self._queue = self._queue, None
        if queue:
            _box.AudioQueueStop(queue, 1)
            _box.AudioQueueDispose(queue, 1)
