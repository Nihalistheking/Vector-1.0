"""Reading and sending texts by voice. All of it happens on this Mac, with no AI involved, and sending always asks first."""
from __future__ import annotations

import re
import subprocess
from urllib.parse import quote

from .mac import Trouble, quoted, script

_SEND = re.compile(r"^(?:please )?(?:send (?:a )?(?:text|message)(?: message)? to|text|message|imessage) (?P<who>(?:my )?[\w.'’-]+(?-i:(?: (?!I\b)[A-Z][\w.'’-]*){0,2}))(?:,| that| saying| and say| to say|:)? (?P<what>.{1,500})$", re.I)
_WHATSAPP = re.compile(r"^(?:please )?(?:whatsapp|send (?:a )?whatsapp(?: message)? to) (?P<who>(?:my )?[\w.'’-]+(?-i:(?: (?!I\b)[A-Z][\w.'’-]*){0,2}))(?:,| that| saying| and say| to say|:)? (?P<what>.{1,500})$", re.I)
_TELL = re.compile(r"^(?:please )?(?:let (?P<a>[\w.'’-]+) know|tell (?P<b>[\w.'’-]+))(?: that)? (?P<what>.{1,500}?) (?:by|in a|over|with a|via) (?:text|message|imessage)$", re.I)
_READ = re.compile(r"(?:do i have |are there |have i got )?(?:any |my )?(?:new |recent |latest |last |unread )*(?:texts?|messages?|whatsapps?)(?: lately)?|(?:read|check|show)(?: me)? (?:my |the )?(?:new |recent |latest |last |unread )*(?:texts?|messages?|whatsapps?)|who(?: s| has| just)?(?: just)? texted(?: me)?|what did (?P<who>\w+) (?:text|say|message)(?: me)?")


def wants_reading(text: str) -> str | None:
    """"" to read the latest from anyone, a name to read theirs, or None if it isn't that."""
    said = " ".join(re.sub(r"[^\w ]", " ", re.sub(r"[’']", " ", text.lower())).split())
    said = re.sub(r"^(?:hey |ok )?vector ", "", said)
    m = _READ.fullmatch(said)
    return None if not m else m["who"] or ""


def wants_sending(text: str) -> tuple[str, str, str] | None:
    """(app, who, what), or None."""
    said = re.sub(r"^\W*(?:(?:hey |ok )?vector\b\W*)?(?:can you |could you )?", "", " ".join(text.split()), flags=re.I).rstrip()
    for app, pattern in (("WhatsApp", _WHATSAPP), ("Messages", _SEND), ("Messages", _TELL)):
        if m := pattern.match(said):
            g = m.groupdict()
            who = (g.get("who") or g.get("a") or g.get("b") or "").strip()
            if who.lower() in ("me", "it", "them", "that", "this", "everyone", "a", "the", "is", "or", "and", "book", "editor"):
                return None
            what = g["what"].strip(" ,")
            return app, re.sub(r"^my ", "", who, flags=re.I), what[:1].upper() + what[1:]
    return None


class People:
    """Finds the number for a name, in your Contacts."""
    def __init__(self, read=None) -> None:
        self._read = read or self._contacts

    @staticmethod
    def _contacts() -> list[tuple[list[str], str]]:
        import Contacts as CN
        if CN.CNContactStore.authorizationStatusForEntityType_(CN.CNEntityTypeContacts) != 3:
            raise Trouble("I need the Contacts permission to find their number.")
        found = []
        wanted = [CN.CNContactGivenNameKey, CN.CNContactFamilyNameKey, CN.CNContactNicknameKey, CN.CNContactPhoneNumbersKey]

        def each(person, stop) -> None:
            numbers = [str(n.value().stringValue()) for n in person.phoneNumbers() or []]
            if numbers:
                given, family, nick = (str(x or "") for x in (person.givenName(), person.familyName(), person.nickname()))
                found.append(([n for n in (nick, given, f"{given} {family}".strip()) if n], numbers[0]))
        CN.CNContactStore.alloc().init().enumerateContactsWithFetchRequest_error_usingBlock_(CN.CNContactFetchRequest.alloc().initWithKeysToFetch_(wanted), None, each)
        return found

    def find(self, who: str) -> tuple[str, str]:
        """(the full name, the number). It never guesses between two people."""
        wanted = who.lower().strip()
        people = self._read()
        match = [(names, number) for names, number in people if wanted in (n.lower() for n in names)]
        if len(match) > 1:
            exact = [m for m in match if m[0][-1].lower() == wanted or m[0][0].lower() == wanted and len(m[0]) == 3]
            match = exact if len(exact) == 1 else match
        if not match:
            raise Trouble(f"I can't find {who} in your contacts.")
        if len(match) > 1:
            raise Trouble(f"There's more than one {who}: {' or '.join(m[0][-1] for m in match[:3])}. Say the full name.")
        return match[0][0][-1], match[0][1]


def send(number: str, text: str) -> str:
    script(f'tell application "Messages" to send {quoted(text)} to participant {quoted(number if "@" in number else re.sub(r"[^+0-9]", "", number))} of (1st account whose service type = iMessage)')
    return "Sent."


def send_to_group(chat: str, text: str) -> str:
    script(f'tell application "Messages" to send {quoted(text)} to chat id {quoted(chat)}')
    return "Sent."


def fill_whatsapp(number: str, text: str) -> str:
    """WhatsApp doesn't let other apps send, so it's written for you and you press Return."""
    digits = re.sub(r"\D", "", number)
    subprocess.run(["/usr/bin/open", f"whatsapp://send?phone={digits if len(digits) > 10 else '1' + digits}&text={quote(text)}"], check=False, timeout=15)
    return "It's written in WhatsApp. Press Return to send it."


def aloud(texts: list[dict], who: str = "") -> str:
    if who:
        texts = [t for t in texts if who.lower() in t["who"].lower()]
    if not texts:
        return f"Nothing from {who[:1].upper()}{who[1:]} lately." if who else "No texts lately."
    return " ".join(f"{t['who']}{' in ' + t['group'] if t['group'] else ''} says, {t['text'].rstrip('.')}." for t in texts[:3])
