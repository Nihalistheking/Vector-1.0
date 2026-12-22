"""One of Vector's web pages inside a Mac window, and the two-way link between them."""
from __future__ import annotations

import json
import logging
from collections.abc import Callable
from pathlib import Path

import AppKit as A
import Foundation as F
import WebKit as W
import objc

WEB = Path(__file__).with_name("web")
log = logging.getLogger("vector.hud")


class _Mail(F.NSObject):
    def userContentController_didReceiveScriptMessage_(self, _, message):
        try:
            note = json.loads(str(message.body()))
            self.page.got(str(note["what"]), note.get("value"))
        except Exception:
            log.exception("Couldn't use a message from the screen")


class _DropWeb(W.WKWebView):
    """The app window's page, which also takes files you drop on it."""
    @objc.python_method
    def _files(self, info) -> list[str]:
        only_files = {A.NSPasteboardURLReadingFileURLsOnlyKey: True}
        return [str(u.path()) for u in info.draggingPasteboard().readObjectsForClasses_options_([F.NSURL], only_files) or []]

    def draggingEntered_(self, info):
        if not self._files(info):
            return A.NSDragOperationNone
        self.page.hear("drag", True)
        return A.NSDragOperationCopy

    def draggingUpdated_(self, info):
        return A.NSDragOperationCopy

    def draggingExited_(self, info):
        self.page.hear("drag", False)

    def prepareForDragOperation_(self, info):
        return True

    def performDragOperation_(self, info):
        self.page.hear("drag", False)
        self.page._tell("dropped", self._files(info))
        return True


class _TapWeb(W.WKWebView):
    """The pop-ups' page. Their window never takes the keyboard away from the app you're in, so without this a click on a button would do nothing."""
    def acceptsFirstMouse_(self, event):
        return True


class Page:
    def __init__(self, file: str, about: dict, size: tuple[float, float], tell: Callable, catch_up: Callable) -> None:
        self._tell, self._catch_up, self._ready = tell, catch_up, False
        self._mail = _Mail.alloc().init()
        self._mail.page = self
        config = W.WKWebViewConfiguration.alloc().init()
        inbox = config.userContentController()
        inbox.addScriptMessageHandler_name_(self._mail, "vector")
        inbox.addUserScript_(W.WKUserScript.alloc().initWithSource_injectionTime_forMainFrameOnly_(
            f"window.VECTOR={json.dumps(about)}", W.WKUserScriptInjectionTimeAtDocumentStart, True))
        self.view = {"window": _DropWeb, "popups": _TapWeb}.get(about.get("mode"), W.WKWebView).alloc().initWithFrame_configuration_(F.NSMakeRect(0, 0, *size), config)
        if about.get("mode") == "window":
            self.view.page = self
            self.view.registerForDraggedTypes_([A.NSPasteboardTypeFileURL])
        self.view.setValue_forKey_(False, "drawsBackground")
        self.view.loadFileURL_allowingReadAccessToURL_(F.NSURL.fileURLWithPath_(str(WEB / file)),
                                                       F.NSURL.fileURLWithPath_(str(WEB)))

    def got(self, what: str, value) -> None:
        if what == "ready":
            self._ready = True
            self.hear("setup", self._catch_up())
        else:
            self._tell(what, value)

    def hear(self, topic: str, value=None) -> None:
        if self._ready:  # until then it has nothing to miss: it catches up when it's ready
            self.view.evaluateJavaScript_completionHandler_(f"hear({json.dumps(topic)},{json.dumps(value)})", None)
