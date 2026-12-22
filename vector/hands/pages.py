"""Turns the plain writing a brain produces (Markdown) into a properly laid out document."""
from __future__ import annotations

import html
import re

STYLE = """body{font-family:'Helvetica Neue',Helvetica,Arial,sans-serif;font-size:11.5pt;line-height:1.4;color:#1a1f24}
h1{font-size:22pt;margin:0 0 8pt}h2{font-size:15pt;margin:14pt 0 5pt;color:#0b5c7d}h3{font-size:12.5pt;margin:10pt 0 4pt}
p{margin:0 0 7pt}li{margin:0 0 3pt}table{border-collapse:collapse;margin:4pt 0 9pt}td,th{border:1px solid #b9c7cf;padding:4pt 8pt;text-align:left}th{background:#e8f4f9}
code{font-family:Menlo,monospace;font-size:10.5pt}blockquote{margin:0 0 7pt 12pt;color:#48565f}"""


def _inline(text: str) -> str:
    text = html.escape(text, quote=False)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: f"<b>{m[1] or m[2]}</b>", text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", text)
    return re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', text)


def to_html(text: str, title: str = "") -> str:
    out: list[str] = []
    open_list = ""
    lines = text.replace("\r\n", "\n").split("\n")
    i = 0

    def close() -> None:
        nonlocal open_list
        if open_list:
            out.append(f"</{open_list}>")
            open_list = ""

    paragraph: list[str] = []

    def finish() -> None:
        if paragraph:
            out.append(f"<p>{_inline(' '.join(paragraph))}</p>")
            paragraph.clear()

    while i < len(lines):
        line = lines[i].rstrip()
        bare = line.strip()
        if bare.startswith("```"):
            finish(), close()
            block = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                block.append(html.escape(lines[i]))
                i += 1
            out.append("<p><code>" + "<br>".join(b.replace("  ", "&nbsp; ") for b in block) + "</code></p>")
        elif not bare:
            finish(), close()
        elif m := re.match(r"(#{1,6})\s+(.*)", bare):
            finish(), close()
            n = min(3, len(m[1]))
            out.append(f"<h{n}>{_inline(m[2].strip('# '))}</h{n}>")
        elif re.fullmatch(r"(?:-{3,}|\*{3,}|_{3,})", bare):
            finish(), close()
            out.append("<hr>")
        elif bare.startswith("|") and i + 1 < len(lines) and re.fullmatch(r"\|?[\s:|-]+\|?", lines[i + 1].strip()):
            finish(), close()
            cells = lambda row: [_inline(c.strip()) for c in row.strip().strip("|").split("|")]
            rows = [f"<tr>{''.join(f'<th>{c}</th>' for c in cells(bare))}</tr>"]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(f"<tr>{''.join(f'<td>{c}</td>' for c in cells(lines[i]))}</tr>")
                i += 1
            out.append(f"<table>{''.join(rows)}</table>")
            continue
        elif m := re.match(r"(?:([-*•])|(\d+)[.)])\s+(.*)", bare):
            finish()
            kind = "ul" if m[1] else "ol"
            if open_list != kind:
                close()
                out.append(f"<{kind}>")
                open_list = kind
            box = re.match(r"\[( |x|X)\]\s+(.*)", m[3])
            out.append(f"<li>{'☐ ' if box and box[1] == ' ' else '☑ ' if box else ''}{_inline(box[2] if box else m[3])}</li>")
        elif bare.startswith(">"):
            finish(), close()
            out.append(f"<blockquote>{_inline(bare.lstrip('> '))}</blockquote>")
        else:
            if open_list and line.startswith((" ", "\t")):
                out[-1] = out[-1].replace("</li>", f" {_inline(bare)}</li>")
            else:
                close()
                paragraph.append(bare)
        i += 1
    finish(), close()
    return f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{html.escape(title)}</title><style>{STYLE}</style></head><body>{''.join(out)}</body></html>"
