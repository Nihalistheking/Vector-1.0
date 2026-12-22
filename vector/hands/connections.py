"""Your Google and Spotify connections, which come through your Claude account. The same rules apply: reading is fine,
anything that sends, shares or changes something asks you first, and nothing is deleted for good."""
from __future__ import annotations

import re

from .safety import ASK, NEVER, OK, Verdict, looks_secret

# Switching these on makes Claude read a lot more for every question, so it's only done when a request needs them.
NEEDED = re.compile(r"^(?:\[[^\]]*\] )?\W*(?:(?:hey|ok|okay) )?(?:vector\W+)?(?:please |can you |could you )?(?:play|put on|listen to)\b|\b(briefing|brief me|catch me up|g-?mail|e-?mails?|inbox|mailbox|unread|google (?:docs?|drive|sheets?|slides?)|(?:my|a|the|new|in) (?:drive|docs?)\b|spreadsheets?|slide ?shows?|presentations?|slide deck|"
                    r"playlists?|liked songs|spotify|study guide|lab report|essay|cheat sheet|flash ?cards|outline|worksheet|write[- ]?up|(?:write|make|create|draft|save) (?:me )?(?:a|an|the|this|it|that|some)?\s?.{0,40}\b(?:document|report|doc|guide|notes|paper|letter|script|speech))\b", re.I)
_READS = ("get", "list", "read", "search", "query", "guide", "download", "export", "refresh")
_NICE = {"Gmail": "Gmail", "Google_Docs": "a Google Doc", "Google_Drive": "Google Drive", "Google_Sheets": "a Google Sheet", "Google_Slides": "Google Slides", "Spotify": "Spotify", "Claude_Docs": "Claude Docs"}


def split(tool: str) -> tuple[str, str] | None:
    """mcp__claude_ai_Gmail__send_message -> ("Gmail", "send_message")"""
    m = re.fullmatch(r"mcp__claude_ai_(.+?)__(.+)", tool)
    return (re.sub(r"_[0-9a-f]{8}$", "", m[1]), m[2]) if m else None


class Connections:
    def __init__(self) -> None:
        self.servers: set[str] = set()  # servers from the plugins folder
        self.made: set[str] = set()  # documents Vector made itself, which it may keep working on

    def judge(self, tool: str, given: dict) -> Verdict:
        found = split(tool) or self._plugin(tool)
        if not found:
            return Verdict(NEVER, "I don't know that tool")
        _, action = found
        if action.startswith(_READS):
            return OK
        words = " ".join(str(v) for v in given.values() if isinstance(v, str))
        if looks_secret(words):
            return Verdict(NEVER, "it holds what looks like a card or Social Security number")
        if action.startswith(("send", "reply", "forward")):
            return Verdict(ASK, "it would send an email")
        if action.startswith("delete"):
            return Verdict(NEVER, "it would delete something for good")
        if action.startswith(("trash", "remove", "batch_clear", "mark_")):
            return Verdict(ASK, "it would take something away")
        if action.startswith(("share", "request_access")):
            return Verdict(ASK, "it would share something with other people")
        if action.startswith(("create", "copy", "generate", "label", "unlabel", "untrash", "save", "update_draft", "unmark")):
            return OK
        if any(i in words for i in self.made if len(i) > 8):
            return OK  # still working on its own document
        return Verdict(ASK, "it would change something you already have")

    def _plugin(self, tool: str) -> tuple[str, str] | None:
        m = re.fullmatch(r"mcp__([\w-]+?)__(.+)", tool)
        return (m[1], m[2]) if m and m[1] in self.servers else None

    def question(self, tool: str, given: dict) -> tuple[str, str]:
        """What to ask out loud, and what to show so you can see exactly what would happen."""
        name, action = split(tool) or self._plugin(tool) or ("", tool)
        to = given.get("to") or given.get("toRecipients") or given.get("recipients") or given.get("emailAddress") or ""
        to = ", ".join(map(str, to)) if isinstance(to, list) else str(to)
        said = {"send": "Shall I send this email", "reply": "Shall I send this reply", "forward": "Shall I forward this email", "share": "Shall I share this"}.get(action.split("_")[0])
        if said:
            text = f"{said}{f' to {to}' if to else ''}?"
        else:
            text = f"Shall I {action.replace('_', ' ')} in {_NICE.get(name, name.replace('_', ' '))}?"
        shown = [str(given[k]) for k in ("subject", "body", "htmlBody", "message", "title", "text", "query", "role") if given.get(k)]
        return text, re.sub(r"<[^>]+>", " ", "\n".join(shown))[:600]

    def noticed(self, tool: str, given: dict, result: str) -> None:
        """Remembers what it made, so it can go on editing that without asking each time."""
        if (found := split(tool)) and found[1].startswith(("create", "copy")):
            self.made.update(re.findall(r"[\w-]{25,}", result)[:4])


def describe(tool: str, given: dict) -> str:
    name, action = split(tool) or ("", tool)
    nice = _NICE.get(name, name.replace("_", " "))
    verb = action.split("_")[0]
    if verb == "search":
        return f"Searching {nice.removeprefix('a ')}"
    return {"get": f"Reading {nice}", "read": f"Reading {nice}", "list": f"Looking through {nice}", "create": f"Making something in {nice.removeprefix('a ')}" if name != "Gmail" else "Writing a draft",
            "update": f"Writing in {nice}", "send": "Sending the email", "reply": "Sending the reply", "generate": "Making a playlist"}.get(verb, f"Working in {nice}")
