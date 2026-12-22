"""Reads PDF, DOCX and TXT files into page-based text."""

from __future__ import annotations

import unicodedata
from pathlib import Path

from docx import Document as DocxDocument
from docx.table import Table
from pydantic import BaseModel
from pypdf import PdfReader

SUPPORTED = {".pdf", ".docx", ".txt"}


class Document(BaseModel):
    doc_id: str
    pages: list[str]
    warnings: list[str] = []


def _docx_pages(path: Path) -> tuple[list[str], list[str]]:
    """DOCX has no fixed pages, so only explicit page breaks start a new one."""
    document = DocxDocument(str(path))
    headers = dict.fromkeys(p.text for s in document.sections for p in s.header.paragraphs if p.text.strip())
    pages = ["".join(f"{h}\n" for h in headers)]
    for block in document.iter_inner_content():
        if isinstance(block, Table):
            for row in block.rows:
                pages[-1] += " | ".join(cell.text for cell in row.cells) + "\n"
            continue
        if 'w:type="page"' not in block._p.xml:
            pages[-1] += block.text + "\n"  # includes link text, which runs do not
            continue
        for run in block.runs:
            if 'w:type="page"' in run._r.xml:
                pages.append("")
            pages[-1] += run.text.replace("\f", "")
        pages[-1] += "\n"
    warnings = []
    if "<w:ins " in document.element.xml:
        warnings.append(f"{path.name}: onaylanmamış değişiklikler var, eklenen metin okunmamış olabilir.")
    return pages, warnings


def read_document(path: Path) -> Document:
    suffix, warnings = path.suffix.lower(), []
    if suffix == ".pdf":
        pages = [page.extract_text() for page in PdfReader(path).pages]
    elif suffix == ".docx":
        pages, warnings = _docx_pages(path)
    elif suffix == ".txt":
        pages = path.read_text(encoding="utf-8-sig").split("\f")
    else:
        raise ValueError(f"Desteklenmeyen dosya türü: {path.name}")
    return Document(
        doc_id=path.name, pages=[unicodedata.normalize("NFC", p) for p in pages], warnings=warnings
    )


def read_folder(folder: Path) -> tuple[list[Document], list[str]]:
    """Returns the readable documents and a warning for everything that was not read."""
    documents, warnings = [], []
    for path in sorted(p for p in folder.iterdir() if p.is_file()):
        if path.suffix.lower() not in SUPPORTED:
            warnings.append(f"{path.name}: desteklenmeyen dosya türü, okunmadı.")
            continue
        try:
            document = read_document(path)
        except Exception as exc:  # one broken file must not hide the others
            warnings.append(f"{path.name}: okunamadı ({type(exc).__name__}).")
            continue
        for number, text in enumerate(document.pages, 1):
            if not text.strip():
                warnings.append(
                    f"{path.name}, s. {number}: metin yok, taranmış sayfa olabilir. Elle kontrol edin."
                )
        documents.append(document)
    return documents, warnings
