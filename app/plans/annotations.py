"""Annotation parsing shared by PDF, OCR and DXF plan readers.

Only explicit labels followed by a value and unit produce a candidate. Every
candidate carries the source line, a confidence and a note; the UI requires
user confirmation before any value reaches a compliance run.
"""

from __future__ import annotations

import re
from typing import Any

NUM = r"(\d{1,7}(?:[.,]\d{1,3})?)"
LEN_UNIT = r"(mm|cm|m\b|meter|metre|meters|metres|ft\b|feet|foot|inch|inches|in\b|\")"
AREA_UNIT = r"(sq\.?\s*ft|sqft|sq\.?\s*met(?:er|re)s?|sq\.?\s*m\b|m2|m²|m\^2)"

LENGTH_TO_M = {
    "mm": 0.001, "cm": 0.01, "m": 1.0, "meter": 1.0, "metre": 1.0,
    "meters": 1.0, "metres": 1.0, "ft": 0.3048, "feet": 0.3048, "foot": 0.3048,
    "inch": 0.0254, "inches": 0.0254, "in": 0.0254, '"': 0.0254,
}
AREA_TO_SQM = {
    "sqft": 0.09290304, "sq.ft": 0.09290304, "sq ft": 0.09290304,
    "sqm": 1.0, "sq.m": 1.0, "sq m": 1.0, "m2": 1.0, "m²": 1.0, "m^2": 1.0,
}


def _num(raw: str) -> float:
    return float(raw.replace(",", "").replace(" ", ""))


def _unit_key(raw: str) -> str:
    return re.sub(r"\s+", "", raw.lower()).replace("²", "2")


def _length(value: float, unit: str) -> float:
    return value * LENGTH_TO_M.get(unit.lower().strip(), 1.0)


def _area(value: float, unit: str) -> float:
    key = _unit_key(unit)
    if key in AREA_TO_SQM:
        return value * AREA_TO_SQM[key]
    if key.startswith("sq"):
        return value * 0.09290304
    return value


def _line_at(text: str, position: int) -> str:
    start = text.rfind("\n", 0, position) + 1
    end = text.find("\n", position)
    if end == -1:
        end = len(text)
    return text[start:end].strip()[:240]


def _candidate(field: str, value: float, unit: str, confidence: float,
               source: str, note: str = "") -> dict[str, Any]:
    return {
        "field": field,
        "value": round(float(value), 3),
        "unit": unit,
        "confidence": confidence,
        "source": source,
        "note": note,
    }


AREA_PATTERNS = [
    ("plot_area", re.compile(
        rf"(?:plot|site)\s*(?:area)?\s*[:\-=]?\s*{NUM}\s*{AREA_UNIT}", re.I), 0.9),
    ("builtup_area", re.compile(
        rf"(?:total\s*)?(?:built[\s-]?up|construction|bua|b\.u\.a\.?)\s*(?:area)?\s*[:\-=]?\s*{NUM}\s*{AREA_UNIT}", re.I), 0.9),
    ("coverage_area", re.compile(
        rf"(?:ground\s*)?coverage\s*(?:area)?\s*[:\-=]?\s*{NUM}\s*{AREA_UNIT}", re.I), 0.85),
]

LENGTH_PATTERNS = [
    ("front_setback", re.compile(
        rf"front\s*(?:setback|margin|open\s*space)\s*[:\-=]?\s*{NUM}\s*{LEN_UNIT}", re.I), 0.85),
    ("rear_setback", re.compile(
        rf"rear\s*(?:setback|margin|open\s*space)\s*[:\-=]?\s*{NUM}\s*{LEN_UNIT}", re.I), 0.85),
    ("side_setback_left", re.compile(
        rf"(?:left\s*side|side\s*left|left)\s*(?:setback|margin|open\s*space)\s*[:\-=]?\s*{NUM}\s*{LEN_UNIT}", re.I), 0.85),
    ("side_setback_right", re.compile(
        rf"(?:right\s*side|side\s*right|right)\s*(?:setback|margin|open\s*space)\s*[:\-=]?\s*{NUM}\s*{LEN_UNIT}", re.I), 0.85),
    ("building_height", re.compile(
        rf"(?:building\s*)?height\s*(?:of\s*building)?\s*[:\-=]?\s*{NUM}\s*{LEN_UNIT}", re.I), 0.85),
    ("road_width", re.compile(
        rf"(?:road\s*width|width\s*of\s*road)\s*[:\-=]?\s*{NUM}\s*{LEN_UNIT}", re.I), 0.9),
    ("road_width", re.compile(
        rf"{NUM}\s*{LEN_UNIT}\s*(?:wide\s*)?(?:approach\s*)?road\b", re.I), 0.75),
]

SIDE_GENERIC = re.compile(
    rf"side\s*(?:setback|margin|open\s*space)\s*[:\-=]?\s*{NUM}\s*{LEN_UNIT}", re.I)

PARKING_PATTERNS = [
    re.compile(rf"parking\s*(?:spaces?|bays?)?\s*[:\-=]?\s*{NUM}\s*(?:nos\.?)?", re.I),
    re.compile(rf"{NUM}\s*(?:nos\.?)?\s*(?:car|four[\s-]?wheeler|4w|two[\s-]?wheeler|parking)\s*(?:spaces?|bays?|nos\.?)?", re.I),
]

FLOOR_WORDS = [
    "ground floor", "first floor", "second floor", "third floor", "fourth floor",
    "fifth floor", "sixth floor", "seventh floor", "eighth floor", "ninth floor",
    "tenth floor", "basement", "stilt", "terrace",
]


def parse_annotations(text: str, source_prefix: str = "") -> dict[str, Any]:
    text = text or ""
    candidates: dict[str, dict[str, Any]] = {}
    dimensions: list[dict[str, Any]] = []
    warnings: list[str] = []

    def add(candidate: dict[str, Any]) -> None:
        field = candidate["field"]
        current = candidates.get(field)
        if current is None or candidate["confidence"] > current["confidence"]:
            candidates[field] = candidate

    for field, pattern, confidence in AREA_PATTERNS:
        for match in pattern.finditer(text):
            try:
                value = _area(_num(match.group(1)), match.group(2))
            except (ValueError, IndexError):
                continue
            add(_candidate(field, value, "sq.m", confidence,
                           f"{source_prefix}{_line_at(text, match.start())}",
                           "Parsed from an explicit area label."))

    for field, pattern, confidence in LENGTH_PATTERNS:
        for match in pattern.finditer(text):
            try:
                value = _length(_num(match.group(1)), match.group(2))
            except (ValueError, IndexError):
                continue
            add(_candidate(field, value, "m", confidence,
                           f"{source_prefix}{_line_at(text, match.start())}",
                           "Parsed from an explicit dimension label."))

    for match in SIDE_GENERIC.finditer(text):
        try:
            value = _length(_num(match.group(1)), match.group(2))
        except (ValueError, IndexError):
            continue
        note = "Generic side setback applied to both sides; confirm orientation."
        for field in ("side_setback_left", "side_setback_right"):
            add(_candidate(field, value, "m", 0.5,
                           f"{source_prefix}{_line_at(text, match.start())}", note))

    # Parking counts: keep the most explicit match.
    for pattern in PARKING_PATTERNS:
        for match in pattern.finditer(text):
            try:
                value = int(_num(match.group(1)))
            except (ValueError, IndexError):
                continue
            if value <= 0 or value > 5000:
                continue
            add(_candidate("parking_provided", value, "spaces", 0.6,
                           f"{source_prefix}{_line_at(text, match.start())}",
                           "Counted from an annotation; verify against the parking layout."))
            break

    # Floors from explicit labels or G+N notation.
    gplus = re.search(r"\bG\s*\+\s*(\d{1,2})\b", text, re.I)
    if gplus:
        floors = int(gplus.group(1)) + 1
        add(_candidate("floors", floors, "floors", 0.85,
                       f"{source_prefix}{_line_at(text, gplus.start())}",
                       "Ground + N interpreted as N+1 floors including ground."))
    else:
        found = sorted({label for label in FLOOR_WORDS if re.search(rf"\b{re.escape(label)}\b", text, re.I)})
        above_ground = [f for f in found if f not in ("basement", "terrace")]
        if len(above_ground) >= 2:
            add(_candidate("floors", len(above_ground), "floors", 0.6,
                           source_prefix + "floor labels: " + ", ".join(found),
                           "Counted from distinct floor labels in the drawing; confirm."))
        elif above_ground:
            warnings.append(
                "Only one above-ground floor label was found; total building floors were not inferred."
            )

    # Collect dimension callouts for review (not applied automatically).
    seen: set[float] = set()
    for match in re.finditer(rf"{NUM}\s*{LEN_UNIT}", text, re.I):
        try:
            metres = _length(_num(match.group(1)), match.group(2))
        except (ValueError, IndexError):
            continue
        if metres <= 0 or metres > 1000:
            continue
        key = round(metres, 2)
        if key in seen:
            continue
        seen.add(key)
        dimensions.append({
            "value_m": key,
            "raw": match.group(0).strip(),
            "source": f"{source_prefix}{_line_at(text, match.start())}",
        })

    return {
        "candidates": list(candidates.values()),
        "dimensions": dimensions[:80],
        "text_length": len(text.strip()),
        "warnings": warnings,
    }
