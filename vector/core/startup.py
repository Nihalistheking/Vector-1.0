"""Opening when your Mac starts, through macOS's own login items. You can turn it off under Controls, or in System Settings under General."""
from __future__ import annotations

import logging
import os
import struct
import warnings

import Foundation as F

from .choices import read_file, save_file
from .config import DATA

log = logging.getLogger("vector")
OURS = "local.vector.assistant"
_code = lambda four: struct.unpack(">I", four.encode())[0]


def _service():
    """Only for the real app. A test must never change what opens on your Mac."""
    if os.environ.get("VECTOR_DATA") or F.NSBundle.mainBundle().bundleIdentifier() != OURS:
        return None
    import objc
    found: dict = {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        objc.loadBundle("ServiceManagement", found, "/System/Library/Frameworks/ServiceManagement.framework")
    return found["SMAppService"].mainAppService() if "SMAppService" in found else None


def set_open_at_login(on: bool) -> bool:
    service = _service()
    if service is None:
        return False
    answer = service.registerAndReturnError_(None) if on else service.unregisterAndReturnError_(None)
    ok, error = answer if isinstance(answer, tuple) else (answer, None)  # depends on how much Python knows about this part of macOS
    log.info("Opening when the Mac starts is %s%s", "on" if on and ok else "off", "" if ok else f", because {error.localizedDescription() if error else 'macOS said no'}")
    save_file(DATA / "startup.json", {"asked": True})
    return bool(ok)


def first_time(on: bool) -> None:
    """You asked for this, so it's switched on once. If you turn it off in System Settings later, it stays off."""
    if on and not read_file(DATA / "startup.json", {}).get("asked"):
        set_open_at_login(True)


def opened_by_the_mac() -> bool:
    """True if macOS opened Vector as it started, rather than you. Then it's just the orb."""
    event = F.NSAppleEventManager.sharedAppleEventManager().currentAppleEvent()
    if event is None or event.eventID() != _code("oapp"):
        return False
    how = event.paramDescriptorForKeyword_(_code("prdt"))
    return bool(how) and how.enumCodeValue() == _code("lgit")
