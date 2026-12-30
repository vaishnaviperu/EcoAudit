"""Parse files into (page, section, text) blocks, then chunk them."""
import math, re
from collections import Counter
from pathlib import Path
import fitz
import pandas as pd
from docx import Document as Docx
from docx.table import Table

HEADING = re.compile(r"^(#{1,6}\s+|(section|chapter|schedule|rule)\s+\w+|\d+(\.\d+)*[.)]?\s+[A-Z])", re.I)

def _lines(lines, page=None, section=""):
    blocks, buf = [], []
    def flush():
        if buf:
            blocks.append((page, section, "\n".join(buf)))
            buf.clear()
    for line in (l.strip() for l in lines):
        if HEADING.match(line) and len(line) < 120 and not line.endswith(("?", ".")):
            flush()
            section = line.lstrip("# ")
        if line:
            buf.append(line)
    flush()
    return blocks, section

def _page(page):
    """Page lines in reading order; table rows become self-describing 'column: value' lines."""
    tables = page.find_tables().tables
    items = []
    for t in tables:
        head, *rows = [[" ".join((c or "").split()) for c in r] for r in t.extract()]
        if not rows:
            head, rows = [""] * len(head), [head]
        lines = ["| " + "; ".join(f"{h}: {v}" if h else v for h, v in zip(head, r) if v) for r in rows]
        items.append((t.bbox[1], t.bbox[0], lines))
    boxes = [fitz.Rect(t.bbox) for t in tables]
    for x0, y0, x1, y1, text, _, kind in page.get_text("blocks"):
        centre = fitz.Point((x0 + x1) / 2, (y0 + y1) / 2)
        if kind == 0 and not any(centre in box for box in boxes):
            items.append((y0, x0, text.splitlines()))
    return [line.strip() for _, _, lines in sorted(items) for line in lines if line.strip()]

def _strip_repeats(pages):
    """Drop headers/footers: edge lines repeated on most pages (3+ page documents)."""
    key = lambda l: re.sub(r"^(page\s*)?\d+(\s*(of|/)\s*\d+)?$|page\s+\d+(\s+of\s+\d+)?", "#", l.lower())
    if len(pages) < 3:
        return pages
    seen = Counter(k for p in pages for k in {key(l) for l in p[:2] + p[-2:]})
    need = max(3, int(len(pages) * 0.6))
    return [[l for i, l in enumerate(p)
             if not ((i < 2 or i >= len(p) - 2) and not l.startswith("|") and seen[key(l)] >= need)]
            for p in pages]

def _merge_thin(blocks):
    """Attach lone headings and lone questions to neighbouring text on the same page."""
    out, carry = [], None
    for page, section, text in blocks:
        if carry:
            if carry[0] == page:
                text = carry[2] + "\n" + text
            carry = None
        if "\n" not in text and (text.endswith("?") or (HEADING.match(text) and not text.endswith("."))):
            carry = (page, section, text)
        else:
            out.append((page, section, text))
    if carry and out and out[-1][0] == carry[0]:
        out[-1] = (out[-1][0], out[-1][1], out[-1][2] + "\n" + carry[2])
    return out

def _semantic(blocks, embed, threshold):
    """Split a block where adjacent sentences stop being similar."""
    out = []
    for page, section, text in blocks:
        parts = [p for p in re.split(r"(?<=[.!?])\s+|\n", text) if p.strip()]
        if len(parts) < 4 or "|" in text:
            out.append((page, section, text))
            continue
        vectors = embed(parts)
        group = [parts[0]]
        for a, b, part in zip(vectors, vectors[1:], parts[1:]):
            similarity = sum(x * y for x, y in zip(a, b)) / ((math.hypot(*a) * math.hypot(*b)) or 1)
            if similarity < threshold and len(" ".join(group)) > 200:
                out.append((page, section, "\n".join(group)))
                group = []
            group.append(part)
        out.append((page, section, "\n".join(group)))
    return out

def parse(path: Path):
    ext = path.suffix.lower()
    if ext == ".pdf":
        with fitz.open(path) as pdf:
            pages = [_page(p) for p in pdf]
        out, section = [], ""
        for number, lines in enumerate(_strip_repeats(pages), 1):
            blocks, section = _lines(lines, number, section)
            out += blocks
        return out
    if ext == ".docx":
        lines = []
        for item in Docx(str(path)).iter_inner_content():
            if isinstance(item, Table):
                lines += [" | ".join(c.text for c in row.cells) for row in item.rows]
            else:
                heading = item.style.name.startswith("Heading")
                lines.append(("# " if heading else "") + item.text)
        return _lines(lines)[0]
    if ext == ".csv":
        df = pd.read_csv(path, dtype=str).fillna("")
        rows = ["; ".join(f"{k}: {v}" for k, v in r.items()) for r in df.to_dict("records")]
        return [(None, f"rows {i + 1}-{min(i + 10, len(rows))}", "\n".join(rows[i:i + 10]))
                for i in range(0, len(rows), 10)]
    return _lines(path.read_text(encoding="utf-8-sig").splitlines())[0]

def chunk(blocks, size, overlap, embed=None, threshold=0.6):
    """Chunks never cross a page or section, so each citation stays exact."""
    if not 0 <= overlap < size:
        raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE")
    blocks = _merge_thin(blocks)
    if embed:
        blocks = _semantic(blocks, embed, threshold)
    out = []
    for page, section, text in blocks:
        start = 0
        while start < len(text):
            end = min(start + size, len(text))
            if end < len(text):
                cut = max(text.rfind("\n", start, end), text.rfind(". ", start, end) + 1)
                if cut > start + overlap:
                    end = cut
            out.append({"page": page, "section": section, "text": text[start:end].strip()})
            if end == len(text):
                break
            start = end - overlap
    return out
