"""Things you can say that Vector does itself, straight away, without asking any AI."""
from __future__ import annotations

import re
from dataclasses import dataclass

_EXTRAS = re.compile(r"\b(hey|ok|okay|vector|please|now|can you|could you|would you|will you|for me|just|thanks|thank you)\b")
_ALL = r"(?:the |your |my |those |these |all |all the |all of the )?"
_PANELS = _ALL + r"(?:panels?|overlay|hologram|hud)"
_SCREENS = {"home": "home|dashboard|everything|window|app|yourself", "school": "school|grades?|assignments?|homework",
            "workflow": "workflow|how you work", "alerts": "alerts?|alert list|notifications?",
            "controls": "controls?|settings|options"}


@dataclass(frozen=True)
class Command:
    do: str                 # panels, open or stop
    value: object = None
    reply: str = ""


def spot(text: str) -> Command | None:
    """Only matches when the whole sentence is a command, so normal questions always reach the brain."""
    said = re.sub(r"[^a-z ]", " ", text.lower().replace("’", "").replace("'", ""))
    said = " ".join(_EXTRAS.sub(" ", said).split())
    if re.fullmatch(rf"(?:hide|close|remove|clear|dismiss|lose|get rid of|turn off|switch off) {_PANELS}|turn {_PANELS} off|{_PANELS} (?:off|away)", said):
        return Command("panels", False, "Panels off. I'll stay in the corner.")
    if re.fullmatch(rf"(?:show|open|bring back|bring up|turn on|switch on|unhide)(?: me)? {_PANELS}|turn {_PANELS} (?:back )?on|{_PANELS} (?:back )?on", said):
        return Command("panels", True, "Panels on.")
    for screen, names in _SCREENS.items():
        if re.fullmatch(rf"(?:show|open|bring up|pull up|go to)(?: me)? {_ALL}(?:{names})(?: screen| page| window)?", said):
            return Command("open", screen, "Here you are.")
    if said in ("stop", "stop it", "stop everything", "stop talking", "be quiet", "never mind", "nevermind", "cancel", "cancel that"):
        return Command("stop")
    return None
