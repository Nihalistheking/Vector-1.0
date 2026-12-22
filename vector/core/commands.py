"""Things you can say that Vector does itself, straight away, without asking any AI."""
from __future__ import annotations

import re
from dataclasses import dataclass

_EXTRAS = re.compile(r"\b(hey|ok|okay|vector|please|now|can you|could you|would you|will you|for me|just|thanks|thank you)\b")
_ALL = r"(?:the |your |my |those |these |all |all the |all of the )?"
_PANELS = _ALL + r"(?:panels?|pop ?ups?|overlay|holograms?|hud)"
_SCREENS = {"home": "home|dashboard|everything|window|app|yourself", "chat": "chat|texts with you|our (?:chat|texts)", "mind": "(?:second )?brain|mind|memory|memories|map|knowledge (?:graph|map)|timelines?", "school": "school|grades?|assignments?|homework",
            "workflow": "workflow|how you work", "alerts": "alerts?|alert list|notifications?",
            "controls": "controls?|settings|options"}


WHAT_I_DO = ("I answer questions, and look things up when I'm not sure. I keep your day, with reminders, timers and a briefing. I can open and use your apps, tidy and write files, "
             "read your email, work on your code, and text people once you say yes. Connect StudentVUE and I'll watch your grades too. Try saying, brief me.")


@dataclass(frozen=True)
class Command:
    do: str                 # panels, open, stop, or something the hands can do
    value: object = None
    reply: str = ""


def spot(text: str) -> Command | None:
    """Only matches when the whole sentence is a command, so normal questions always reach the brain."""
    said = re.sub(r"[^a-z ]", " ", text.lower().replace("’", "").replace("'", ""))
    said = " ".join(_EXTRAS.sub(" ", said).split())
    if re.fullmatch(rf"(?:hide|close|remove|clear|dismiss|lose|get rid of|put away) (?:{_PANELS}|that|this|it|those|these|them|everything|all of (?:that|them|it|this)|(?:the|my) screen)(?: away| off)?", said):
        return Command("pop", "clear")
    if re.fullmatch(r"(?:keep|leave|hold) (?:that|this|it|those) (?:up|there|open|on (?:the |my )?screen)|pin (?:that|this|it)", said):
        return Command("pop", "keep")
    if m := re.fullmatch(r"(?:show|pull up|bring up|put up)(?: me)?(?: my)? (day|schedule|calendar|week|agenda|grades|gpa|report card|homework|due dates|assignments|timers?|music|song)(?: on (?:the |my )?screen)?", said):
        return Command("pop", {"grades": "grades", "gpa": "grades", "report card": "grades", "homework": "due", "due dates": "due", "assignments": "due", "timer": "timers", "timers": "timers", "music": "music", "song": "music"}.get(m[1], "day"), "Here you are.")
    if re.fullmatch(rf"(?:turn off|switch off|no more) {_PANELS}|turn {_PANELS} off|{_PANELS} (?:off|away)", said):
        return Command("panels", False, "Pop-ups off. I'll stay in the corner.")
    if re.fullmatch(rf"(?:show|open|bring back|bring up|turn on|switch on|unhide)(?: me)? {_PANELS}|turn {_PANELS} (?:back )?on|{_PANELS} (?:back )?on", said):
        return Command("panels", True, "Pop-ups on.")
    for screen, names in _SCREENS.items():
        if re.fullmatch(rf"(?:show|open|bring up|pull up|go to)(?: me)? {_ALL}(?:{names})(?: screen| page| window)?", said):
            return Command("open", screen, "Here you are.")
    if re.fullmatch(r"(?:so )?(?:what(?: else)?(?: (?:can|do) you)? do|what are you able to do|what can i (?:say|ask)(?: you)?|how(?: can you)? help(?: me)?|help|show me what you can do)(?: exactly)?", said):
        return Command("open", "home", WHAT_I_DO)
    if re.fullmatch(r"(?:good ?night|night night|nighty night|(?:im|i am|ima|im gonna|i am going to|im going to|im about to|im bout to|im boutta) (?:go(?:ing)? to |off to |heading to |headed to |hit the )?(?:bed|sleep|hay)(?: now| soon)?|time for bed|(?:be )?quiet (?:until morning|for the night|tonight))(?: vector)?", said):
        return Command("sleep", True, "Sleep well. I'll keep quiet until the morning.")
    if re.fullmatch(r"(?:good )?morning|(?:im|i am) (?:up|awake)|wakey wakey", said):
        return Command("sleep", False)
    if re.fullmatch(r"(?:lets|i want to|i wanna|can we) (?:talk|chat)|(?:start|make) (?:a |the )?(?:hands ?free )?call|call(?: me| you)?|(?:go )?hands ?free(?: mode)?|stay on the line", said):
        return Command("call", True)
    if re.fullmatch(r"(?:end|stop|finish) (?:the |this |our )?call|hang up", said):
        return Command("call", False, "Goodbye.")
    if found := _hands(said, text):
        return found
    if said in ("stop", "stop it", "stop everything", "stop talking", "be quiet", "never mind", "nevermind", "cancel", "cancel that"):
        return Command("stop")
    return None


# Everyday things, done on the spot.
_MUSIC = [(r"(?:play|resume|unpause|start)(?: some| my| the)?(?: music| songs?| spotify)?", "play"), (r"(?:pause|stop)(?: the| my)? (?:music|song|spotify)|pause(?: it| that)?", "pause"),
          (r"(?:next|skip)(?: the| this| that)?(?: song| track| one)?", "next"), (r"(?:previous|last)(?: song| track)|go back a (?:song|track)|play that again", "back"),
          (r"what(?:s| is)? (?:this song|playing|this called|song is this|song is playing)|who sings this|who is this by", "what")]
_LOUD = [(r"(?:turn (?:it |the volume |the sound |the music )?up|turn up the (?:volume|sound|music)|volume up|louder|raise the volume)", "up"),
         (r"(?:turn (?:it |the volume |the sound |the music )?down|turn down the (?:volume|sound|music)|volume down|quieter|softer|lower the volume)", "down"),
         (r"mute(?: it| the sound| my mac)?", "mute"), (r"unmute(?: it| the sound| my mac)?", "unmute")]


def _hands(said: str, text: str) -> Command | None:
    digits = " ".join(_EXTRAS.sub(" ", re.sub(r"[^a-z0-9 ]", " ", text.lower().replace("’", "").replace("'", ""))).split())
    for pattern, action in _MUSIC:
        if re.fullmatch(pattern, said):
            return Command("music", {"action": action})
    for pattern, change in _LOUD:
        if re.fullmatch(pattern, said):
            return Command("volume", change)
    if m := re.search(r"\bvolume (?:to |at )?(\d{1,3})(?: ?percent)?$", digits):
        return Command("volume", min(100, int(m[1])))
    if m := re.fullmatch(r"(?:turn (on|off) (dark|light) mode|turn (dark|light) mode (on|off)|(?:switch to |go )?(dark|light) mode(?: (on|off))?)", said):
        dark = "dark" in said
        return Command("dark_mode", dark != ("off" in said.split()))
    if re.fullmatch(r"(?:undo|undo that|undo it|take that back|put it back)", said):
        return Command("undo_last")
    if re.search(r"\btimers?\b", said):
        if re.fullmatch(r"(?:cancel|stop|clear|turn off|delete)(?: the| my| all)?(?: my| the)? timers?", said):
            return Command("timer_off")
        if re.fullmatch(r"(?:how (?:much|long)(?: time)?(?: is| s)?(?: left)?(?: on)?(?: the| my)? timers?(?: left| got left)?|check(?: the| my)? timers?)", said):
            return Command("timer_left")
        if m := re.fullmatch(r"(?:set|start|make|give me|put on)?(?: me)?(?: a| an)?(?: new)?(?: (.+?))? ?timer(?: for)?(?: (.+?))?(?: (?:for|called|named) (.+))?", digits):
            return Command("timer", " ".join(filter(None, (m[1], m[2]))), m[3] or "")
    if m := re.fullmatch(r"remember(?: that)? (.{4,200})", said) or re.fullmatch(r"(?:make a note|note) that (.{4,200})", said):
        raw = re.sub(r"(?i)^.*?\b(?:remember(?: that)?|note that)\s+", "", text.strip()).rstrip(".!")
        return Command("remember", raw)
    if m := re.fullmatch(r"prune (?:the |my )?(.{2,80}?)(?: branch| timeline| note)?", said):
        return Command("prune", m[1])
    if m := re.fullmatch(r"(?:bring back|restore|unprune) (?:the |my )?(.{2,80}?)(?: branch| timeline| note)?", said):
        return Command("unprune", m[1])
    if m := re.fullmatch(r"forget(?: that| about)? (.{3,200})", said):
        return Command("forget", m[1])
    if re.search(r"\bevery\b", said):
        return Command("routine", text)
    if re.match(r"(?:remind me|set a reminder|add a reminder|make a reminder)\b", said):
        raw = re.sub(r"(?i)^.*?\b(?:remind me|reminder)\b\s*(?:to\b|that\b|about\b|for\b)?\s*", "", text.strip()).rstrip(".!?")
        return Command("remind", raw)
    if m := re.fullmatch(r"(?:quit|close|exit|kill) (?:the |my )?((?:[a-z0-9]+ ?){1,3}?)(?: app)?", digits):
        return Command("quit_app", m[1])
    if m := re.fullmatch(r"(?:open|pull up|bring up|go to|show me) (?:my )?((?:[a-z0-9]+ ?){1,3}?) (?:in|with|on|using|as|from) (?:my |the )?((?:[a-z0-9]+ ?){1,3}?) (?:chrome |google )?(?:account|profile)", digits):
        return Command("launch", m[1], m[2])
    if m := re.fullmatch(r"(?:open|launch|start|open up|pull up|bring up|go to|show me|switch to) (?:the |my |up )?((?:[a-z0-9]+ ?){1,3}?)(?: app| website)?", digits):
        return Command("launch", m[1])
    return None
