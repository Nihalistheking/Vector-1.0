"""The parts that are never left to an AI: checking that a quote is real, MLA citations, gaps, and counting. No brain is used in here."""
from __future__ import annotations

import re
import unicodedata
from datetime import date

GAP = re.compile(r"\[\[Needs you: (.+?)\]\]", re.S)            # something only the student knows
MARK = re.compile(r"\[S(\d+)(?:\.(\d+))?\]")                   # [S2] is source 2, [S2.1] is its first quote
_SAME = {"“": '"', "”": '"', "„": '"', "«": '"', "»": '"', "‘": "'", "’": "'", "‚": "'", "–": "-", "—": "-", "‒": "-", "‑": "-", "−": "-", "\u00ad": "", "\u200b": "", "\ufeff": ""}
_CUT = re.compile(r"\s*(?:\[\s*(?:\.\s*){3}\]|\[…\]|(?:\.\s?){3,4}|…)\s*")
_QUOTED = re.compile(r"“([^”\n]{4,}?)”|(?<![\w\"])\"([^\"\n]{4,}?)\"(?!\w)")
MONTHS = ("Jan.", "Feb.", "Mar.", "Apr.", "May", "June", "July", "Aug.", "Sept.", "Oct.", "Nov.", "Dec.")
FULL_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


# Is a quote real?
def _flat(text: str) -> tuple[str, list[int]]:
    """The text with quote marks, dashes, spaces and capitals evened out, and where each letter was."""
    out, where = [], []
    for i, c in enumerate(text):
        for d in unicodedata.normalize("NFKC", _SAME.get(c, c)).casefold():
            if d.isspace():
                if not out or out[-1] == " ":
                    continue
                d = " "
            out.append(d)
            where.append(i)
    return "".join(out), where


def _place(piece: str, flat: str, after: int = 0) -> int:
    """Where a piece starts, but only as whole words: "art" isn't in "party"."""
    at = flat.find(piece, after)
    while at >= 0:
        end = at + len(piece)
        if not (at and flat[at - 1].isalnum() and piece[0].isalnum()) and not (end < len(flat) and flat[end].isalnum() and piece[-1].isalnum()):
            return at
        at = flat.find(piece, at + 1)
    return -1


def find_quote(quote: str, text: str) -> tuple[str, int] | None:
    """The quote exactly as the text has it, and where it starts. None if it isn't there word for word.

    A quote may leave words out with "...", but then every piece has to be there, in order and close together.
    """
    quote = re.sub(r"\[(\w)\]", r"\1", quote.strip())     # "[T]he" is only a changed capital
    pieces = [_flat(p)[0].strip(" \"'") for p in _CUT.split(quote)]
    pieces = [p for p in pieces if p]
    if not pieces:
        return None
    pieces[-1] = pieces[-1].rstrip(" ,.;:") or pieces[-1]  # the comma inside the marks is often the writer's own
    if len(" ".join(pieces).split()) < 2 or (len(pieces) > 1 and any(len(p.split()) < 2 for p in pieces)):
        return None
    flat, where = _flat(text)
    first = -1
    while True:
        first = at = _place(pieces[0], flat, first + 1)
        if first < 0:
            return None
        spans = [(at, at + len(pieces[0]))]
        for piece in pieces[1:]:
            at = _place(piece, flat, spans[-1][1])
            if at < 0 or at - spans[-1][1] > 600:
                break
            spans.append((at, at + len(piece)))
        else:
            exact = [" ".join(text[where[a]:where[b - 1] + 1].split()) for a, b in spans]
            return " . . . ".join(exact), where[first]


def quotes_in(draft: str) -> list[str]:
    """Everything a draft puts in quote marks or sets apart as a block quote. One or two words are only a term, so they're left out."""
    found = [a or b for a, b in _QUOTED.findall(GAP.sub(" ", draft))]
    found += [m.lstrip("> ").strip() for m in re.findall(r"^>[^\n]*(?:\n>[^\n]*)*", draft, re.M)]
    clean = (MARK.sub("", re.sub(r"\n>\s?", " ", q)).strip().strip("“”\"") for q in found)
    return [q for q in dict.fromkeys(clean) if len(q.split()) >= 3]


def made_up(draft: str, real: list[str]) -> list[str]:
    """Quotes in a draft that aren't in anything that was really read."""
    return [q for q in quotes_in(draft) if not any(find_quote(q, text) for text in real)]


def wrong_marks(draft: str, sources: list[dict]) -> list[str]:
    """Citations of sources or quotes that don't exist."""
    have = {s["n"]: len(s["quotes"]) for s in sources}
    return [m[0] for m in MARK.finditer(draft) if int(m[1]) not in have or (m[2] and not 1 <= int(m[2]) <= have[int(m[1])])]


def sentences(text: str) -> list[tuple[int, int]]:
    """Where each sentence starts and ends. A quote's own full stops don't end one."""
    out = []
    for line in re.finditer(r"[^\n]+", text):
        at = line.start()
        for end in re.finditer(r"(?<!\b[A-Z])(?<!\bMr)(?<!\bDr)(?<!\bMs)(?<!\bMrs)(?<!\bSt)[.!?]+[\"”’')]*(?:\s*\[S[\d.]+\][.]?)*(?=\s|$)", line[0]):
            stop = line.start() + end.end()
            inside = text[at:stop]
            if inside.count("“") > inside.count("”") or inside.count('"') % 2 or inside.count("[[") > inside.count("]]"):
                continue
            out.append((at, stop))
            at = stop + len(text[stop:line.end()]) - len(text[stop:line.end()].lstrip())
        if at < line.end():
            out.append((at, line.end()))
    return out


def cut(text: str, words: str, put: str = "") -> str:
    """Takes out (or replaces) every sentence that has these words in it."""
    want = _flat(words)[0].strip()
    for a, b in reversed(sentences(text)):
        if want and want in _flat(text[a:b])[0]:
            text = text[:a] + put + text[b:]
    return re.sub(r"[ \t]{2,}", " ", re.sub(r"\n{3,}", "\n\n", re.sub(r"^>?\s*$", "", text, flags=re.M))).strip()


def gaps(draft: str) -> list[str]:
    return list(dict.fromkeys(" ".join(q.split()) for q in GAP.findall(draft)))


def fill(draft: str, question: str, answer: str) -> str:
    return GAP.sub(lambda m: answer if " ".join(m[1].split()) == question else m[0], draft)


def count(draft: str) -> int:
    """Words the way a teacher counts them: no citations, no gaps, no signs."""
    return len(re.findall(r"[^\W_][\w'’\-]*", MARK.sub("", GAP.sub(" ", draft))))


def alike(a: str, b: str) -> float:
    """How much two drafts share, from 0 to 1, by the runs of three words they have in common."""
    runs = lambda t: {tuple(w[i:i + 3]) for w in [re.findall(r"\w+", t.lower())] for i in range(len(w) - 2)}
    x, y = runs(a), runs(b)
    return len(x & y) / min(len(x), len(y)) if x and y else 0.0


def kept(draft: str, document: str) -> float:
    """How much of a draft really made it into a document, from 0 to 1."""
    lines = [" ".join(re.findall(r"\w+", _flat(line)[0])) for line in re.split(r"\n|(?<=[.!?])\s", re.sub(r"[*_#>|`]", " ", draft))]
    lines, whole = [x for x in lines if len(x.split()) > 3], " ".join(re.findall(r"\w+", _flat(document)[0]))
    return sum(x in whole for x in lines) / len(lines) if lines else 1.0


# MLA, ninth edition
def when(written: str) -> str:
    """"2019-03-05" -> "5 Mar. 2019". A year, or a year and month, work too."""
    m = re.fullmatch(r"(\d{4})(?:-(\d{1,2}))?(?:-(\d{1,2}))?", (written or "").strip())
    if not m:
        return ""
    month = MONTHS[int(m[2]) - 1] if m[2] and 1 <= int(m[2]) <= 12 else ""
    return " ".join(x for x in (str(int(m[3])) if m[3] and month else "", month, m[1]) if x)


def mla_day(day: date) -> str:
    return f"{day.day} {FULL_MONTHS[day.month - 1]} {day.year}"


def _stop(text: str) -> str:
    return text if text.endswith((".", "?", "!")) else f"{text}."


def _names(authors: list[dict]) -> str:
    first = lambda a: f"{a['last']}, {a['first']}" if a.get("first") else a["last"]
    if not authors:
        return ""
    if len(authors) == 1:
        return first(authors[0])
    if len(authors) == 2:
        return f"{first(authors[0])}, and {' '.join(x for x in (authors[1].get('first'), authors[1]['last']) if x)}"
    return f"{first(authors[0])}, et al."


def works_cited(sources: list[dict], today: date) -> list[str]:
    """One line for each source, in order, with *stars* where italics go."""
    entries = []
    for s in sources:
        authors, title, holder = s.get("authors") or [], s["title"].strip().rstrip("."), (s.get("container") or "").strip()
        whole = s.get("kind") == "book" and not holder
        publisher = (s.get("publisher") or "").strip()
        if len(authors) == 1 and not authors[0].get("first") and authors[0]["last"].lower() in (publisher.lower(), holder.lower()):
            authors = []                                       # MLA leaves an organization out when it published the page itself
        name = f"*{title}*" if whole else f"“{_stop(title)}”"
        rest = [f"*{holder}*" if holder else "", s.get("numbers") or "", publisher if publisher.lower() != holder.lower() else "", when(s.get("date", "")), s.get("pages") or "",
                re.sub(r"^https?://", "", s.get("url") or "").rstrip("/")]
        rest = ", ".join(x for x in rest if x)
        end = "" if when(s.get("date", "")) or not s.get("url") else f" Accessed {today.day} {MONTHS[today.month - 1]} {today.year}."
        entries.append((_names(authors), " ".join(x for x in (_stop(name) if whole else name, _stop(rest) if rest else "") if x) + end, title))
    entries.sort(key=lambda e: re.sub(r"^(?:a|an|the) ", "", re.sub(r"[^\w ]", "", (e[0] or e[2]).lower())) + " " + e[2].lower())
    out, before = [], None
    for who, line, _ in entries:
        out.append(f"{'---.' if who and who == before else _stop(who)} {line}" if who else line)
        before = who
    return out


def in_text(s: dict, sources: list[dict], page: str = "") -> str:
    """"(Morgan 12)", or a short title if there's no author or the same author wrote two of them."""
    last = [a["last"] for a in s.get("authors") or []]
    who = "" if not last else last[0] if len(last) == 1 else f"{last[0]} and {last[1]}" if len(last) == 2 else f"{last[0]} et al."
    words = s["title"].split(":")[0].split()
    title = " ".join(words[:4]).rstrip(",;:.")
    title = f"*{title}*" if s.get("kind") == "book" and not s.get("container") else f"“{title}”"
    twice = who and sum([a["last"] for a in x.get("authors") or []] == last for x in sources) > 1
    return f"({', '.join(x for x in (who, title if twice or not who else '') if x)}{f' {page}' if page else ''})"


def finished(draft: str, sources: list[dict]) -> tuple[str, list[dict]]:
    """The draft with real MLA citations in place of its marks, and the sources it used."""
    by, used = {s["n"]: s for s in sources}, []
    for m in MARK.finditer(draft):
        if int(m[1]) in by and by[int(m[1])] not in used:
            used.append(by[int(m[1])])

    def put(m: re.Match) -> str:
        s = by.get(int(m[1]))
        n = int(m[2] or 0)
        return in_text(s, used, s["quotes"][n - 1].get("page", "") if 0 < n <= len(s["quotes"]) else "") if s else ""
    text = re.sub(r"([.!?])([”\"])\s*(\[S[\d.]+\])[.]?", lambda m: f"{m[1] if m[1] != '.' else ''}{m[2]} {m[3]}.", draft)  # MLA puts the full stop after the citation
    text = re.sub(r"(?<=\w)\.\s*(\[S[\d.]+\])(?!\.)", r" \1.", text)
    text = re.sub(r"[ \t]*" + MARK.pattern, lambda m: " " + put(m), text)
    return re.sub(r" +([.,;])", r"\1", text), used
