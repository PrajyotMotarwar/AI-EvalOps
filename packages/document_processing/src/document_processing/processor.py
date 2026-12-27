from __future__ import annotations

import csv
import hashlib
import io
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import docx
import fitz  # PyMuPDF

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".csv", ".json"}


@dataclass
class ExtractedPage:
    page_number: int | None
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ChunkItem:
    chunk_index: int
    content: str
    page_number: int | None
    token_count: int
    metadata: dict[str, Any] = field(default_factory=dict)


def validate_file(filename: str, content: bytes, max_size_mb: int = 50) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
        )
    if len(content) == 0:
        raise ValueError("Uploaded file is empty.")
    if len(content) > max_size_mb * 1024 * 1024:
        raise ValueError(f"File exceeds maximum size limit of {max_size_mb} MB.")
    return hashlib.sha256(content).hexdigest()


def extract_document_pages(filename: str, content: bytes) -> list[ExtractedPage]:
    ext = Path(filename).suffix.lower()

    if ext == ".pdf":
        pages: list[ExtractedPage] = []
        with fitz.open(stream=content, filetype="pdf") as doc:
            for i, page in enumerate(doc, start=1):
                text = page.get_text("text").strip()
                if text:
                    pages.append(ExtractedPage(page_number=i, text=text, metadata={"source": filename}))
        return pages

    if ext == ".docx":
        document = docx.Document(io.BytesIO(content))
        paragraphs = [p.text.strip() for p in document.paragraphs if p.text.strip()]
        return [ExtractedPage(page_number=1, text="\n\n".join(paragraphs), metadata={"source": filename})]

    if ext in {".txt", ".md"}:
        text = content.decode("utf-8-sig", errors="replace").strip()
        return [ExtractedPage(page_number=1, text=text, metadata={"source": filename})] if text else []

    if ext == ".csv":
        text = content.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        lines = [json.dumps(row, ensure_ascii=False) for row in reader]
        return [ExtractedPage(page_number=1, text="\n".join(lines), metadata={"source": filename})] if lines else []

    if ext == ".json":
        parsed = json.loads(content.decode("utf-8-sig"))
        pretty = json.dumps(parsed, indent=2, ensure_ascii=False)
        return [ExtractedPage(page_number=1, text=pretty, metadata={"source": filename})]

    raise ValueError(f"Unsupported extension: {ext}")


def chunk_pages(
    pages: list[ExtractedPage],
    chunk_size: int = 512,
    chunk_overlap: int = 64,
) -> list[ChunkItem]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive.")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and < chunk_size.")

    chunks: list[ChunkItem] = []
    idx = 0
    step = chunk_size - chunk_overlap

    for page in pages:
        words = page.text.split()
        if not words:
            continue
        start = 0
        while start < len(words):
            end = min(len(words), start + chunk_size)
            chunk_words = words[start:end]
            content = " ".join(chunk_words)
            chunks.append(
                ChunkItem(
                    chunk_index=idx,
                    content=content,
                    page_number=page.page_number,
                    token_count=len(chunk_words),
                    metadata=dict(page.metadata),
                )
            )
            idx += 1
            if end >= len(words):
                break
            start += step
    return chunks
