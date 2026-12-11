"""Image/OCR building-plan reading.

OCR is optional. If Tesseract/pytesseract is unavailable, the module returns a
clear warning and no candidates -- it never guesses measurements from pixels.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from .annotations import parse_annotations


def ocr_available() -> bool:
    try:
        import pytesseract  # noqa: F401
        from PIL import Image  # noqa: F401
    except Exception:
        return False
    cmd = os.environ.get("TESSERACT_CMD")
    if cmd:
        try:
            import pytesseract
            pytesseract.pytesseract.tesseract_cmd = cmd
        except Exception:
            return False
    try:
        import pytesseract
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def analyze_image(path: Path) -> dict[str, Any]:
    warnings: list[str] = []
    if not ocr_available():
        return {
            "method": "image-ocr-unavailable",
            "candidates": [],
            "dimensions": [],
            "warnings": [
                "OCR is not available. Install the Tesseract OCR binary and pytesseract, "
                "or export the plan as a text-based PDF/DXF. No measurements were guessed."
            ],
            "raw": {},
        }

    import cv2
    import numpy as np
    import pytesseract
    from PIL import Image

    cmd = os.environ.get("TESSERACT_CMD")
    if cmd:
        pytesseract.pytesseract.tesseract_cmd = cmd

    image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if image is None:
        return {
            "method": "image-ocr",
            "candidates": [],
            "dimensions": [],
            "warnings": ["The image could not be decoded."],
            "raw": {},
        }

    # Upscale small drawings, denoise and binarise for OCR.
    height, width = image.shape[:2]
    if max(height, width) < 2200:
        scale = 2200 / max(height, width)
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        warnings.append(f"Image was upscaled {scale:.1f}x for OCR.")
    denoised = cv2.fastNlMeansDenoising(image, h=12)
    _, binary = cv2.threshold(denoised, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    text = pytesseract.image_to_string(Image.fromarray(binary), config="--psm 11")
    if len(text.strip()) < 20:
        text = pytesseract.image_to_string(Image.fromarray(denoised), config="--psm 6")

    parsed = parse_annotations(text, source_prefix="OCR: ")
    warnings.extend(parsed["warnings"])
    if parsed["text_length"] < 20:
        warnings.append("OCR produced too little text to extract reliable information.")
    else:
        warnings.append(
            "OCR text is probabilistic. Confirm every extracted value against the drawing."
        )
    return {
        "method": "image-ocr",
        "candidates": parsed["candidates"],
        "dimensions": parsed["dimensions"],
        "warnings": warnings,
        "raw": {"text_length": parsed["text_length"], "ocr_text": text[:8000]},
    }
