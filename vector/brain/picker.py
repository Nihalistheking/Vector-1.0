"""Decides how hard a question is. It takes no time, because it never asks a model.

Really easy things go to a free model, or Qwen4 if it's awake. Everything else goes to Claude, always a step above what the job
needs: a simple question gets medium effort, a harder one gets high, and a big job gets max.
"""
from __future__ import annotations

import re

EASY, SOME, MORE, MOST = "easy", "some", "more", "most"          # what a job needs
EFFORT = {SOME: "medium", MORE: "high", MOST: "max"}              # what it gets

_NUMBER = r"(?:\d[\d,.]*|zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|a hundred|half)"
_SUM = rf"{_NUMBER}\s*%?(?:\s*(?:percent|per cent))?(?:\s*(?:\+|-|x|\*|/|plus|minus|times|over|divided by|multiplied by|of|squared|cubed)\s*(?:{_NUMBER})?\s*%?)*"
_UNIT = r"(?:inch(?:es)?|feet|foot|yards?|miles?|centi ?met(?:er|re)s?|cm|met(?:er|re)s?|kilomet(?:er|re)s?|km|ounces?|pounds?|grams?|kilos?|kilograms?|cups?|teaspoons?|tablespoons?|lit(?:er|re)s?|gallons?|seconds?|minutes?|hours?|days?|weeks?|months?|years?|celsius|fahrenheit)"
_EASY = [re.compile(p) for p in (
    r"(?:hi|hello|hey|yo|good (?:morning|afternoon|evening|night)|goodnight|bye|goodbye|see you)(?: there| vector| again| buddy)*",
    r"(?:thanks|thank you|cheers|nice|great|cool|awesome|perfect|ok|okay|got it|sounds good|well done|good job)(?: so much| a lot| vector| that s all| then)*",
    r"(?:how are you|how s it going|what s up|you there|are you there|are you awake|can you hear me|testing|test)(?: today| doing| vector| \w+)?",
    r"(?:what s your name|who are you|what are you|what can you do|who made you)",
    r"(?:what|which) (?:time|day|date|month|year) is it(?: today| now| right now)?|what s (?:the )?(?:time|date|day)(?: today| now| right now)?|what is (?:the )?(?:time|date)|what s today s date",
    rf"(?:(?:what s|what is|whats|calculate|work out|how much is|tell me) )?{_SUM}",
    rf"how many {_UNIT} (?:are )?(?:there )?in (?:a|an|{_NUMBER}) {_UNIT}|(?:convert |what s |what is )?{_NUMBER} {_UNIT} (?:in|to|into) {_UNIT}",
    r"(?:flip|toss) a coin|roll (?:a|the) (?:die|dice)|(?:pick|choose|give me) a (?:random )?number(?: between .{3,30})?",
    r"(?:how do (?:you|i) spell|spell) [a-z]+",
    r"(?:say|repeat) that(?: again)?|what did you (?:just )?say|repeat(?: yourself)?|come again",
    r"tell me (?:a|another) (?:joke|riddle|fun fact)|(?:another one|one more)",
    r"what s the capital (?:city )?of [a-z ]{3,30}|what is the capital (?:city )?of [a-z ]{3,30}")]
_MOST = re.compile(r"\b(research|investigate|dissertation|prove|proof|derive|debug|refactor|architect|in depth|in detail|thorough(?:ly)?|study guide|"
                   r"essay|research paper|lab report|business plan|lesson|curriculum|practice (?:test|exam|problems)|"
                   r"write (?:me )?(?:a|an|the|some) (?:program|app|script|function|class|story|speech|article|report|paper|website|game)|"
                   r"build (?:me )?(?:a|an|the)|whole|entire|every (?:single )?(?:step|chapter)|think (?:hard|harder|deeply|carefully)|take your time)\b")
_MORE = re.compile(r"\b(why|how (?:do|does|did|would|could|can|come|should)|explain|compare|difference|versus|vs|solve|equation|integral|derivative|"
                   r"calculate|balance|write|draft|rewrite|summari[sz]e|outline|review|check|fix|improve|edit|analy[sz]e|evaluate|pros and cons|"
                   r"should i|quiz me|translate|plan|code|python|java|function|help me)\b")
_HERE = re.compile(r"\b(?:use|ask|with) (?:qwen|quen|the local (?:one|brain|model))\b|\b(?:stay|keep (?:it|this)|do (?:it|this)) (?:on (?:my|this) mac|local|offline)\b")


def plain(text: str) -> str:
    text = re.sub(r"[’']", " ", text.lower())
    text = re.sub(r"\b(?:hey |ok |okay )?vector\b[,.!]?", " ", text)
    return " ".join(re.sub(r"[^\w\s%+*/.,-]", " ", text).replace(", ", " ").strip(" .,").split())


def stays(text: str) -> bool:
    """Whether you asked for it to stay on this Mac."""
    return bool(_HERE.search(plain(text)))


def need(text: str) -> str:
    """How much thinking a question needs."""
    said = plain(text)
    words = len(said.split())
    if not said or _HERE.search(said) or any(p.fullmatch(said) for p in _EASY):
        return EASY
    if _MOST.search(said) or words > 70:
        return MOST
    if _MORE.search(said) or words > 24:
        return MORE
    return SOME
