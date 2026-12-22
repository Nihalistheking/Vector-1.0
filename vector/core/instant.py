"""Answers that need no AI at all: sums, times, dates, conversions, coins and dice. They start almost at once."""
from __future__ import annotations

import ast
import operator
import random
import re
from datetime import datetime, timedelta

_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
_WORDS = {**{w: i for i, w in enumerate(_ONES)}, **_TENS}
_BIG = {"hundred": 100, "thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000}
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.USub: operator.neg}
_UNITS = {  # name: (kind, size, how to say it)
    "length": {"millimeter mm": .001, "centimeter cm": .01, "inch in inches": .0254, "foot ft feet": .3048, "yard yd": .9144, "meter m metre": 1, "kilometer km kilometre": 1000, "mile mi": 1609.344},
    "weight": {"milligram mg": .001, "gram g": 1, "ounce oz": 28.349523125, "pound lb lbs": 453.59237, "kilogram kg kilo": 1000, "ton": 907184.74},
    "volume": {"milliliter ml": .001, "teaspoon tsp": .00492892, "tablespoon tbsp": .0147868, "cup": .2365882365, "pint": .473176473, "quart": .946352946, "liter l litre": 1, "gallon gal": 3.785411784},
    "time": {"second sec": 1, "minute min": 60, "hour hr": 3600, "day": 86400, "week": 604800, "year": 31536000}}
_KNOWN = {name: (kind, size, names.split()[0]) for kind, units in _UNITS.items() for names, size in units.items()
          for first in names.split() for name in (first, first + "s", first + "es")}


def answer(text: str, now: datetime | None = None) -> str | None:
    """The answer, or None if this needs a brain. Only matches when the whole sentence is a simple question."""
    now = now or datetime.now()
    said = re.sub(r"\b(?:hey |ok |okay )?vector\b", " ", text.lower().replace("’", "'"))
    said = re.sub(r"(?<=\d),(?=\d{3})", "", said)
    said = " ".join(re.sub(r"[?!,;]|\.(?!\d)|\bplease\b", " ", said).split())
    said = re.sub(r"^(?:can you |could you )?(?:tell me |calculate |work out |convert |what's |whats |what is |how much is )+", "", said)
    return _clock(said, now) or _chance(said) or _convert(said) or _sum(said)


def _clock(said: str, now: datetime) -> str | None:
    if re.fullmatch(r"(?:what |the )?(?:current )?time(?: is it)?(?: right)?(?: now)?|what time it is", said):
        return f"It's {now:%-I:%M %p}."
    day = {"": 0, "today": 0, "tomorrow": 1, "yesterday": -1}
    if m := re.fullmatch(r"(?:what |the )?(?:today's |tomorrow's )?(?:day|date|day of the week)(?: is it| is| was)?(?: (today|tomorrow|yesterday))?", said):
        shift = 1 if "tomorrow's" in said else day[m[1] or ""]
        when = now + timedelta(days=shift)
        name = {0: "It's", 1: "Tomorrow is", -1: "Yesterday was"}[shift]
        return f"{name} {when:%A, %B} {when.day}{_nth(when.day)}."
    return None


def _nth(n: int) -> str:
    return "th" if 10 < n % 100 < 14 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


def _chance(said: str) -> str | None:
    if re.fullmatch(r"(?:flip|toss) a coin|heads or tails", said):
        return random.choice(("Heads.", "Tails."))
    if re.fullmatch(r"roll (?:a|the) (?:die|dice)", said):
        return f"{random.randint(1, 6)}."
    if m := re.fullmatch(r"(?:pick|choose|give me) a (?:random )?number between (.+?) (?:and|to) (.+)", said):
        low, high = _number(m[1].split()), _number(m[2].split())
        if low is not None and high is not None and low < high:
            return f"{random.randint(int(low), int(high))}."
    return None


def _convert(said: str) -> str | None:
    if m := re.fullmatch(r"how many ([a-z]+) (?:are )?(?:there )?in (?:a |an )?(.*?) ?([a-z]+)", said):
        target, amount, source = m.groups()
        amount = amount or "one"
    elif m := re.fullmatch(r"(.+?) (?:degrees )?([a-z]+) (?:in|to|into) (?:degrees )?([a-z]+)", said):
        amount, source, target = m.groups()
    else:
        return None
    n = _number(amount.split())
    if n is None:
        return None
    if {source, target} == {"celsius", "fahrenheit"}:
        value = n * 9 / 5 + 32 if source == "celsius" else (n - 32) * 5 / 9
        return f"That's {_say(value)} degrees {target.capitalize()}."
    a, b = _KNOWN.get(source), _KNOWN.get(target)
    if not a or not b or a[0] != b[0]:
        return None
    value = n * a[1] / b[1]
    one = _say(value) == "1"
    return f"That's {_say(value)} {b[2] if one else {'foot': 'feet', 'inch': 'inches'}.get(b[2], b[2] + 's')}."


def _number(words: list[str]) -> float | None:
    """Reads "1,200", "3.5" or "two hundred and five"."""
    if len(words) == 1 and re.fullmatch(r"-?\d+(?:\.\d+)?", words[0]):
        return float(words[0])
    total = group = 0.0
    seen = False
    for word in (w for part in words for w in part.split("-")):
        if word in ("and", "a", "an"):
            continue
        if re.fullmatch(r"\d+(?:\.\d+)?", word):
            group += float(word)
        elif word in _WORDS:
            group += _WORDS[word]
        elif word in _BIG:
            if word == "hundred":
                group = (group or 1) * 100
            else:
                total, group = total + (group or 1) * _BIG[word], 0
        else:
            return None
        seen = True
    return total + group if seen else None


def _sum(said: str) -> str | None:
    said = re.sub(r"\b(?:the )?square root of ", "root ", said)
    for words, sign in ((r"(?:percent|per cent|%)\s+of", " /100* "), (r"divided by|over", " / "), (r"multiplied by|times|\bx\b", " * "),
                        (r"plus", " + "), (r"minus", " - "), (r"half of", "0.5 *"), (r"squared", " **2"), (r"cubed", " **3")):
        said = re.sub(words, sign, said)
    parts = [p.strip() for p in re.split(r"(/100\*|\*\*[23]|[-+*/]|root)", said)]
    if len(parts) < 2:
        return None
    built = []
    for p in parts:
        if not p:
            continue
        if re.fullmatch(r"/100\*|\*\*[23]|[-+*/]", p):
            built.append(p)
        elif p == "root":
            built.append("root")
        else:
            n = _number(p.split())
            if n is None:
                return None
            built.append(f"({n!r}**0.5)" if built and built[-1] == "root" else repr(n))
            if len(built) > 1 and built[-2] == "root":
                del built[-2]
    if len(built) < 2 and not any("**" in p for p in built):
        return None
    try:
        value = _work(ast.parse("".join(built), mode="eval").body)
    except ZeroDivisionError:
        return "You can't divide by zero."
    except (SyntaxError, ValueError, OverflowError):
        return None
    return f"That's {_say(value)}."


def _work(node) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow) and isinstance(node.right, ast.Constant) and node.right.value in (2, 3, .5):
        return _work(node.left) ** node.right.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_work(node.left), _work(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_work(node.operand))
    raise ValueError("not a simple sum")


def _say(value: float) -> str:
    if abs(value - round(value)) < 1e-9 and abs(value) < 1e15:
        return f"{round(value):,}"
    places = 2 if abs(value) >= 1 else 4
    short = f"{value:,.{places}f}".rstrip("0").rstrip(".")
    return short if abs(float(short.replace(",", "")) - value) < 1e-9 else f"about {short}"
