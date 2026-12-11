"""PDF building-plan reading."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .annotations import parse_annotations


def analyze_pdf(path: Path) -> dict[str, Any]:
    import fitz  # PyMuPDF

    warnings: list[str] = []
    texts: list[str] = []
    page_count = 0
    with fitz.open(path) as doc:
        page_count = len(doc)
        for index, page in enumerate(doc, start=1):
            text = page.get_text("text") or ""
            if len(text.strip()) < 20:
                warnings.append(
                    f"Page {index} has little machine-readable text; it may be a scanned image."
                )
            texts.append(text)
    combined = "\n\n".join(texts)
    parsed = parse_annotations(combined, source_prefix="PDF text: ")
    warnings.extend(parsed["warnings"])
    if parsed["text_length"] < 20:
        warnings.append(
            "No usable text was found in the PDF. Export the plan from CAD with text, "
            "or use the image/OCR path if Tesseract is installed."
        )
    return {
        "method": "pdf-text",
        "candidates": parsed["candidates"],
        "dimensions": parsed["dimensions"],
        "warnings": warnings,
        "raw": {"pages": page_count, "text_length": parsed["text_length"]},
    }
