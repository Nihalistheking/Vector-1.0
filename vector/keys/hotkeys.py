"""Watches for the talk and stop keys anywhere on the Mac.

macOS shows this code every key press, so it only compares key codes and never
stores, logs or sends what you type.
"""
from __future__ import annotations

import logging

import AppKit as A
import ApplicationServices as AX
import Quartz as Q

from .logic import KeyLogic

log = logging.getLogger("vector.keys")


class Hotkeys:
    def __init__(self, logic: KeyLogic) -> None:
        self._logic = logic
        self._tap = None
        self._monitors: list = []

    def allowed(self) -> bool:
        return bool(Q.CGPreflightListenEventAccess())

    def use(self, logic: KeyLogic) -> None:
        """Switches to another talk key straight away."""
        self._logic = logic

    def ask_permission(self) -> None:
        Q.CGRequestListenEventAccess()

    def start(self) -> bool:
        """Must run on the main thread. Returns False until macOS allows it."""
        if self._tap or self._monitors:
            return True
        if not self.allowed():
            return self._start_through_accessibility()
        mask = Q.CGEventMaskBit(Q.kCGEventFlagsChanged) | Q.CGEventMaskBit(Q.kCGEventKeyDown)
        self._tap = Q.CGEventTapCreate(Q.kCGSessionEventTap, Q.kCGHeadInsertEventTap, Q.kCGEventTapOptionListenOnly,
                                       mask, self._event, None)
        if not self._tap:
            return False
        source = Q.CFMachPortCreateRunLoopSource(None, self._tap, 0)
        Q.CFRunLoopAddSource(Q.CFRunLoopGetMain(), source, Q.kCFRunLoopCommonModes)
        Q.CGEventTapEnable(self._tap, True)
        log.info("Watching for the talk and stop keys")
        return True

    def _start_through_accessibility(self) -> bool:
        """An app you've let control your Mac may also notice keys, so this works without Input Monitoring."""
        if not AX.AXIsProcessTrusted():
            return False
        mask = A.NSEventMaskFlagsChanged | A.NSEventMaskKeyDown

        def seen(event):
            kind = Q.kCGEventFlagsChanged if event.type() == A.NSEventTypeFlagsChanged else Q.kCGEventKeyDown
            self._event(None, kind, event.CGEvent(), None)
            return event

        self._monitors = [A.NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(mask, lambda e: seen(e) and None),
                          A.NSEvent.addLocalMonitorForEventsMatchingMask_handler_(mask, seen)]
        log.info("Watching for the talk and stop keys, through Accessibility")
        return True

    def _event(self, proxy, kind, event, refcon):
        try:
            if kind in (Q.kCGEventTapDisabledByTimeout, Q.kCGEventTapDisabledByUserInput):
                Q.CGEventTapEnable(self._tap, True)
            else:
                code = Q.CGEventGetIntegerValueField(event, Q.kCGKeyboardEventKeycode)
                flags = Q.CGEventGetFlags(event)
                (self._logic.modifier if kind == Q.kCGEventFlagsChanged else self._logic.key)(code, flags)
        except Exception:
            log.exception("Key handling failed")
        return event
