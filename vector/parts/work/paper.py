"""Makes the Word file: a proper MLA paper with double spacing, a running header and a works-cited page. Written by hand, because Word files are only zipped text."""
from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


def blocks(text: str) -> list[tuple[str, object]]:
    """A draft as (kind, what) pairs: title, head, quote, item, table, line or para."""
    out: list[tuple[str, object]] = []
    for part in re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip()):
        lines = [x.rstrip() for x in part.split("\n") if x.strip()]
        para: list[str] = []

        def finish() -> None:
            if para:
                out.append(("para", " ".join(para)))
                para.clear()
        rows = []
        for line in lines:
            bare = line.strip()
            if bare.startswith("|"):
                finish()
                if not re.fullmatch(r"\|?[\s:|-]+\|?", bare):
                    rows.append([c.strip() for c in bare.strip("|").split("|")])
                continue
            if rows:
                out.append(("table", rows))
                rows = []
            if m := re.match(r"(#{1,4})\s+(.*)", bare):
                finish()
                out.append(("title" if len(m[1]) == 1 else "head", m[2]))
            elif bare.startswith(">"):
                finish()
                quote = bare.lstrip("> ")
                if out and out[-1][0] == "quote" and line is not lines[0]:
                    out[-1] = ("quote", f"{out[-1][1]} {quote}")
                else:
                    out.append(("quote", quote))
            elif m := re.match(r"(?:[-*•]|(\d+[.)]))\s+(.*)", bare):
                finish()
                out.append(("item", f"{m[1] or '•'}\t{m[2]}"))
            elif re.fullmatch(r"-{3,}|\*{3,}", bare):
                finish()
                out.append(("break", ""))
            elif re.search(r"[=≈→⇒]", bare) and len(bare) < 160:       # a step of working stays on a line of its own
                finish()
                out.append(("line", bare))
            else:
                para.append(bare)
        finish()
        if rows:
            out.append(("table", rows))
    return out


def _runs(text: str, bold: bool = False) -> str:
    out = []
    for part in re.split(r"(\*\*.+?\*\*|(?<![\w*])\*(?!\s).+?(?<!\s)\*(?![\w*])|\[\[Needs you: .+?\]\]|\t)", text):
        if not part:
            continue
        if part == "\t":
            out.append("<w:r><w:tab/></w:r>")
            continue
        look, gap = "<w:b/>" if bold or part.startswith("**") else "", part.startswith("[[Needs you:")
        if part.startswith("*") and not part.startswith("**") and len(part) > 2:
            look += "<w:i/>"
        if gap:
            look += '<w:highlight w:val="yellow"/>'
            part = part[1:-1]
        elif look != ("<w:b/>" if bold else "") or part.startswith("**"):
            part = part.strip("*")
        out.append(f'<w:r><w:rPr>{look}</w:rPr><w:t xml:space="preserve">{escape(part)}</w:t></w:r>')
    return "".join(out)


def _p(text: str, before: str = "", after: str = "", line: float = 2, bold: bool = False) -> str:
    """`before` and `after` go around the spacing, because Word is strict about the order."""
    return f'<w:p><w:pPr>{before}<w:spacing w:before="0" w:after="0" w:line="{round(line * 240)}" w:lineRule="auto"/>{after}</w:pPr>{_runs(text, bold)}</w:p>'


def write(path: Path, body: str, heading: list[str], last_name: str, cited: list[str], font: str = "Times New Roman", size: float = 12, spacing: float = 2) -> Path:
    """`heading` is the lines at the top left (name, teacher, class, date). `cited` is the works-cited list, ready made."""
    p = lambda text, before="", after="", bold=False: _p(text, before, after, spacing, bold)
    out = [p(line) for line in heading]
    for kind, what in blocks(body):
        if kind == "title":
            out.append(p(what, "", '<w:jc w:val="center"/>'))
        elif kind == "head":
            out.append(p(what, "<w:keepNext/>", bold=True))
        elif kind in ("quote", "line"):
            out.append(p(what, "", '<w:ind w:left="720"/>'))
        elif kind == "item":
            out.append(p(what, '<w:tabs><w:tab w:val="left" w:pos="720"/></w:tabs>', '<w:ind w:left="720" w:hanging="360"/>'))
        elif kind == "break":
            out.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
        elif kind == "table":
            wide = max(map(len, what))
            each = 9360 // wide
            cells = lambda row: "".join(f'<w:tc><w:tcPr><w:tcW w:w="{each}" w:type="dxa"/></w:tcPr>{_p(c, line=1)}</w:tc>' for c in row + [""] * (wide - len(row)))
            edge = "".join(f'<w:{side} w:val="single" w:sz="4" w:color="808080"/>' for side in ("top", "left", "bottom", "right", "insideH", "insideV"))
            out.append(f'<w:tbl><w:tblPr><w:tblW w:w="{each * wide}" w:type="dxa"/><w:tblBorders>{edge}</w:tblBorders></w:tblPr><w:tblGrid>{f"<w:gridCol w:w={chr(34)}{each}{chr(34)}/>" * wide}</w:tblGrid>'
                       f'{"".join(f"<w:tr>{cells(row)}</w:tr>" for row in what)}</w:tbl>')
        else:
            out.append(p(what, "", '<w:ind w:firstLine="720"/>'))
    if cited:
        out.append(p("Works Cited", "<w:pageBreakBefore/>", '<w:jc w:val="center"/>'))
        out += [p(line, "", '<w:ind w:left="720" w:hanging="720"/>') for line in cited]
    page = '<w:sectPr><w:headerReference w:type="default" r:id="rId2"/><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="720" w:footer="720" w:gutter="0"/></w:sectPr>'
    look = (f'<w:styles {NS}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="{escape(font)}" w:hAnsi="{escape(font)}" w:cs="{escape(font)}"/><w:sz w:val="{round(size * 2)}"/></w:rPr></w:rPrDefault>'
            f'<w:pPrDefault><w:pPr><w:spacing w:before="0" w:after="0" w:line="{round(spacing * 240)}" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults></w:styles>')
    header = (f'<w:hdr {NS}><w:p><w:pPr><w:jc w:val="right"/></w:pPr>{_runs(f"{last_name} " if last_name else "")}<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
              '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r></w:p></w:hdr>')
    kind = "application/vnd.openxmlformats-officedocument.wordprocessingml"
    link = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    links = lambda *pairs: f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{"".join(f"<Relationship Id={chr(34)}rId{n}{chr(34)} Type={chr(34)}{link}/{t}{chr(34)} Target={chr(34)}{to}{chr(34)}/>" for n, (t, to) in enumerate(pairs, 1))}</Relationships>'
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_suffix(".new")
    with zipfile.ZipFile(fresh, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", HEAD + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   f'<Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="{kind}.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="{kind}.styles+xml"/>'
                   f'<Override PartName="/word/header1.xml" ContentType="{kind}.header+xml"/></Types>')
        z.writestr("_rels/.rels", HEAD + links(("officeDocument", "word/document.xml")))
        z.writestr("word/_rels/document.xml.rels", HEAD + links(("styles", "styles.xml"), ("header", "header1.xml")))
        z.writestr("word/styles.xml", HEAD + look)
        z.writestr("word/header1.xml", HEAD + header)
        z.writestr("word/document.xml", HEAD + f"<w:document {NS}><w:body>{''.join(out)}{page}</w:body></w:document>")
    fresh.replace(path)
    return path


def slides(text: str) -> list[dict]:
    """A slideshow draft as slides: "## Title", then "- point" lines, then "Notes: what to say"."""
    out: list[dict] = []
    for line in text.split("\n"):
        bare = line.strip()
        if m := re.match(r"#{1,3}\s+(.*)", bare):
            out.append({"title": re.sub(r"^Slide \d+:?\s*", "", m[1]), "points": [], "notes": ""})
        elif bare and out:
            if out[-1]["notes"] or bare.lower().startswith("notes:"):
                out[-1]["notes"] = f"{out[-1]['notes']} {re.sub(r'^notes:', '', bare, flags=re.I).strip()}".strip()
            else:
                out[-1]["points"].append(re.sub(r"^[-*•]\s+", "", bare))
    return out
