"""Draws Vector's app icon from the same sphere you see on screen, into launcher/Vector.icns."""
import base64
import subprocess
import sys
import tempfile
from pathlib import Path

import AppKit as A
import Foundation as F
import WebKit as W
from PyObjCTools import AppHelper

HERE = Path(__file__).parent
WEB = HERE.parent / "vector" / "hud" / "web"
PAGE = """<!DOCTYPE html><style>canvas{position:fixed;left:0;top:0;width:512px;height:512px}</style><canvas id=c></canvas>
<script src="core.js"></script><script>
const c = document.getElementById('c'), h = Hologram(c, {points: 5200, traces: 170, rings: 'small', floor: false, dust: 0, dpr: 2, solid: 1, bloom: 1.15});
h.at(256, 256, 118, true); h.formed = 1; h.state = 'speaking'; h.start(); let n = 0;
function icon() {
  h.once(); const s = 1024, big = document.createElement('canvas'), g = big.getContext('2d'); big.width = big.height = s;
  const box = () => { g.beginPath(); g.roundRect(100, 100, 824, 824, 186); };
  box(); const bg = g.createRadialGradient(512, 470, 40, 512, 512, 600); bg.addColorStop(0, '#0c4a66'); bg.addColorStop(.55, '#05202f'); bg.addColorStop(1, '#010a10'); g.fillStyle = bg; g.fill();
  g.save(); box(); g.clip(); const k = 824 / 700; g.drawImage(c, 512 - 512 * k, 512 - 512 * k, 1024 * k, 1024 * k); g.restore();
  box(); g.strokeStyle = 'rgba(160,232,255,.38)'; g.lineWidth = 5; g.stroke(); return big.toDataURL('image/png').split(',')[1];
}</script>"""


def main() -> None:
    app = A.NSApplication.sharedApplication()
    app.setActivationPolicy_(A.NSApplicationActivationPolicyAccessory)
    page = WEB / "icon-draft.html"
    page.write_text(PAGE)
    window = A.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(F.NSMakeRect(0, 0, 512, 512), 0, 2, False)
    window.setIgnoresMouseEvents_(True)
    window.setAlphaValue_(.01)
    view = W.WKWebView.alloc().initWithFrame_configuration_(F.NSMakeRect(0, 0, 512, 512), W.WKWebViewConfiguration.alloc().init())
    window.setContentView_(view)
    window.orderFrontRegardless()
    view.loadFileURL_allowingReadAccessToURL_(F.NSURL.fileURLWithPath_(str(page)), F.NSURL.fileURLWithPath_(str(WEB)))

    def save(data, error) -> None:
        page.unlink()
        if error:
            print(error)
        else:
            with tempfile.TemporaryDirectory() as folder:
                whole, pieces = Path(folder) / "whole.png", Path(folder) / "Vector.iconset"
                whole.write_bytes(base64.b64decode(str(data)))
                pieces.mkdir()
                for size in (16, 32, 128, 256, 512):
                    for scale, tail in ((1, ""), (2, "@2x")):
                        subprocess.run(["sips", "-z", str(size * scale), str(size * scale), str(whole), "--out",
                                        str(pieces / f"icon_{size}x{size}{tail}.png")], check=True, capture_output=True)
                subprocess.run(["iconutil", "-c", "icns", str(pieces), "-o", str(HERE / "Vector.icns")], check=True)
                if len(sys.argv) > 1:
                    Path(sys.argv[1]).write_bytes(whole.read_bytes())
            print("Drew launcher/Vector.icns")
        AppHelper.stopEventLoop()

    F.NSTimer.scheduledTimerWithTimeInterval_repeats_block_(
        4, False, lambda _: view.evaluateJavaScript_completionHandler_("icon()", save))
    AppHelper.runEventLoop(installInterrupt=True)


main()
