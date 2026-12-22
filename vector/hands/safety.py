"""The rules for everything Vector does on your Mac.

They're code, not instructions to an AI, so no brain, website or message can talk its way around them.
Every action gets one of three answers: go ahead, ask you first, or never.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

GO, ASK, NEVER = "go", "ask", "never"

BLOCKED_APPS = ("Messages", "WhatsApp", "Passwords", "Keychain Access", "1Password", "Bitwarden", "LastPass", "Dashlane", "Wallet")

_PLAIN_WORDS = {"Messages", "Passwords", "Wallet"}  # also ordinary words, so they only count as the names of apps

_SECRET = re.compile(r"\b(pass ?(?:word|code|phrase)|pin(?: code| number)?|cvv|cvc|security code|card (?:number|holder)|credit card|debit card|expir(?:y|ation) date|"
                     r"routing number|account number|sort code|iban|social security|ssn|passport (?:no|number)|driver.?s licen[cs]e|(?:one.?time|verification|authentication|backup|recovery) (?:code|key)|"
                     r"2fa|otp|(?:private|secret|api|access) (?:key|token))\b", re.I)
_BANK = re.compile(r"\b(online banking|bank ?of|bankofamerica|[a-z]*bank\b|chase|wells ?fargo|citi(?:bank)?|capital ?one|american ?express|amex|discover ?card|paypal|venmo|cash ?app|zelle|"
                   r"coinbase|robinhood|fidelity|vanguard|schwab|stripe|credit ?union)\b", re.I)
_NOT_A_BANK = re.compile(r"\b(food ?bank|river ?bank|blood ?bank|test ?bank|question ?bank|word ?bank|data ?bank|piggy ?bank|power ?bank|memory ?bank)s?\b", re.I)
_FOREVER = re.compile(r"\b(empty (?:the )?(?:trash|bin)|(?:delete|remove|erase) (?:immediately|permanently|forever|all (?:content|data))|erase|format (?:disk|drive)|wipe|factory reset|secure(?:ly)? (?:delete|empty)|delete (?:my )?account)\b", re.I)
_HAND_IN = re.compile(r"\b(submit|turn(?:ing)? (?:it )?in|hand(?:ing)? (?:it )?in|finish (?:attempt|test|quiz)|end (?:test|quiz)|resubmit|mark as done)\b", re.I)
_SCHOOL = re.compile(r"schoology|instructure|\bcanvas\b|classroom\.google|google classroom|studentvue|synergy|edupoint|turnitin|powerschool|blackboard|moodle|college ?board|"
                     r"gradescope|edpuzzle|delta ?math|\bixl\b|khan ?academy|quizizz|kahoot|formative|albert\.io|ap classroom|\.edu\b|\bk12\b", re.I)
_RISKY = re.compile(r"\b(send|post|publish|share|reply|forward|submit|delete|remove|discard|trash|buy|purchase|order|pay|check ?out|subscribe|unsubscribe|donate|transfer|book|reserve|"
                    r"sign ?up|create (?:an )?account|register|accept|agree|confirm|allow|authori[sz]e|grant|install|uninstall|log ?out|sign ?out|deactivate|disable|"
                    r"change (?:password|email|plan)|overwrite|replace|reset|restore|shut ?down|restart|merge|push|deploy|invite|call|block|report|unfriend|leave|end)\b", re.I)
_TALKING_APPS = re.compile(r"\b(messages|whatsapp|mail|gmail|outlook|slack|discord|teams|telegram|signal|instagram|facebook|messenger|twitter|x\.com|reddit|snapchat|zoom)\b", re.I)
_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
_SSN = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")


@dataclass(frozen=True)
class Verdict:
    what: str
    why: str = ""

    def __bool__(self) -> bool:
        return self.what == GO


OK = Verdict(GO)


def is_bank(place: str) -> bool:
    return bool(_BANK.search(_NOT_A_BANK.sub(" ", place)))


def looks_secret(text: str) -> bool:
    """A card number (checked with its built-in check digit) or a Social Security number."""
    for found in _CARD.findall(text) and _CARD.finditer(text):
        digits = [int(c) for c in found.group() if c.isdigit()]
        doubled = [d if i % 2 == 0 else (d * 2 - 9 if d > 4 else d * 2) for i, d in enumerate(reversed(digits))]
        if sum(doubled) % 10 == 0 and len(set(digits)) > 1:
            return True
    return bool(_SSN.search(text))


def _same_app(app: str, blocked: str) -> bool:
    """"Notes" blocks Notes, and "discord" blocks Discord and Discord PTB. A site's name blocks its tabs too, through `look`."""
    app, blocked = app.lower().strip(), blocked.lower().strip()
    return bool(blocked) and (app == blocked or app.startswith(blocked + " "))


def look(app: str, place: str = "", cloud: bool = True, blocked: tuple[str, ...] = BLOCKED_APPS) -> Verdict:
    """Reading or seeing a window. `cloud` is True when Claude would see it."""
    if is_bank(f"{app} {place}"):
        return Verdict(NEVER, "it's a banking page, and I stay out of those")
    if cloud and any(_same_app(app, b) for b in blocked):
        return Verdict(NEVER, f"{app} is on your blocked list, so Claude can't see it")
    if cloud and place and any(re.search(rf"(?<!\w){re.escape(b.strip())}(?!\w)", place, re.I) for b in blocked if b.strip() not in _PLAIN_WORDS):
        return Verdict(NEVER, "it's on your blocked list, so Claude can't see it")
    return OK


YOURS_TO_ANSWER = {"SecurityAgent", "UserNotificationCenter", "universalAccessAuthWarn", "CoreServicesUIAgent", "loginwindow", "Vector"}  # macOS asking you something, and Vector's own switches


def press(label: str, app: str = "", place: str = "") -> Verdict:
    """Clicking something, judged by what's written on it and where it is."""
    if app in YOURS_TO_ANSWER:
        return Verdict(NEVER, "that's for you to answer, not me")
    where = f"{app} {place}"
    if _FOREVER.search(label):
        return Verdict(NEVER, "it would delete something for good")
    if _HAND_IN.search(label) and _SCHOOL.search(where):
        return Verdict(NEVER, "you always hand in schoolwork yourself")
    if is_bank(where) or _SECRET.search(label):
        return Verdict(NEVER, "I stay out of banking and passwords")
    if not label.strip():
        return Verdict(ASK, "I can't tell what that button does")
    if m := _RISKY.search(label):
        return Verdict(ASK, f"it would {m[1].lower()} something" if m[1].lower() not in ("call", "end", "leave", "block", "report") else "that's hard to take back")
    return OK


_LOOKING = re.compile(r"\b(search|find|filter|sort|next|previous|back|continue reading|show|more|go to page|log ?in|sign ?in)\b", re.I)


READ_ONLY = re.compile(r"https?://(?:docs|drive|mail|calendar|myaccount|accounts|photos|contacts|keep|chat|meet|groups|sites|script|admin)\.google\.com\b", re.I)  # signed in to by you, for reading. Classroom has its own rule: help, but never hand in


def web_press(label: str, sends: bool, place: str = "") -> Verdict:
    """Pressing something in Vector's own browser. `sends` is True if it would send off a filled-in form."""
    if READ_ONLY.search(place):
        return Verdict(NEVER, "I only read in your Google accounts")
    verdict = press(label, "", place)
    if verdict.what == GO and sends and not _LOOKING.search(label):
        if _SCHOOL.search(place):
            return Verdict(NEVER, "it would send a form on a school page, and you always hand things in yourself")
        return Verdict(ASK, "it would send what's filled in on that page")
    return verdict


def web_type(text: str, field: str, secure: bool, enter: bool, search: bool, place: str = "") -> Verdict:
    if READ_ONLY.search(place):
        return Verdict(NEVER, "I only read in your Google accounts")
    verdict = type_text(text, field, secure, "", place)
    if verdict.what == GO and enter and not search:
        if _SCHOOL.search(place):
            return Verdict(NEVER, "pressing Return on a school page can hand something in, and you always do that yourself")
        return Verdict(ASK, "pressing Return there could send it")
    return verdict


def type_text(text: str, field: str = "", secure: bool = False, app: str = "", place: str = "") -> Verdict:
    if secure or _SECRET.search(field):
        return Verdict(NEVER, "I never type passwords, codes or card details")
    if is_bank(f"{app} {place}"):
        return Verdict(NEVER, "I stay out of banking")
    if looks_secret(text):
        return Verdict(NEVER, "that looks like a card or Social Security number")
    if "\n" in text and _TALKING_APPS.search(f"{app} {place}"):
        return Verdict(ASK, "that would send it")
    return OK


def remember(fact: str) -> Verdict:
    if _SECRET.search(fact) or looks_secret(fact):
        return Verdict(NEVER, "I don't keep passwords, codes or card details")
    return OK


def keys(combo: str, app: str = "", place: str = "") -> Verdict:
    parts = set(combo.lower().replace("command", "cmd").replace("backspace", "delete").replace("enter", "return").replace("option", "alt").split("+"))
    where = f"{app} {place}"
    if {"cmd", "shift", "delete"} <= parts:
        return Verdict(NEVER, "it would empty the Trash")
    if is_bank(where):
        return Verdict(NEVER, "I stay out of banking")
    if {"cmd", "delete"} <= parts:
        return Verdict(ASK, "it would move something to the Trash")
    if "return" in parts and _SCHOOL.search(where):
        return Verdict(NEVER, "on a school page that can hand something in, and you always do that yourself")
    if "return" in parts and ("cmd" in parts or _TALKING_APPS.search(where)):
        return Verdict(ASK, "that would send it")
    if {"cmd", "shift", "d"} <= parts and "mail" in where.lower():
        return Verdict(ASK, "that would send it")
    if {"cmd", "shift", "q"} <= parts:
        return Verdict(ASK, "that would log you out")
    return OK


def web(url: str) -> Verdict:
    if not re.match(r"https?://[\w.-]+", url, re.I):
        return Verdict(NEVER, "I only open normal web addresses")
    if is_bank(url.split("?")[0]):
        return Verdict(NEVER, "it's a banking page, and I stay out of those")
    if looks_secret(url) or len(url.partition("?")[2]) > 400:  # a page could try to smuggle your things out inside an address
        return Verdict(ASK, "that address carries a lot of information with it")
    return OK


def file(action: str, path: str | Path, to: str | Path | None = None, home: Path | None = None) -> Verdict:
    """read, make, change, move or trash. There is no way to delete a file for good."""
    home = (home or Path.home()).resolve()
    for p in filter(None, (path, to)):
        full = Path(p).expanduser().resolve()
        if not full.is_relative_to(home):
            return Verdict(NEVER, "it's outside your own files")
        inside = full.relative_to(home).parts
        if inside and (inside[0] == "Library" or any(part.startswith(".") for part in inside)):
            return Verdict(NEVER, "it's a hidden or system file")
        if action != "read" and len(inside) <= 1 and (not inside or full.is_dir()) and action in ("move", "trash"):
            return Verdict(NEVER, "it's one of your main folders")
        if re.search(r"\.(?:keychain|pem|key|p12|kdbx|env)\b|passwords?\b", full.name, re.I):
            return Verdict(NEVER, "it looks like it holds passwords or keys")
    if action == "trash":
        return Verdict(ASK, "it would go to the Trash")
    if action == "change":
        return Verdict(ASK, "it would change a file you already have")
    if action == "move" and to and Path(to).expanduser().exists() and Path(to).expanduser().is_file():
        return Verdict(ASK, "it would replace another file")
    return OK if action in ("read", "make", "move") else Verdict(ASK, "I haven't done that before")


_LOOKS = re.compile(r"^(?:ls|pwd|cat|head|tail|wc|file|stat|du|df|date|which|echo|grep|rg|find|sort|uniq|diff|tree|git (?:status|log|diff|show|branch|blame|remote -v|ls-files)|"
                    r"(?:python3?|node|swift|java|javac|gcc|clang|npm|pip3?|uv|gradle|\./gradlew) (?:--version|-V))\b")
_WRECKS = re.compile(r"\b(rm|rmdir|shred|srm|unlink|mkfs|dd|diskutil|sudo|su|chown|csrutil|spctl|tccutil|security|launchctl|nvram|killall|git (?:clean|reset --hard|push .*(?:-f|--force)))\b|-delete\b|(?:curl|wget)\b.*\|\s*(?:ba|z)?sh|:\(\)\s*\{|>\s*/dev/")


def shell(command: str) -> Verdict:
    """A command while coding. Looking around is fine, anything that changes things is asked, and wrecking things is never allowed."""
    if _WRECKS.search(command):
        return Verdict(NEVER, "it could delete things for good or change how your Mac is protected")
    parts = [p.strip() for p in re.split(r"\|\||&&|[;|\n]", command) if p.strip()]
    if parts and all(_LOOKS.match(p) for p in parts) and not re.search(r"[>`]|\$\(|-exec\b|-fprint", command):
        return OK
    return Verdict(ASK, "it runs a command that can change things")
