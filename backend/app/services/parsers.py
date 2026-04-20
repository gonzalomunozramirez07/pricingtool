"""File parsers: PDF, DOCX, XLSX, CSV, TXT. Returns plain text."""
from __future__ import annotations

import csv
import io
from pathlib import Path


def parse_file(path: str, mime_type: str = "") -> str:
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix == ".pdf":
        return _parse_pdf(p)
    if suffix in (".docx", ".doc"):
        return _parse_docx(p)
    if suffix in (".xlsx", ".xlsm"):
        return _parse_xlsx(p)
    if suffix == ".csv":
        return _parse_csv(p)
    return p.read_text(encoding="utf-8", errors="ignore")


def _parse_pdf(p: Path) -> str:
    from pypdf import PdfReader
    reader = PdfReader(str(p))
    pages = []
    for i, page in enumerate(reader.pages):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        pages.append(f"[page {i+1}]\n{text}")
    return "\n\n".join(pages)


def _parse_docx(p: Path) -> str:
    from docx import Document
    doc = Document(str(p))
    parts = [para.text for para in doc.paragraphs if para.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    return "\n".join(parts)


def _parse_xlsx(p: Path) -> str:
    from openpyxl import load_workbook
    wb = load_workbook(str(p), data_only=True, read_only=True)
    out: list[str] = []
    for name in wb.sheetnames:
        ws = wb[name]
        out.append(f"[sheet: {name}]")
        for row in ws.iter_rows(values_only=True):
            cells = ["" if v is None else str(v) for v in row]
            if any(c.strip() for c in cells):
                out.append(" | ".join(cells))
    return "\n".join(out)


def _parse_csv(p: Path) -> str:
    out = io.StringIO()
    with p.open("r", encoding="utf-8", errors="ignore") as fh:
        reader = csv.reader(fh)
        for row in reader:
            out.write(" | ".join(row) + "\n")
    return out.getvalue()
