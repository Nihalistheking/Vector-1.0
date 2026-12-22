"""Reading things: web pages, PDFs, Word files, photos and Schoology.

It can open a page, follow a link and use a search box. It has no way to press a button, tick a box or send a form, so nothing can be handed in from here.
"""
from __future__ import annotations

import re
import tempfile
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path
from threading import RLock
from urllib.parse import urlparse

from ...hands import files, safety
from ...hands.browser import HOME_NETWORK
from ...hands.mac import Trouble

PHOTO = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".tif", ".tiff", ".webp", ".gif", ".bmp"}
SCHOOLOGY = "https://app.schoology.com/home"
GOOGLE = re.compile(r"https://(?:docs|drive)\.google\.com/\S+")
NOT_SOURCES = re.compile(r"(?:^|\.)(?:wikipedia|wikihow|fandom|reddit|quora|chegg|coursehero|studocu|sparknotes|cliffsnotes|litcharts|enotes|gradesaver|brainly|quizlet|studymode|ipl|bartleby|medium|tiktok|youtube|facebook|x|twitter|pinterest)\.(?:org|com)$", re.I)
MOST = 400_000
_NUMBER = re.compile(r" ?\[\d{1,4}\](?= |$|[.,;:)|])")         # the numbers the browser puts next to links
_HAND_IN = re.compile(r"\b(?:submit|submission|turn in|hand in|mark as|upload|attempt|start (?:quiz|test))\b", re.I)


def tidy(shown: str) -> str:
    """A page as the browser shows it, without the browser's own notes."""
    lines = shown.split("\n")
    start = next((i + 1 for i, x in enumerate(lines[:4]) if x.startswith("What it says")), 0)
    lines = [x for x in lines[start:] if not re.match(r"\[\d+\] |…\(part \d+ of \d+\)$", x)]
    return "\n".join(_NUMBER.sub("", x) for x in lines).strip()


class _Careful(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _fine(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fine(url: str) -> None:
    if not url.startswith(("https://", "http://")) or HOME_NETWORK.match(url) or not safety.web(url):
        raise Trouble("I don't open addresses like that.")


def fetch_pdf(url: str) -> list[dict]:
    """A PDF from the web, page by page. It's read and thrown away."""
    _fine(url)
    opener = urllib.request.build_opener(_Careful)
    try:
        with opener.open(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
            raw = r.read(30_000_000)
    except Trouble:
        raise
    except Exception as e:
        raise Trouble("That file wouldn't open.") from e
    if not raw.startswith(b"%PDF"):
        raise Trouble("That isn't a PDF.")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "source.pdf"
        path.write_bytes(raw)
        return pdf_pages(path)


def pdf_pages(path: Path) -> list[dict]:
    """Each page's words, and the page number printed on it if it has one."""
    import Foundation as F
    import Quartz as Q
    doc = Q.PDFDocument.alloc().initWithURL_(F.NSURL.fileURLWithPath_(str(path)))
    pages = []
    for i in range(min(doc.pageCount(), 600) if doc else 0):
        text = str(doc.pageAtIndex_(i).string() or "").strip()
        lines = [x.strip() for x in text.split("\n") if x.strip()]
        found = [m for x in lines[:2] + lines[-2:] if (m := re.fullmatch(r"(?:page )?(\d{1,4})", x, re.I))]
        pages.append({"file_page": i + 1, "printed": found[0][1] if found else "", "text": text})
    return pages


def pdf_pictures(path: Path, most: int = 6) -> list[bytes]:
    """A scanned PDF as pictures, one for each page."""
    import AppKit as A
    import Foundation as F
    import Quartz as Q
    doc = Q.PDFDocument.alloc().initWithURL_(F.NSURL.fileURLWithPath_(str(path)))
    out = []
    for i in range(min(doc.pageCount(), most) if doc else 0):
        small = doc.pageAtIndex_(i).thumbnailOfSize_forBox_(F.NSMakeSize(1240, 1600), Q.kPDFDisplayBoxMediaBox)
        out.append(bytes(A.NSBitmapImageRep.imageRepWithData_(small.TIFFRepresentation()).representationUsingType_properties_(A.NSBitmapImageFileTypeJPEG, {A.NSImageCompressionFactor: .75})))
    return out


class Library:
    def __init__(self, browser, pdf=fetch_pdf) -> None:
        self._browser, self._pdf, self.lock = browser, pdf, RLock()  # one browser, so one reader at a time

    def _whole(self, first: str) -> dict:
        """Everything on the page that's open now. It stops if someone else moved the browser meanwhile."""
        b = self._browser
        url, title, size = b.url, b.title, re.search(r"\(part 1 of (\d+)\)$", first)
        parts = [first]
        for n in range(2, min(int(size[1]), 40) + 1 if size else 0):
            parts.append(b.part(n))
        if b.url != url:
            raise Trouble("The browser was busy with something else.")
        return {"url": url, "title": title, "text": "\n".join(tidy(p) for p in parts)[:MOST], "pages": [],
                "links": [t.label for t in b.things.values() if t.kind == "link" and t.label], "locked": any(t.secure for t in b.things.values())}

    def read(self, url: str) -> dict:
        _fine(url)
        if urlparse(url).path.lower().endswith(".pdf"):
            return self._from_pdf(url)
        if self._browser is None:
            raise Trouble("My browser isn't ready.")
        with self.lock:
            try:
                return self._whole(self._browser.open(url))
            except Trouble as e:
                if "download" not in str(e):
                    raise
        return self._from_pdf(url)

    def _from_pdf(self, url: str) -> dict:
        pages = self._pdf(url)
        text = "\n".join(p["text"] for p in pages)[:MOST]
        if not text.strip():
            raise Trouble("That PDF is only pictures, so I can't check its words.")
        return {"url": url, "title": "", "text": text, "pages": pages, "links": [], "locked": False}

    def follow(self, label: str) -> dict:
        """Opens a link on the page that's open now. Only a real link, and never one that hands something in."""
        with self.lock:
            n, spot = next(((n, t) for n, t in self._browser.things.items() if t.kind == "link" and t.label == label), (0, None))
            if spot is None:
                raise Trouble("That link isn't on the page.")
            if spot.posts or _HAND_IN.search(label) or not safety.web_press(label, spot.posts, self._browser.place):
                raise Trouble("I don't press things like that.")
            return self._whole(self._browser.press(n))

    def search(self, url: str, words: str) -> dict:
        """Uses a library's own search box."""
        with self.lock:
            page = self.read(url)
            if page["locked"]:
                raise Trouble("You're not signed in there.")
            n, spot = next(((n, t) for n, t in self._browser.things.items() if t.search and not t.secure), (0, None))
            if spot is None or not safety.web_type(words, spot.label, spot.secure, True, spot.search, self._browser.place):
                raise Trouble("I couldn't find its search box.")
            return self._whole(self._browser.type(n, words, enter=True))

    def assignment(self, name: str, home: str = SCHOOLOGY) -> dict:
        """An assignment's own page on Schoology, found by its name, with the links to its files."""
        with self.lock:
            page = self.read(home)
            if page["locked"] or re.search(r"/login|/signin|accounts\.google|/saml|/sso", page["url"], re.I):
                raise SignIn("I need you to sign in to Schoology once, in my own browser window. Then close that window and press Start. Or give me the instructions here.")
            label = max(page["links"], key=lambda x: _same(x, name), default="")
            if _same(label, name) < .8:
                raise Trouble("I couldn't find it on your Schoology page. Paste the instructions here, or give me the link or file.")
            found = self.follow(label)
            found["files"] = [x for x in found["links"] if re.search(r"\.(?:pdf|docx?|pptx?|rtf)\b|google (?:doc|slide)", x, re.I) and not _HAND_IN.search(x)][:6]
            return found


class SignIn(Trouble):
    """Only the student can do this one."""


def _same(a: str, b: str) -> float:
    a, b = (re.sub(r"[^a-z0-9 ]", "", re.sub(r"\(.*?\)", "", x.lower())).strip() for x in (a, b))
    return 1.0 if a and b and (a == b or (len(b) > 8 and b in a) or (len(a) > 8 and a in b)) else SequenceMatcher(None, a, b).ratio() if a and b else 0.0


def from_file(path: str) -> dict:
    """A file as {"text"} or, for photos and scans, {"pictures"}."""
    p = files.full(path)
    verdict = safety.file("read", p)
    if not verdict:
        raise Trouble(f"I can't open that, because {verdict.why}.")
    if p.suffix.lower() in PHOTO:
        return {"text": "", "pictures": [files.picture(str(p))], "name": p.name}
    if p.suffix.lower() == ".pdf" and p.is_file():
        text = "\n\n".join(x["text"] for x in pdf_pages(p))
        return {"text": text[:120_000], "pictures": [] if text.strip() else pdf_pictures(p), "name": p.name}
    return {"text": files.read(str(p), 120_000), "pictures": [], "name": p.name}


def order(url: str, kind: str = "") -> int:
    """Best sources first: school databases, then .gov and .edu, then Google Scholar's papers and books."""
    host = (urlparse(url).hostname or "").lower()
    if kind == "database":
        return 0
    if re.search(r"\.(?:gov|edu|mil)$|\.(?:gov|ac)\.[a-z]{2}$", host):
        return 1
    return 2 if kind == "paper" else 3 if kind == "book" else 4


def worth_reading(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    try:
        _fine(url)
    except Trouble:
        return False
    return bool(host) and not NOT_SOURCES.search(host)
