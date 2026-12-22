"""Takes a picture of one of Vector's screens, with made-up data, in an invisible Chrome.

    .venv/bin/python tests/look.py 1440x900 school study
    .venv/bin/python tests/look.py 390x844 school study "document.querySelector('[data-do=flip]').click()"

It prints where the picture is, and any script errors. Anything after the page and tab is JavaScript to run first.
"""
import functools
import http.server
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

WEB = Path(__file__).parents[1] / "vector/hud/web"


class Quiet(http.server.SimpleHTTPRequestHandler):
    log_message = lambda *_: None


def main() -> None:
    (width, height), page, *rest = map(int, sys.argv[1].split("x")), *sys.argv[2:]
    tab, *scripts = rest or [""]
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(WEB)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    out, problems = Path(tempfile.mkdtemp(prefix="vector-look-")) / f"{page}-{tab or 'main'}-{width}.png", []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, args=["--use-angle=metal", "--mute-audio"])
        view = browser.new_page(viewport={"width": width, "height": height})
        view.on("pageerror", lambda e: problems.append(str(e)))
        view.goto(f"http://127.0.0.1:{server.server_port}/index.html")
        view.wait_for_timeout(900)
        view.evaluate("([page, tab]) => { hear('screen', page); if (tab) hear('tab', tab); }", [page, tab])
        view.wait_for_timeout(900)
        for script in scripts:
            view.evaluate(script)
            view.wait_for_timeout(700)
        wide = view.evaluate("document.documentElement.scrollWidth - innerWidth")
        view.screenshot(path=str(out))
        browser.close()
    print(out)
    print("script errors:", problems or "none", "| wider than the screen by:", max(0, wide))


if __name__ == "__main__":
    main()
