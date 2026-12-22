"""Checking an answer in code, the way it arrives from speech-to-text, and saying a question out loud.

Code only ever says an answer is right when it's clearly the same. Anything it isn't sure of goes to Claude.
"""
from __future__ import annotations

import re
import unicodedata

_UNITS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
          "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_SCALES = {"thousand": 1000, "million": 1_000_000, "billion": 1_000_000_000}
_HEARD = {"to": "two", "too": "two", "for": "four", "fore": "four", "won": "one", "ate": "eight"}  # how speech-to-text writes a number. Both sides get this, so it can't hurt
_MEASURES = {"liter": "l", "liters": "l", "litre": "l", "litres": "l", "gram": "g", "grams": "g", "mole": "mol", "moles": "mol", "mols": "mol", "meter": "m", "meters": "m", "metre": "m", "metres": "m",
             "second": "s", "seconds": "s", "kilogram": "kg", "kilograms": "kg", "kelvin": "k", "joule": "j", "joules": "j", "newton": "n", "newtons": "n", "milliliter": "ml", "milliliters": "ml",
             "centimeter": "cm", "centimeters": "cm", "kilometer": "km", "kilometers": "km", "percent": "%"}
_LETTERS = {"ay": "a", "bee": "b", "be": "b", "see": "c", "sea": "c", "dee": "d", "ee": "e", "gee": "g", "eye": "i", "jay": "j", "kay": "k", "el": "l", "em": "m", "en": "n", "oh": "o",
            "pee": "p", "cue": "q", "are": "r", "ess": "s", "tea": "t", "tee": "t", "you": "u", "vee": "v", "ex": "x", "why": "y", "zee": "z"}
_FILLER = re.compile(r"^(?:(?:um+|uh+|er+|hmm+|well|so|okay|ok|oh|like|maybe|i think|i believe|i guess|the answer is|the answer would be|that would be|that is|thats|it would be|it is|its|is it|they are|theyre)\s+)+")
_TAIL = re.compile(r"\s+(?:i think|i guess|right|maybe|i believe)$")


def _numbers(tokens: list[str]) -> list[str]:
    """“two hundred and five” becomes “205”. Words that don't add up stay apart, so “nineteen forty five” is “19 45”."""
    out: list[str] = []
    total = part = 0
    last = ""  # what kind of number word came before: "unit", "ten", "hundred", "scale"

    def done() -> None:
        nonlocal total, part, last
        if last:
            out.append(str(total + part))
        total, part, last = 0, 0, ""

    for i, w in enumerate(tokens):
        if w in _UNITS:
            if last == "unit" or (last == "ten" and _UNITS[w] > 9):
                done()
            part, last = part + _UNITS[w], "unit"
        elif w in _TENS:
            if last in ("unit", "ten"):
                done()
            part, last = part + _TENS[w], "ten"
        elif w == "hundred" and last in ("unit", "ten"):
            part, last = part * 100, "hundred"
        elif w in _SCALES and last:
            total, part, last = total + part * _SCALES[w], 0, "scale"
        elif w == "and" and last in ("hundred", "scale") and i + 1 < len(tokens) and (tokens[i + 1] in _UNITS or tokens[i + 1] in _TENS):
            continue
        else:
            done()
            out.append(w)
    done()
    return out


def normal(text: str) -> str:
    """What was meant, without the things speech-to-text and typing do differently."""
    t = str(text).replace("²", " squared ").replace("³", " cubed ").replace("−", "-")
    t = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c)).lower()
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)
    t = re.sub(r"\^\s*2\b", " squared ", t)
    t = re.sub(r"\^\s*3\b", " cubed ", t)
    t = t.replace("^", " to the ").replace("->", " gives ").replace("→", " gives ").replace("=", " equals ").replace("+", " plus ")
    t = re.sub(r"[×·*]", " times ", t).replace("÷", " over ").replace("%", " percent ")
    t = re.sub(r"(?<=[\w)])\s*/\s*(?=[\w(])", " over ", t)
    t = re.sub(r"\b(?:divided by|per)\b", " over ", t)
    t = re.sub(r"(?<![a-z])-\s*(?=\d)(?<!\d-)|\bnegative\b", " minus ", t)
    t = re.sub(r"\s-\s", " minus ", t)
    t = re.sub(r"['’]", "", t)
    t = re.sub(r"[^a-z0-9.]+|\.(?!\d)", " ", t)
    t = _TAIL.sub("", _FILLER.sub("", " ".join(t.split())))
    tokens = _numbers([_HEARD.get(w, w) for w in t.split()])
    joined = re.sub(r"(\d) point (\d[\d ]*)", lambda m: f"{m[1]}.{m[2].replace(' ', '')}", " ".join(tokens))
    tokens = [_MEASURES.get(w, w) for w in joined.split()]
    if len(tokens) > 1 and tokens[0] in ("a", "an", "the"):
        tokens = tokens[1:]
    return " ".join(tokens)


def _squash(text: str) -> str:
    return text.replace(" ", "")


def _slip(a: str, b: str) -> bool:
    """One letter off in a long word, not near the end, where “sulfate” and “sulfite” differ."""
    if min(len(a), len(b)) < 9 or abs(len(a) - len(b)) > 1 or any(c.isdigit() for c in a + b):
        return False
    head = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    tail = next((i for i, (x, y) in enumerate(zip(a[::-1], b[::-1])) if x != y), min(len(a), len(b)))
    return tail >= 4 and head + tail >= max(len(a), len(b)) - 1


def same(expected: str, said: str, accept: tuple[str, ...] | list[str] = ()) -> bool:
    heard = normal(said)
    if not heard:
        return False
    for right in (expected, *accept):
        want = normal(right)
        if not want:
            continue
        got = heard
        if "equals" in want.split():  # a formula: letters may be spelled out, and “times” is often left out
            keep = set(want.split())
            got = " ".join(w if w in keep else _LETTERS.get(w, w) for w in got.split() if w != "times")
            want = " ".join(w for w in want.split() if w != "times")
        a, b = _squash(want), _squash(got)
        if a == b or (min(len(a), len(b)) >= 5 and (a == b + "s" or b == a + "s")) or _slip(a, b):
            return True
    return False


_SPOKEN_LETTERS = {"a": 0, "ay": 0, "b": 1, "be": 1, "bee": 1, "c": 2, "see": 2, "sea": 2, "d": 3, "dee": 3, "e": 4}
_PLACES = {"first": 0, "second": 1, "third": 2, "fourth": 3, "fifth": 4, "last": -1}


def choice(choices: list[str], said: str) -> int | None:
    """Which choice they meant, by its words, its letter or its place. None if it isn't clear."""
    heard = normal(said)
    for i, c in enumerate(choices):
        if same(c, said):
            return i
    words = [w for w in re.sub(r"[^a-z ]", " ", said.lower()).split() if w not in ("option", "letter", "answer", "choice", "the", "is", "its", "it", "i", "think", "um", "uh", "one", "number")]
    if len(words) == 1:
        if (i := _SPOKEN_LETTERS.get(words[0], 99)) < len(choices):
            return i
        if words[0] in _PLACES and _PLACES[words[0]] < len(choices):
            return _PLACES[words[0]] % len(choices)
    inside = [i for i, c in enumerate(choices) if len(_squash(normal(c))) >= 4 and f" {normal(c)} " in f" {heard} "]
    return inside[0] if len(inside) == 1 else None


def spoken(text: str) -> str:
    """The same words with nothing a voice would trip on."""
    t = str(text).replace("²", " squared").replace("³", " cubed")
    t = "".join(unicodedata.normalize("NFKD", c) if c in "₀₁₂₃₄₅₆₇₈₉" else c for c in t)
    t = re.sub(r"\^\s*2\b", " squared", t)
    t = re.sub(r"\^\s*3\b", " cubed", t)
    t = re.sub(r"_{2,}", " blank ", t)
    for sign, word in (("^", " to the "), ("->", " gives "), ("→", " gives "), ("⇌", " is in balance with "), ("=", " equals "), ("+", " plus "), ("×", " times "), ("*", " times "), ("÷", " divided by "),
                       ("%", " percent"), ("°", " degrees "), ("≥", " is at least "), ("≤", " is at most "), ("<", " is less than "), (">", " is more than "), ("−", " minus "), ("—", ", "), ("–", " to ")):
        t = t.replace(sign, word)
    t = re.sub(r"(?<=\d)\s*-\s*(?=\d)|\s-\s", " minus ", t)
    t = re.sub(r"(?<=\w)\s*/\s*(?=\w)", " over ", t)
    t = re.sub(r"[`#_\[\]{}|()¿¡•\"“”]", " ", t)
    return re.sub(r"\s+([,.?!])", r"\1", " ".join(t.split()))


def ended(line: str) -> str:
    line = line.strip()
    return line if not line or line[-1] in ".?!" else f"{line}."
