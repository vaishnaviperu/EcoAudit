"""Parse files into (page, section, text) blocks, then chunk them."""
import re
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
        if HEADING.match(line) and len(line) < 120:
            flush()
            section = line.lstrip("# ")
        if line:
            buf.append(line)
    flush()
    return blocks, section

def parse(path: Path):
    ext = path.suffix.lower()
    if ext == ".pdf":
        out, section = [], ""
        with fitz.open(path) as pdf:
            for number, page in enumerate(pdf, 1):
                blocks, section = _lines(page.get_text(sort=True).splitlines(), number, section)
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

def chunk(blocks, size, overlap):
    """Chunks never cross a page or section, so each citation stays exact."""
    if not 0 <= overlap < size:
        raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE")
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
