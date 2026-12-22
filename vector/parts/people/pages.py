"""Opens a public web page and gives back its words, so code can check that what a brain says about a professor is really there.

It asks for the page and nothing else: no cookies, no login, and nothing about you.
"""
from __future__ import annotations

import html
import ipaddress
import re
import socket
import unicodedata
import urllib.request
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

MOST = 3_000_000  # bytes


def is_public(url: str) -> bool:
    """An https page out on the internet, and not something on this Mac or this network."""
    try:
        at = urlsplit(url)
        if at.scheme != "https" or not at.hostname or at.username or at.port not in (None, 443):
            return False
        if not re.fullmatch(r"(?:[\w-]+\.)+[a-z]{2,}", at.hostname) or at.hostname.endswith((".local", ".internal", ".lan", ".home", ".test", ".localhost")):
            return False  # a school's page has a real name. Some networks turn a number like 192.168.1.1 into one that looks public
        found = {x[4][0] for x in socket.getaddrinfo(at.hostname, 443, type=socket.SOCK_STREAM)}
        try:
            found |= {x[4][0] for x in socket.getaddrinfo(at.hostname, 443, socket.AF_INET, socket.SOCK_STREAM)}
        except OSError:
            pass  # it only has the newer kind of address
        return all((ip := ipaddress.ip_address(a)).is_global and not ip.is_multicast for a in found)
    except (ValueError, OSError):
        return False


class _Careful(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, newurl) if is_public(newurl) else None


class _Words(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.out, self._off = [], 0

    def handle_starttag(self, tag, attrs) -> None:
        self._off += tag in ("script", "style", "noscript", "template")
        for name, value in attrs:
            if name == "href" and (value or "").lower().startswith("mailto:"):
                self.out.append(" " + unquote(value[7:]).split("?")[0] + " ")
        if tag == "a":
            self.out.append(" ")
        elif tag not in ("b", "i", "em", "strong", "span", "sub", "sup", "u"):
            self.out.append("\n")

    def handle_endtag(self, tag) -> None:
        self._off = max(0, self._off - (tag in ("script", "style", "noscript", "template")))
        if tag == "a":
            self.out.append(" ")

    def handle_data(self, data) -> None:
        if not self._off:
            self.out.append(data)


def words_in(page: str) -> str:
    reader = _Words()
    reader.feed(page)
    return re.sub(r"[ \t]+", " ", re.sub(r"\s*\n\s*", "\n", "".join(reader.out))).strip()


def read(url: str) -> str:
    """The words on a page, or "" if it can't be read here."""
    if not is_public(url):
        return ""
    try:
        ask = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Macintosh)", "Accept": "text/html,text/plain"})
        with urllib.request.build_opener(_Careful, urllib.request.ProxyHandler({})).open(ask, timeout=12) as r:
            if "html" not in (kind := r.headers.get_content_type()) and kind != "text/plain":
                return ""
            text = r.read(MOST).decode(r.headers.get_content_charset() or "utf-8", "replace")
        return words_in(text) if "html" in kind else text
    except (OSError, ValueError, LookupError):
        return ""


def flat(text: str) -> str:
    """Letters and numbers only, so a dash or a line break can't hide a match."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", html.unescape(text)) if not unicodedata.combining(c) and c != "\u00ad")
    return " ".join(re.findall(r"[^\W_]+", plain.lower()))


def has(page: str, words: str) -> bool:
    """True if the page really has these words, in this order."""
    wanted = flat(words)
    return bool(wanted) and f" {wanted} " in f" {flat(page)} "


def has_address(page: str, email: str) -> bool:
    """An email address, also when it's written as "name [at] school [dot] edu"."""
    if not re.fullmatch(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", email):
        return False
    plain = re.sub(r"\s*[\[({]\s*dot\s*[\])}]\s*|\s+dot\s+", ".", re.sub(r"\s*[\[({]\s*at\s*[\])}]\s*|\s+at\s+", "@", page.lower()))
    return bool(re.search(rf"(?<![\w.+-]){re.escape(email.lower())}(?![\w-])", plain))
