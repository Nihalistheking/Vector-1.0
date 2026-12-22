"""A plain Mac box for typing a login. What you type goes straight to your Keychain and is never shown, logged or sent to an AI."""
from __future__ import annotations

import AppKit as A
import Foundation as F


def ask(title: str, about: str, fields: list[tuple[str, str, bool]]) -> dict | None:
    """`fields` are (name, label, secret). Returns what you typed, or None if you cancelled. Must run on the main thread."""
    alert = A.NSAlert.alloc().init()
    alert.setMessageText_(title)
    alert.setInformativeText_(about)
    alert.addButtonWithTitle_("Connect")
    alert.addButtonWithTitle_("Cancel")
    row, width = 54, 320
    whole = A.NSView.alloc().initWithFrame_(F.NSMakeRect(0, 0, width, row * len(fields)))
    boxes = {}
    for i, (name, label, secret) in enumerate(fields):
        top = row * (len(fields) - i)
        words = A.NSTextField.labelWithString_(label)
        words.setFrame_(F.NSMakeRect(0, top - 18, width, 17))
        box = (A.NSSecureTextField if secret else A.NSTextField).alloc().initWithFrame_(F.NSMakeRect(0, top - 46, width, 25))
        whole.addSubview_(words)
        whole.addSubview_(box)
        boxes[name] = box
    order = list(boxes.values())
    for one, following in zip(order, order[1:]):
        one.setNextKeyView_(following)
    alert.setAccessoryView_(whole)
    alert.window().setInitialFirstResponder_(order[0])
    A.NSApp.activateIgnoringOtherApps_(True)
    if alert.runModal() != A.NSAlertFirstButtonReturn:
        return None
    typed = {name: str(box.stringValue()).strip() if name != "password" else str(box.stringValue()) for name, box in boxes.items()}
    return typed if all(typed.values()) else None
