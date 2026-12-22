"""Finds notes by what they say. It knows short forms ("chem"), endings ("tuned", "tuning") and words that mean the same."""
from __future__ import annotations

import math
import re
import unicodedata
from bisect import bisect_left
from collections import Counter, defaultdict
from collections.abc import Iterable

_STOP = set("next last left best good great really thing things a an and are as at be been but by can could did do does for from get got had has have he her him his how i if in into is it its just know let me my of on or our out she so some tell than that the their them then there these they this to up us was we were what when where which who why will with would you your about any more much many really please hey vector think remember thing things going like want need should".split())
_SAME = {w: group.split()[0] for group in (
    "grandma grandmother nana granny", "grandpa grandfather", "mom mother mum", "dad father", "robot bot", "essay paper composition", "test exam quiz midterm final", "homework hw assignment worksheet",
    "professor prof", "picture photo pic image", "movie film", "college university uni", "bike bicycle", "phone cell iphone", "teacher instructor", "friend buddy pal", "birthday bday", "competition contest tournament meet qualifier scrimmage championship",
    "math maths", "drift swerve", "music guitar piano song band trumpet violin drums", "code program script software", "internship intern", "trip vacation travel", "car drive driving", "food recipe cook bake", "promise owe", "study revise review", "hard difficult tough struggle", "due deadline", "plan schedule agenda", "sport game match") for w in group.split()}


def stem(word: str) -> str:
    for end, least in (("ations", 5), ("ation", 5), ("ings", 4), ("ing", 4), ("ies", 3), ("edly", 4), ("ed", 4), ("es", 4), ("s", 3), ("ly", 4)):
        if word.endswith(end) and len(word) - len(end) >= least and not word.endswith("ss"):
            word = word[:-len(end)] + ("y" if end == "ies" else "")
            break
    return word[:-1] if len(word) > 4 and word[-1] == word[-2] and word[-1] not in "aeiouls" else word.rstrip("e") if len(word) > 4 else word


def _plain(text: str) -> str:
    """Small letters without accents, so “José” and “jose” are the same."""
    text = text.lower()
    return text if text.isascii() else "".join(c for c in unicodedata.normalize("NFKD", text) if unicodedata.category(c) != "Mn")


def words(text: str) -> list[str]:
    found = [w for w in re.findall(r"[^\W_]+", re.sub(r"['’]s?\b", "", _plain(text))) if w not in _STOP]
    return [stem(_SAME.get(w, _SAME.get(stem(w), w))) for w in found]


_WHEN = set(words("monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september october november december "
                  "spring summer autumn fall winter morning afternoon evening night noon midnight today tonight tomorrow yesterday weekend"))
_NOT = re.compile(r"\b(?:not|never|no longer|without|stopped|quit|dropped|cancell?ed|instead|refus\w+|against|except)\b|n['’]t\b", re.I)
_NUMBER = re.compile(r"\d+(?:[:.,/]\d+)*(?:\s?[ap]\.?m\b)?")


def alike(new: str, old: str, least: float = .9) -> bool:
    """Whether a fact adds nothing to one that's already known. A different day, number or name, or a “not”, makes it news, however alike the rest is."""
    a, b = set(words(new)), set(words(old))
    if not a or not b:
        return new.strip().lower() == old.strip().lower()
    if bool(_NOT.search(new)) != bool(_NOT.search(old)) or set(_NUMBER.findall(new.lower())) - set(_NUMBER.findall(old.lower())):
        return False
    if a <= b:
        return True
    if len(a & b) < least * max(len(a), len(b)):
        return False
    names = {w for said in re.findall(r"\b[A-Z][\w’'-]*", new) for w in words(said)}
    return not (a - b) & (_WHEN | names)


class Finder:
    """A small search engine over your notes, kept in memory. Names count most, then what a note's about, then its facts."""
    def __init__(self) -> None:
        self._where: dict[str, dict[str, float]] = defaultdict(dict)  # word: {note: weight}
        self._has: dict[str, set[str]] = {}
        self._size: dict[str, float] = {}
        self._sorted: list[str] | None = None

    def put(self, id: str, fields: Iterable[tuple[str, float]]) -> None:
        self.drop(id)
        count: Counter = Counter()
        for text, weight in fields:
            for w in words(text):
                count[w] += weight
        for w, n in count.items():
            self._where[w][id] = n
        self._has[id], self._size[id], self._sorted = set(count), sum(count.values()), None

    def drop(self, id: str) -> None:
        for w in self._has.pop(id, ()):
            self._where[w].pop(id, None)
            if not self._where[w]:
                del self._where[w]
        self._size.pop(id, None)
        self._sorted = None

    def _forms(self, word: str) -> list[tuple[str, float]]:
        """The word itself, and longer words it's short for."""
        forms = [(word, 1.0)] if word in self._where else []
        if len(word) >= 3:
            if self._sorted is None:
                self._sorted = sorted(self._where)
            i = bisect_left(self._sorted, word)
            while i < len(self._sorted) and self._sorted[i].startswith(word) and len(forms) < 12:
                if self._sorted[i] != word:
                    forms.append((self._sorted[i], .8 if len(word) >= 4 else .5))
                i += 1
        return forms

    def search(self, text: str, most: int = 12, strict: bool = False) -> list[tuple[str, float]]:
        """(note, how well it fits from 0 to 10), best first. About 3.5 and up means it's really about this.

        `strict` is for a question that may have nothing to do with you: one word in common isn't enough, unless it's in the note's name."""
        if not self._size:
            return []
        asked, total, usual = list(dict.fromkeys(words(text))), len(self._size), sum(self._size.values()) / len(self._size)
        score: dict[str, float] = defaultdict(float)
        hits: dict[str, int] = defaultdict(int)
        named: set[str] = set()
        cover: dict[str, float] = defaultdict(float)  # how much of what you asked it has, with rare words counting more
        whole = 0.0
        for w in asked:
            best: dict[str, float] = {}
            weight = max((math.log(1 + (total - len(self._where[f]) + .5) / (len(self._where[f]) + .5)) * worth for f, worth in self._forms(w)), default=math.log(1 + total) * .8)
            whole += weight
            for form, worth in self._forms(w):
                have = self._where[form]
                rare = math.log(1 + (total - len(have) + .5) / (len(have) + .5))
                for id, n in have.items():
                    best[id] = max(best.get(id, 0), worth * rare * n * 2.2 / (n + 1.2 * (.5 + .5 * self._size[id] / usual)))
            for id, s in best.items():
                score[id] += s
                hits[id] += 1
                if any(self._where[f].get(id, 0) >= 4 for f, _ in self._forms(w)):
                    named.add(id)
                cover[id] += weight
        for id in score:
            score[id] *= .55 + .45 * hits[id] / max(1, len(asked))  # a note that has every word beats one that repeats a single word
        fit = {id: 10 * c / whole for id, c in cover.items()}
        for id in named:
            fit[id] = max(fit[id], min(3.6, fit[id] * 1.5))  # its name came up, which says more than a word somewhere inside it
        return [(id, fit[id]) for id, _ in sorted(score.items(), key=lambda x: -x[1])[:most] if not strict or hits[id] > 1 or id in named]
