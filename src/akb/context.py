"""Контекст PDF-книги для MCP-инструмента prepare_artifact.

Для URL контент извлекает агент инструментом окружения (например TinyFish).
Для research контекст формирует агент по теме.
"""
from dataclasses import dataclass, field
from pathlib import Path

from . import config


@dataclass
class Context:
    source: str
    title: str = ""
    text: str = ""
    url: str | None = None
    path: str | None = None
    pages: int | None = None
    meta: dict = field(default_factory=dict)


def context_from_pdf(path: str | Path, max_pages: int | None = None) -> Context:
    """Первые N страниц PDF (по умолчанию config.PDF_MAX_PAGES)."""
    from pypdf import PdfReader

    path = Path(path)
    reader = PdfReader(str(path))
    limit = min(max_pages or config.PDF_MAX_PAGES, len(reader.pages))
    parts = [reader.pages[i].extract_text() or "" for i in range(limit)]
    title = ""
    if reader.metadata and reader.metadata.get("/Title"):
        title = str(reader.metadata["/Title"])
    return Context(
        source="pdf",
        title=title or path.stem,
        text="\n\n".join(p.strip() for p in parts if p.strip()),
        path=str(path),
        pages=limit,
    )
