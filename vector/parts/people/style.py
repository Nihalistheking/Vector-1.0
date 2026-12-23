"""How you write, measured from your own writing, so a draft can sound like you.

Everything here is counting, with no AI in it. Give it samples as plain dictionaries:

    {"kind": "essay" | "post" | "email" | "text", "text": "...", "when": "2026-11-03", "title": "", "to": ""}

`kind` "essay" and "post" (a discussion post) teach the school style. Only your own words belong in `text`, not a teacher's
comments or the other half of a chat. `to` is optional, and helps it spot your earlier emails to professors.
This makes writing sound like you by using your real habits. It never checks or changes writing to get past an AI detector.
"""
from __future__ import annotations

import hashlib
import re
import statistics
from collections import Counter, defaultdict
from datetime import date, datetime

from ...mind.taste import never, never_named, not_for_others

KINDS = {"school": "School", "email": "Email", "texts": "Texts"}
KIND_OF = {"essay": "school", "school": "school", "post": "school", "discussion": "school", "email": "email", "mail": "email", "text": "texts", "texts": "texts"}
OLDEST = 731      # days. Anything older doesn't sound like you anymore
HALF = 240        # days until a sample counts half as much
ENOUGH = {"school": 250, "email": 120, "texts": 80}  # words before it can say what you never do

# Phrases that sound like a machine wrote them. Any you really use yourself are taken off the list for you
MACHINE = ("i hope this email finds you well", "i hope this message finds you well", "i am writing to express", "keen interest", "delve", "tapestry", "testament to", "in today's fast-paced world", "in today's world",
           "it's important to note", "it is important to note", "it's worth noting", "it is worth noting", "navigate the complexities", "navigating the complexities", "ever-evolving", "ever-changing landscape", "plays a crucial role",
           "plays a vital role", "plays a pivotal role", "moreover", "furthermore", "in conclusion", "multifaceted", "leverage", "utilize", "seamless", "seamlessly", "unwavering", "underscores", "resonates with me", "deeply resonated",
           "shed light on", "sheds light on", "a myriad of", "a plethora of", "foster a sense of", "at the forefront of", "cutting-edge", "groundbreaking", "game-changer", "embark on", "treasure trove", "beacon of",
           "rich history", "invaluable", "i am particularly drawn to", "aligns perfectly with", "aligns closely with", "aligns with my", "profound impact", "it's not just", "not only that, but", "certainly!", "absolutely!", "great question", "as an ai", "let me know if you have any questions or concerns",
           "please don't hesitate to", "do not hesitate to", "i would be thrilled", "i am eager to", "passionate about", "in the realm of", "when it comes to", "at the end of the day", "the intricate", "intricacies", "nestled", "vibrant", "bustling")

JOINERS = ("however", "therefore", "although", "though", "because", "since", "while", "also", "so", "but", "and then", "plus", "for example", "for instance", "in addition", "additionally", "moreover", "furthermore", "thus", "hence",
           "consequently", "instead", "even though", "on the other hand", "as a result", "in fact", "overall", "ultimately", "similarly", "meanwhile", "yet", "still", "besides", "anyway")
FLAVOR = ("really", "very", "actually", "honestly", "basically", "literally", "definitely", "probably", "pretty", "just", "kind of", "sort of", "maybe", "totally", "super", "quite", "especially", "simply", "clearly", "truly", "extremely",
          "somewhat", "perhaps", "i think", "i feel like", "i believe", "a lot", "lots of", "stuff", "things", "amazing", "awesome", "cool", "great", "interesting", "important", "significant", "crucial", "essentially", "obviously", "for sure", "no worries",
          "lol", "lmao", "haha", "bro", "bruh", "ngl", "tbh", "idk", "rn", "u", "ur", "omg", "yeah", "yea", "yep", "ok", "okay", "gonna", "wanna", "kinda", "tmrw", "pls", "plz", "ty", "thx", "np", "btw", "fr", "bet", "wyd", "hbu", "imo")
FANCY = ("however", "therefore", "really", "very", "although", "honestly", "stuff", "also", "for example", "in conclusion", "overall", "ultimately", "additionally", "thus", "furthermore", "moreover", "crucial", "hence", "consequently", "nevertheless", "whilst", "utilize", "plethora", "myriad")
FANCY_TEXT = ("lol", "lmao", "haha", "bro", "u", "ur", "idk", "tbh", "ngl", "rn", "omg", "fr", "pls", "thx", "gonna", "wanna", "kinda")
PLAIN = set("""a about after again all am an and any are as at be been before being but by can could did do does doing down during each even few for from further get gets getting go goes going good got had has have having he her here hers him his how i if in into is it
its just like made make makes many may me might more most much must my new no not now of off on once one only or other our out over own people s same say says see she should show shows so some such t take than that the their them then there these they thing think this
those through time to too two under until up us use used very want was way we well were what when where which who why will with work would year years you your yours first last also back because around still three day today week right know let need every while between both don
doesn didn isn wasn aren won ll ve re d m im its thanks thank hi hello hey dear mr mrs ms dr professor best sincerely regards class school essay""".split())

_GREETING = re.compile(r"^(?P<open>good (?:morning|afternoon|evening)|dear|hello|hi there|hi|hey there|hey|greetings|yo)\b[ ,]*(?P<who>[^,!.:\n—-]{0,40})(?P<mark>[,!.:—-]*)\s*$", re.I)
_SIGNOFF = re.compile(r"^(?:best(?: regards| wishes)?|sincerely|thanks(?: again| so much| a lot| in advance)?|thank you(?: so much| again| for your (?:time|help|consideration)[^.!\n]{0,40})?|many thanks|regards|kind regards|warm regards|respectfully|yours(?: truly)?|cheers|take care|talk soon|see you(?: \w+){0,2}|all the best)[,.!]*$", re.I)
_QUOTED = re.compile(r"^\s*(?:on .{6,120} wrote:|-{2,} ?(?:original|forwarded) message.*|from: .+|sent from my .+|_{8,})\s*$", re.I | re.M)
_EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\u2764](?:\ufe0f)?")
_PERSONAL = re.compile(r"[\w.+-]+@[\w-]+\.\w+|(?<!\d)(?:\+?\d[\s().-]?){9,}\d|https?://\S+|\b\d{1,5} \w+(?: \w+)? (?:street|st|avenue|ave|road|rd|drive|dr|lane|ln|court|ct|blvd)\b", re.I)
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
_SHORTENED = re.compile(r"\b\w+(?:n['’]t|['’](?:m|re|ve|ll|d))\b|\b(?:it|that|there|what|who|he|she|let|here)['’]s\b", re.I)
_LONG_WAY = re.compile(r"\b(?:do not|does not|did not|is not|are not|was not|were not|can ?not|could not|would not|should not|will not|have not|has not|i am|i have|i will|it is|that is|there is|you are|we are|they are)\b", re.I)
_ABBREVIATION = re.compile(r"\b(?:mr|mrs|ms|dr|prof|st|vs|etc|e\.g|i\.e|p|pp|no|fig|al)\.$", re.I)


def words(text: str) -> list[str]:
    return [w.lower().replace("’", "'") for w in _WORD.findall(text)]


def sentences(text: str) -> list[str]:
    """Split where a sentence ends or a line does, but not after "Mr."."""
    out: list[str] = []
    for line in text.splitlines():
        held = ""
        for part in re.split(r"(?<=[.!?…])[\"”')\]]*\s+", line.strip()):
            held = f"{held} {part}".strip()
            if held and not _ABBREVIATION.search(held):
                out.append(held)
                held = ""
        if held:
            out.append(held)
    return [s for s in out if _WORD.search(s)]


def day_of(when) -> date | None:
    if isinstance(when, datetime):
        return when.date()
    if isinstance(when, date):
        return when
    try:
        return date.fromisoformat(str(when)[:10])
    except ValueError:
        return None


def own_words(text: str) -> str:
    """An email without the one it answers."""
    if m := _QUOTED.search(text):
        text = text[:m.start()] if m.start() > 20 else text
    return "\n".join(line.rstrip() for line in text.splitlines() if not line.lstrip().startswith(">")).strip()


def parts_of_email(text: str) -> tuple[re.Match | None, list[str], list[str]]:
    """(the greeting, the lines in the middle, the sign-off and name)."""
    lines = [x.strip() for x in text.splitlines()]
    while lines and not lines[0]:
        lines.pop(0)
    hello = _GREETING.match(lines[0]) if lines else None
    if hello:
        lines = lines[1:]
    for i in range(len(lines) - 1, max(-1, len(lines) - 7), -1):
        if _SIGNOFF.match(lines[i]):
            return hello, lines[:i], [x for x in lines[i:] if x]
    return hello, lines, []


def to_professor(sample: dict) -> bool:
    to, hello = str(sample.get("to") or ""), sample["text"][:60]
    return bool(re.search(r"\b(?:professor|prof\.?)\b", f"{to} {hello}", re.I) or (re.search(r"\bdr\.? [A-Z]", hello) and re.search(r"\.edu\b|\b(?:lab|research|intern\w*)\b", f"{to} {sample['text']}", re.I))) and sample["kind"] == "email"


def sort_out(samples: list[dict], today: date) -> dict[str, list[dict]]:
    """The usable samples for each style, newest first, each with how much it counts."""
    kept, seen = defaultdict(list), set()
    for s in samples:
        kind, when = KIND_OF.get(str(s.get("kind", "")).lower()), day_of(s.get("when"))
        text = str(s.get("text") or "").replace("\r\n", "\n").strip()
        text = own_words(text) if kind == "email" else text
        if not kind or not when or not _WORD.search(text):
            continue
        age, mark = max(0, (today - when).days), hashlib.sha1(" ".join(words(text)).encode()).hexdigest()[:12]
        if age > OLDEST or (kind != "texts" and mark in seen):
            continue
        seen.add(mark)
        kept[kind].append({"id": mark, "kind": kind, "text": text, "when": when.isoformat(), "title": str(s.get("title") or "")[:80], "to": str(s.get("to") or "")[:80], "weight": .5 ** (age / HALF)})
    return {k: sorted(v, key=lambda x: x["when"], reverse=True) for k, v in kept.items()}


def _middle(sample: dict) -> str:
    return "\n".join(parts_of_email(sample["text"])[1]) if sample["kind"] == "email" else sample["text"]


def _spread(pairs: list[tuple[float, float]]) -> tuple[float, float]:
    """The weighted average and how far things usually are from it."""
    total = sum(w for _, w in pairs) or 1
    mean = sum(v * w for v, w in pairs) / total
    return mean, (sum(w * (v - mean) ** 2 for v, w in pairs) / total) ** .5


def _has(phrase: str, low: str) -> int:
    return len(re.findall(rf"(?<![\w']){re.escape(phrase)}(?![\w'])", low))


def measure(samples: list[dict], kind: str) -> dict:
    """What makes these theirs, as numbers and lists. `samples` is one list from sort_out()."""
    if not samples:
        return {}
    lengths, openings, joins, flavor, marks = [], Counter(), Counter(), Counter(), Counter()
    in_how_many, count, plain_count, n_sentences, n_words, whole = defaultdict(set), Counter(), Counter(), 0.0, 0.0, 0
    lower_start = small_i = big_i = short_forms = long_forms = no_stop = lines = 0.0
    greetings, names, signoffs, signed, emoji, with_emoji, per_message = Counter(), Counter(), Counter(), Counter(), Counter(), 0.0, []
    for s in samples:
        w, text = s["weight"], _middle(s).replace("’", "'")
        low, said, found = text.lower(), words(text), sentences(text)
        whole += len(said)
        n_words += w * len(said)
        per_message.append((len(said), w))
        for one in found:
            its = words(one)
            n_sentences += w
            lengths.append((len(its), w))
            if len(its) > 2:
                openings[its[0]] += w
            first = re.search(r"[^\W\d_]", one)
            lower_start += w * bool(first and first.group().islower())
        for name, pattern in (("comma", ","), ("exclamation", "!"), ("question", r"\?"), ("semicolon", ";"), ("dash", r"—|\s–\s|\s--?\s"), ("colon", r":(?![/\d)(])"), ("brackets", r"\("), ("dots", r"\.\.\.|…")):
            marks[name] += w * len(re.findall(pattern, text))
        for j in JOINERS:
            joins[j] += w * _has(j, low)
        for f in FLAVOR:
            if n := _has(f, low):
                flavor[f] += w * n
        for word in set(said):
            in_how_many[word].add(s["id"])
        for word in said:
            count[word] += w
            plain_count[word] += 1
        small_i += w * len(re.findall(r"(?<![\w'])i(?=[ ,.!?']|$)", text))
        big_i += w * len(re.findall(r"(?<![\w'])I(?=[ ,.!?']|$)", text))
        short_forms += w * len(_SHORTENED.findall(text))
        long_forms += w * len(_LONG_WAY.findall(text))
        ends = [x for x in text.splitlines() if x.strip()]
        lines += w * len(ends)
        no_stop += w * sum(x.rstrip()[-1] not in ".!?…:,;)\"”" for x in ends)
        found_emoji = _EMOJI.findall(s["text"])
        with_emoji += w * bool(found_emoji)
        for e in found_emoji:
            emoji[e] += w
        if kind == "email":
            hello, _, bye = parts_of_email(s["text"])
            if hello:
                greetings[hello["open"].capitalize() + (" [name]" if hello["who"].strip() else "") + (hello["mark"] or "")] += w
            if bye:
                signoffs[bye[0]] += w
                if len(bye) > 1 and len(bye[1].split()) <= 4 and not never(bye[1]):
                    signed[bye[1]] += w
    total, per = sum(s["weight"] for s in samples), max(n_sentences, .001)
    mean, spread = _spread(lengths) if lengths else (0, 0)
    weight = sum(w for _, w in lengths) or 1
    enough = whole >= ENOUGH[kind]
    # A favorite is a word that turns up in several different pieces, so the topic of one essay doesn't count
    least = max(2, round(len(samples) * .3))
    repeated = [w for w, _ in count.most_common(400) if w not in PLAIN and w not in FLAVOR and w not in JOINERS and "'" not in w and len(w) > 3 and len(in_how_many[w]) >= least and not never_named(w)]
    favorites = [w for w, n in flavor.most_common() if n / max(n_words, 1) * 1000 >= 1.5 and sum(plain_count[p] for p in w.split()) >= 2][:8]
    top_openings = [(w, round(n / per, 2)) for w, n in openings.most_common(6) if n / per >= .06]
    said_all = " ".join(_middle(s).lower().replace("’", "'") for s in samples)
    return {
        "samples": len(samples), "words": whole, "newest": samples[0]["when"], "oldest": samples[-1]["when"], "enough": enough,
        "sentence": round(mean, 1), "spread": round(spread, 1), "short": round(sum(w for n, w in lengths if n <= 7) / weight, 2), "long": round(sum(w for n, w in lengths if n >= 25) / weight, 2),
        "openings": top_openings, "joins": [j for j, n in joins.most_common(8) if n / max(n_words, 1) * 1000 >= .8],
        "favorites": list(dict.fromkeys(favorites + ([] if kind == "texts" else repeated[:5]))),
        "never": [x for x in (FANCY_TEXT if kind == "texts" else FANCY) if enough and not _has(x, said_all)],
        "marks": {k: round(v / per, 2) for k, v in marks.items()}, "shortened": round(short_forms / (short_forms + long_forms), 2) if short_forms + long_forms else None,
        "lowercase": round(lower_start / per, 2), "small_i": round(small_i / (small_i + big_i), 2) if small_i + big_i else 0, "no_stop": round(no_stop / max(lines, .001), 2),
        "length": round(statistics.median(n for n, _ in per_message)), "emoji": round(with_emoji / total, 2), "emojis": [e for e, _ in emoji.most_common(5)],
        "greetings": [g for g, _ in greetings.most_common(3)], "signoffs": [g for g, _ in signoffs.most_common(3)], "signed": next((n for n, _ in signed.most_common(1)), ""),
        "avoid": [p for p in MACHINE if not _has(p, said_all)]}


def _listed(items: list[str], n: int = 5) -> str:
    items = [f"“{x}”" for x in items[:n]]
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}" if items else ""


def lines(m: dict, kind: str, you: str = "You", private: bool = False) -> list[str]:
    """The measurements in plain words. `you` is "You" for the screen or "They" for a brain. `private` leaves out words that came from the samples."""
    if not m:
        return []
    your, marks, out = "your" if you == "You" else "their", m["marks"], []
    if kind == "texts":
        out.append(f"{you} keep texts to about {m['length']} word{'s' * (m['length'] != 1)}.")
    else:
        rhythm = "and mix short and long ones a lot" if m["spread"] > m["sentence"] * .55 else "and keep them all close to that" if m["spread"] < m["sentence"] * .33 else "with some variety"
        out.append(f"{you} write sentences of about {round(m['sentence'])} words, {rhythm}.")
        if m["short"] >= .25:
            out.append(f"About {round(m['short'] * 100)}% of {your} sentences are short, seven words or fewer.")
        if m["long"] >= .2:
            out.append(f"About {round(m['long'] * 100)}% of {your} sentences are long, 25 words or more.")
    if m["openings"] and not private:
        out.append(f"{you} often start a sentence with {_listed([w if kind == 'texts' and m['lowercase'] > .5 else w.capitalize() for w, _ in m['openings']], 4)}.")
    if m["joins"] and not private:
        out.append(f"{you} join ideas with {_listed(m['joins'])}.")
    if m["favorites"] and not private:
        out.append(f"Words {you.lower()} come back to: {_listed(m['favorites'], 8)}.")
    if m["never"] and not private:
        out.append(f"{you} never use {_listed(m['never'], 7).replace('” and “', '” or “')}.")
    if m["shortened"] is not None:
        out.append(f"{you} nearly always shorten words, like “don't”." if m["shortened"] >= .75 else f"{you} write words out in full, like “do not”." if m["shortened"] <= .25 else f"{you} shorten words like “don't” some of the time.")
    habits = [f"{'lots of' if marks[k] > high else 'some'} {name}" for k, name, some, high in (("exclamation", "exclamation points", .12, .35), ("semicolon", "semicolons", .05, .15), ("dash", "dashes", .06, .2), ("brackets", "brackets", .06, .2), ("dots", "trailing dots", .06, .2)) if marks.get(k, 0) >= some]
    none = [name for k, name in (("exclamation", "exclamation points"), ("semicolon", "semicolons"), ("dash", "dashes")) if m["enough"] and marks.get(k, 0) < .015]
    if habits:
        out.append(f"{you} use {', '.join(habits[:-1]) + ' and ' + habits[-1] if len(habits) > 1 else habits[0]}.")
    if none and kind != "texts":
        out.append(f"{you} don't use {' or '.join(none)}.")
    if kind != "texts" and marks.get("comma", 0) >= 1.6:
        out.append(f"{you} use a lot of commas.")
    if kind == "email":
        if m["greetings"]:
            out.append(f"{you} open with {_listed(m['greetings'], 2)}.")
        if m["signoffs"]:
            out.append(f"{you} sign off with {_listed(m['signoffs'], 2)}" + (f", then “{m['signed']}”." if m["signed"] else "."))
    if kind == "texts":
        out.append(f"{you} start texts in lowercase." if m["lowercase"] >= .6 else f"{you} start texts with a capital." if m["lowercase"] <= .25 else f"{you} mix capitals and lowercase.")
        if m["small_i"] >= .6:
            out.append(f"{you} write “i” in lowercase.")
        if m["no_stop"] >= .6:
            out.append(f"{you} leave off the period at the end.")
    out.append(f"{you} use emoji now and then{'' if private else ', mostly ' + ' '.join(m['emojis'][:3])}." if .08 <= m["emoji"] < .4 else f"{you} use emoji a lot{'' if private else ', mostly ' + ' '.join(m['emojis'][:3])}." if m["emoji"] >= .4 else f"{you} {'hardly ever' if m['emoji'] else 'never'} use emoji.")
    return out


def _pieces(sample: dict) -> list[str]:
    """What could be shown as an example: a paragraph or two of an essay, or a whole email or text."""
    if sample["kind"] != "school":
        return [sample["text"]]
    out, held = [], ""
    for p in re.split(r"\n\s*\n|\n", sample["text"]):
        held = f"{held}\n{p.strip()}".strip()
        if len(words(held)) >= 45:
            out.append(held)
            held = ""
    return out or ([held] if held else [])


def pick(samples: list[dict], m: dict, kind: str, dropped: tuple[str, ...] = (), most: int = 5) -> list[dict]:
    """The three to five that sound most like them: typical, recent, a good size, different from each other, and safe to keep."""
    low, high = {"school": (45, 190), "email": (18, 190), "texts": (4, 45)}[kind]
    options = []
    for s in samples:
        for piece in _pieces(s):
            n, id = len(words(piece)), hashlib.sha1(piece.encode()).hexdigest()[:10]
            if id in dropped or n < low * .6 or not_for_others(piece) or _PERSONAL.search(piece):
                continue
            if n > high:
                keep = []
                for one in re.split(r"(?<=[.!?])\s", piece):
                    if len(words(" ".join([*keep, one]))) > high:
                        break
                    keep.append(one)
                piece, n = " ".join(keep), len(words(" ".join(keep)))
                if n < low:
                    continue
            its = [len(words(x)) for x in sentences(piece)] or [n]
            typical = 1 / (1 + abs(statistics.mean(its) - m["sentence"]) / max(m["spread"], 3))
            flavor = min(1, sum(_has(w, piece.lower()) > 0 for w in [*m["favorites"], *m["joins"]]) / 3)
            options.append((.45 * s["weight"] + .3 * typical + .15 * flavor + .1 * min(1, n / low), id, s, piece))
    chosen, used = [], []
    for score, id, s, piece in sorted(options, key=lambda x: -x[0]):
        its = set(words(piece))
        if any(len(its & other) / max(1, len(its | other)) > .55 for other in used):
            continue
        chosen.append({"id": id, "text": piece, "when": s["when"], "title": s["title"]})
        used.append(its)
        if len(chosen) == most:
            break
    return chosen


def study(samples: list[dict], today: date, before: dict | None = None) -> dict:
    """Everything that goes in style.json. What you corrected by hand is kept from `before`."""
    before, out = before or {}, {"made": today.isoformat(), "kinds": {}}
    sorted_ = sort_out(samples, today)
    for kind in KINDS:
        was = before.get("kinds", {}).get(kind, {})
        kept = {"fixes": was.get("fixes", []), "dropped": was.get("dropped", [])}
        if kind not in sorted_:
            if was:
                out["kinds"][kind] = was  # nothing new for this one, so what it knew stays
            continue
        m = measure(sorted_[kind], kind)
        out["kinds"][kind] = {"measured": m, "about": lines(m, kind, "They"), "examples": pick(sorted_[kind], m, kind, tuple(kept["dropped"])), **kept}
        if kind == "email":
            earlier = [s for s in sorted_[kind] if to_professor(s) and not not_for_others(s["text"])]
            out["kinds"][kind]["to_professors"] = [{"text": _PERSONAL.sub("…", s["text"])[:1500], "when": s["when"]} for s in earlier[:3]] or was.get("to_professors", [])
    return out


NOT_YET = {"school": "Write like a bright high school student: clear, direct and specific, in mostly short and medium sentences.",
           "email": "Write like a polite high school student: short, warm and direct, with a simple greeting and sign-off.",
           "texts": "Write like a friendly high school student texting: short and casual, one thought at a time."}


def voice(style: dict, kind: str, private: bool = False) -> str:
    """Directions a brain can follow. `private` leaves out everything taken from the samples themselves, for when texts mustn't leave this Mac."""
    kind = KIND_OF.get(kind, kind)
    if kind not in KINDS:
        raise ValueError(f"There's no writing style called {kind}")
    one = style.get("kinds", {}).get(kind) or {}
    m = one.get("measured") or {}
    out = [f"Write in this student's own voice, their {KINDS[kind].lower() if kind != 'texts' else 'texting'} style: like them, but a little more refined."]
    out += lines(m, kind, "They", private) if m else [NOT_YET[kind]]
    if one.get("fixes") and not private:
        out.append("They corrected this themselves, so it comes first: " + " ".join(f"{x.rstrip('.')}." for x in one["fixes"]))
    out.append("Keep their casual spelling, capitals and punctuation as they are. Don't correct them." if kind == "texts" else "Spell everything correctly and fix the grammar, but keep their way of saying things.")
    out.append("Avoid phrases that sound like a machine wrote them, such as " + ", ".join(f"“{p}”" for p in (m.get("avoid") or MACHINE)[:26]) + ".")
    if one.get("examples") and not private:
        out.append("Real examples of their writing. Copy how they sound, never what they say:")
        out += [f"<example>\n{x['text']}\n</example>" for x in one["examples"]]
    return "\n".join(out)


def machine_words(text: str, avoid: list[str] | None = None) -> list[str]:
    """The machine-sounding phrases that are in this."""
    low = text.lower().replace("’", "'")
    return [p for p in (MACHINE if avoid is None else avoid) if re.search(rf"(?<!\w){re.escape(p)}", low)]
