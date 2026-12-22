"""A video's own captions, asked for the way YouTube's phone app asks. No sign-in, no cookies: only the video's id is sent."""
from __future__ import annotations

import html
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

APP = "20.10.38"
PLAYER = "https://www.youtube.com/youtubei/v1/player?prettyPrint=false"
AGENT = f"com.google.android.youtube/{APP} (Linux; U; Android 14)"


class NoTranscript(Exception):
    """The video has no captions at all."""


class CantRead(Exception):
    """YouTube didn't give it to us: private, gone, age-limited, or no connection."""


@dataclass
class Video:
    id: str
    title: str
    channel: str
    seconds: int
    lines: list[tuple[float, str]]  # (when it's said, what's said)

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.id}"


def video_id(text: str) -> str | None:
    """The id in the first YouTube link in the text."""
    for found in re.findall(r"(?:https?://)?(?:[\w-]+\.)?(?:youtube(?:-nocookie)?\.com|youtu\.be)/[^\s<>\"')\]]+", text or ""):
        link = urlparse(found if "://" in found else f"https://{found}")
        parts = [p for p in link.path.split("/") if p]
        if link.hostname and link.hostname.endswith("youtu.be"):
            candidate = parts[0] if parts else ""
        elif parts[:1] in (["shorts"], ["live"], ["embed"], ["v"]):
            candidate = parts[1] if len(parts) > 1 else ""
        else:
            candidate = parse_qs(link.query).get("v", [""])[0]
        if re.fullmatch(r"[\w-]{11}", candidate):
            return candidate
    return None


def _get(url: str, body: bytes | None = None) -> bytes:
    headers = {"User-Agent": AGENT, "Accept-Language": "en"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=headers), timeout=20) as answer:
        return answer.read(8_000_000)


def fetch(vid: str, get=_get) -> Video:
    try:
        said = json.loads(get(PLAYER, json.dumps({"context": {"client": {"clientName": "ANDROID", "clientVersion": APP, "hl": "en"}}, "videoId": vid}).encode()))
    except (OSError, ValueError) as e:
        raise CantRead("I couldn't reach YouTube.") from e
    if said.get("playabilityStatus", {}).get("status") != "OK":
        raise CantRead("YouTube won't show me that video. It may be private, removed or age-limited.")
    details = said.get("videoDetails", {})
    tracks = said.get("captions", {}).get("playerCaptionsTracklistRenderer", {}).get("captionTracks", [])
    if not tracks:
        raise NoTranscript(details.get("title", ""))

    def rank(t: dict) -> tuple[bool, bool]:  # English first, and typed by a person before guessed by YouTube
        return not str(t.get("languageCode", "")).startswith("en"), t.get("kind") == "asr"
    address = str(min(tracks, key=rank).get("baseUrl", ""))
    if not re.match(r"https://(?:www\.)?youtube\.com/", address):
        raise CantRead("I couldn't read that video's captions.")
    try:
        lines = parse(get(address))
    except (OSError, ET.ParseError) as e:
        raise CantRead("I couldn't read that video's captions.") from e
    if not lines:
        raise NoTranscript(details.get("title", ""))
    return Video(vid, str(details.get("title", "A video"))[:200], str(details.get("author", ""))[:80], int(details.get("lengthSeconds") or 0), lines)


def parse(xml: bytes) -> list[tuple[float, str]]:
    """Both shapes YouTube sends: <p t="milliseconds"> and <text start="seconds">."""
    out: list[tuple[float, str]] = []
    for e in ET.fromstring(xml).iter():
        if e.tag not in ("p", "text"):
            continue
        at = float(e.get("t", 0)) / 1000 if e.tag == "p" else float(e.get("start", 0))
        words = " ".join(html.unescape("".join(e.itertext())).split())
        if words and not re.fullmatch(r"[\[(♪ ][^\])]*[\])♪ ]", words):  # [Music], (applause)
            out.append((at, words))
    return out


def clock(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def readable(video: Video, room: int = 110_000) -> tuple[str, bool]:
    """The transcript in half-minute lines with their times, and whether any of it had to be left off."""
    blocks: list[str] = []
    start, words = None, []
    for at, line in video.lines:
        if start is not None and at - start >= 30:
            blocks.append(f"[{clock(start)}] {' '.join(words)}")
            start, words = None, []
        start = at if start is None else start
        words.append(line)
    if words:
        blocks.append(f"[{clock(start)}] {' '.join(words)}")
    out, used = [], 0
    for block in blocks:
        if used + len(block) > room:
            return "\n".join(out), True
        out.append(block)
        used += len(block) + 1
    return "\n".join(out), False
