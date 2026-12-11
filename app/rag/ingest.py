"""Regulatory document ingestion.

Supported formats: PDF, TXT and Markdown. PDFs are read page-by-page with
PyMuPDF; scanned pages are OCR'd only when Tesseract is installed, otherwise
they are reported as needing OCR rather than silently skipped. Every chunk
keeps its page, and every extracted parameter keeps document, clause, page and
a verbatim supporting quote.
"""

from __future__ import annotations

import hashlib
import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from .. import config
from ..db import Database
from .chunking import chunk_pages
from .embeddings import get_embedder, to_blob
from .parameters import PARAMETER_DEFINITIONS, heuristic_parameters, parse_directive_blocks

SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md", ".markdown"}


@dataclass
class IngestResult:
    document_id: int
    title: str
    pages: int
    chunks: int
    parameters: int
    warnings: list[str] = field(default_factory=list)
    duplicate: bool = False


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _ocr_page(page) -> str:
    try:
        import pytesseract
        from PIL import Image

        import io

        pix = page.get_pixmap(dpi=220)
        image = Image.open(io.BytesIO(pix.tobytes("png")))
        return pytesseract.image_to_string(image)
    except Exception:
        return ""


def extract_pdf_pages(path: Path) -> tuple[list[tuple[int, str]], list[str]]:
    import fitz  # PyMuPDF

    warnings: list[str] = []
    pages: list[tuple[int, str]] = []
    with fitz.open(path) as doc:
        if doc.needs_pass:
            raise ValueError("The PDF is password protected. Remove the password before ingestion.")
        ocr_attempted = False
        for index, page in enumerate(doc, start=1):
            text = page.get_text("text") or ""
            if len(text.strip()) < 30:
                if not ocr_attempted:
                    ocr_attempted = True
                    ocr_text = _ocr_page(page)
                    if ocr_text:
                        text = ocr_text
                        warnings.append("Some pages were scanned; OCR text was used.")
                    else:
                        warnings.append(
                            "Some pages contain little/no machine-readable text. "
                            "Install Tesseract OCR (and pytesseract) to process scanned documents."
                        )
            pages.append((index, text))
    return pages, warnings


def extract_text_pages(path: Path) -> list[tuple[int, str]]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    return [(1, raw)]


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_")
    return cleaned or "document"


class IngestService:
    def __init__(self, db: Database):
        self.db = db
        self.embedder = get_embedder()

    def ingest(self, path: str | Path, title: str, doc_type: str = "udcpr",
               authority: str = "", source_url: str = "", publication_date: str = "",
               version_label: str = "", status: str = "indexed",
               is_authoritative: bool = False, notes: str = "",
               supersedes_id: int | None = None, copy_file: bool = True,
               force: bool = False, extract_parameters: bool = True) -> IngestResult:
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Document not found: {path}")
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise ValueError(
                f"Unsupported document format '{path.suffix}'. Supported: "
                + ", ".join(sorted(SUPPORTED_EXTENSIONS))
            )
        digest = sha256_file(path)
        existing = self.db.find_document_by_sha(digest)
        if existing and not force:
            return IngestResult(
                document_id=int(existing["id"]),
                title=existing["title"],
                pages=int(existing.get("page_count") or 0),
                chunks=len(self.db.list_chunks(int(existing["id"]))),
                parameters=0,
                warnings=["Identical document already ingested; reusing the existing record."],
                duplicate=True,
            )

        stored_path = path
        if copy_file:
            target_dir = config.regulations_dir()
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            target = target_dir / f"{stamp}_{_safe_filename(path.name)}"
            shutil.copy2(path, target)
            stored_path = target

        warnings: list[str] = []
        if path.suffix.lower() == ".pdf":
            pages, page_warnings = extract_pdf_pages(path)
            warnings.extend(page_warnings)
        else:
            pages = extract_text_pages(path)

        full_text = "\n\n".join(text for _, text in pages)
        if not full_text.strip():
            raise ValueError("No text could be extracted from this document.")

        doc_id = self.db.add_document(
            title=title.strip() or path.stem,
            doc_type=doc_type,
            authority=authority,
            source_url=source_url,
            publication_date=publication_date,
            version_label=version_label,
            status=status,
            is_authoritative=1 if is_authoritative else 0,
            file_path=str(stored_path),
            sha256=digest,
            page_count=len(pages),
            supersedes_id=supersedes_id,
            notes=notes,
        )

        chunks = chunk_pages(pages)
        embeddings = self.embedder.embed_many([c.text for c in chunks])
        chunk_ids = self.db.add_chunks(doc_id, [
            {
                "page": chunk.page,
                "chunk_index": chunk.chunk_index,
                "clause": chunk.clause,
                "text": chunk.text,
                "embedding": to_blob(vec),
            }
            for chunk, vec in zip(chunks, embeddings)
        ])

        param_count = 0

        # 1) Explicit curated directives (highest reliability).
        directives: list[dict[str, Any]] = []
        if extract_parameters:
            directives, directive_warnings = parse_directive_blocks(full_text)
            warnings.extend(directive_warnings)
        for record in directives:
            key = record["key"]
            quote = record.get("quote") or ""
            if quote and quote not in full_text:
                warnings.append(
                    f"Quote for '{key}' was not found verbatim in the document; "
                    "the parameter remains unverified."
                )
            page = record.get("page")
            chunk_id = None
            probe = (quote or "")[:80]
            if probe:
                for chunk, cid in zip(chunks, chunk_ids):
                    if probe and probe in chunk.text:
                        chunk_id = cid
                        page = page or chunk.page
                        break
            if page is None and chunks:
                page = chunks[0].page
            self.db.add_parameter(
                document_id=doc_id,
                chunk_id=chunk_id,
                parameter_key=key,
                label=record.get("label") or PARAMETER_DEFINITIONS.get(key, {}).get("label"),
                value_num=record.get("value_num"),
                value_text=record.get("value_text"),
                unit=record.get("unit") or PARAMETER_DEFINITIONS.get(key, {}).get("unit"),
                conditions_json=__import__("json").dumps(record.get("conditions") or {}),
                clause=record.get("clause"),
                page=page,
                quote=quote or None,
                verified=1 if record.get("verified") else 0,
                source_kind=record.get("source_kind") or "directive",
            )
            param_count += 1

        # 2) Conservative heuristic candidates from ordinary prose. Dense
        # consolidated legislation can be indexed for retrieval without
        # turning every numeric mention into a parameter candidate.
        seen: set[tuple[str, float | None]] = set()
        if extract_parameters:
            for chunk, cid in zip(chunks, chunk_ids):
                for candidate in heuristic_parameters(chunk.text, chunk.page, cid, status):
                    key = candidate["parameter_key"]
                    dedupe = (key, candidate["value_num"])
                    if dedupe in seen:
                        continue
                    seen.add(dedupe)
                    self.db.add_parameter(
                        document_id=doc_id,
                        chunk_id=cid,
                        parameter_key=key,
                        label=candidate["label"],
                        value_num=candidate["value_num"],
                        unit=candidate["unit"],
                        conditions_json=__import__("json").dumps(candidate["conditions"]),
                        clause=candidate.get("clause"),
                        page=candidate.get("page"),
                        quote=candidate.get("quote"),
                        verified=0,
                        source_kind="heuristic",
                    )
                    param_count += 1

        if supersedes_id:
            self.db.update_document(supersedes_id, status="superseded")
            warnings.append(
                f"Document {supersedes_id} was explicitly marked superseded by this upload."
            )

        self.db.audit("document_ingested", "document", doc_id,
                      f"{title} ({param_count} parameters, {len(chunks)} chunks)")
        return IngestResult(
            document_id=doc_id,
            title=title,
            pages=len(pages),
            chunks=len(chunks),
            parameters=param_count,
            warnings=warnings,
        )
