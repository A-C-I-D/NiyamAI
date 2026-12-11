"""Plan-analysis orchestrator."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .dxf_plan import analyze_dwg, analyze_dxf
from .image_plan import analyze_image, ocr_available
from .pdf_plan import analyze_pdf

PDF_EXT = {".pdf"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
DXF_EXT = {".dxf"}
DWG_EXT = {".dwg"}
SUPPORTED = PDF_EXT | IMAGE_EXT | DXF_EXT | DWG_EXT


@dataclass
class PlanExtraction:
    source_file: str
    method: str
    candidates: list[dict[str, Any]] = field(default_factory=list)
    dimensions: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_file": self.source_file,
            "method": self.method,
            "candidates": self.candidates,
            "dimensions": self.dimensions,
            "warnings": self.warnings,
            "raw": self.raw,
        }

    def candidate_map(self) -> dict[str, dict[str, Any]]:
        return {c["field"]: c for c in self.candidates}


def analyze_plan(path: str | Path) -> PlanExtraction:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Plan file not found: {path}")
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED:
        raise ValueError(
            f"Unsupported plan format '{suffix}'. Supported: "
            + ", ".join(sorted(SUPPORTED))
        )

    if suffix in PDF_EXT:
        data = analyze_pdf(path)
    elif suffix in IMAGE_EXT:
        data = analyze_image(path)
    elif suffix in DXF_EXT:
        data = analyze_dxf(path)
    else:
        data = analyze_dwg(path)

    extraction = PlanExtraction(
        source_file=str(path),
        method=data.get("method", "unknown"),
        candidates=data.get("candidates", []),
        dimensions=data.get("dimensions", []),
        warnings=data.get("warnings", []),
        raw=data.get("raw", {}),
    )
    # Stable ordering: highest confidence first.
    extraction.candidates.sort(key=lambda c: (-float(c.get("confidence", 0)), c.get("field", "")))
    return extraction


def extraction_capabilities() -> dict[str, Any]:
    return {
        "pdf": True,
        "images": True,
        "ocr": ocr_available(),
        "dxf": True,
        "dwg": "requires ODA File Converter or a sibling DXF",
    }
