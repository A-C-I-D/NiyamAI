"""Free-text building description parsing.

Regex extraction works offline and is always available. When an LLM is
configured it can improve recall, but every extracted value is returned as a
*candidate* for the user to confirm in the UI. Nothing is silently applied.
"""

from __future__ import annotations

import json
import re
from typing import Any

from .llm import LLMClient

FIELD_LABELS = {
    "name": "Project name",
    "building_type": "Building type",
    "plot_area": "Plot area (sq.m)",
    "plot_length": "Plot length (m)",
    "plot_width": "Plot width (m)",
    "road_width": "Road width (m)",
    "floors": "Number of floors",
    "building_height": "Building height (m)",
    "builtup_area": "Total built-up area (sq.m)",
    "coverage_area": "Ground coverage area (sq.m)",
    "parking_provided": "Parking spaces provided",
    "front_setback": "Front setback (m)",
    "side_setback_left": "Left side setback (m)",
    "side_setback_right": "Right side setback (m)",
    "rear_setback": "Rear setback (m)",
    "local_authority": "Local authority",
    "location": "Location",
}

NUMERIC_FIELDS = {
    "plot_area", "plot_length", "plot_width", "road_width", "floors",
    "building_height", "builtup_area", "coverage_area", "parking_provided",
    "front_setback", "side_setback_left", "side_setback_right", "rear_setback",
}

WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
}


def _word_or_digit(raw: str) -> float | None:
    raw = (raw or "").strip().lower()
    if raw in WORD_NUMBERS:
        return float(WORD_NUMBERS[raw])
    try:
        return _num(raw)
    except ValueError:
        return None


def _num(raw: str) -> float:
    return float(raw.replace(",", "").strip())


def _search(pattern: str, text: str, flags: int = re.I) -> float | None:
    match = re.search(pattern, text, flags)
    if not match:
        return None
    try:
        return _num(match.group(1))
    except (ValueError, IndexError):
        return None


def regex_extract(text: str) -> dict[str, Any]:
    lower = text.lower()
    fields: dict[str, Any] = {}
    confidence: dict[str, float] = {}
    notes: list[str] = []

    for label, keywords in (
        ("residential", ("residential", "apartment", "housing", "dwelling")),
        ("commercial", ("commercial", "office", "retail", "shop", "mall", "hotel")),
        ("industrial", ("industrial", "factory", "warehouse", "manufacturing")),
        ("mixed-use", ("mixed use", "mixed-use", "residential cum commercial")),
    ):
        if any(word in lower for word in keywords):
            fields["building_type"] = label
            confidence["building_type"] = 0.85
            break

    value = _search(r"(\d+(?:\.\d+)?)\s*(?:sq\.?\s*m|square\s*met(?:er|re)s?|m2|m²)\s*(?:plot|site)?", text)
    if value is None:
        value = _search(r"plot[^.\n]{0,30}?(\d+(?:\.\d+)?)\s*(?:sq\.?\s*m|square\s*met(?:er|re)s?|m2|m²)", text)
    if value is not None:
        fields["plot_area"] = value
        confidence["plot_area"] = 0.8

    value = _search(r"road[^.\n]{0,30}?(\d+(?:\.\d+)?)\s*(?:m|meter|metre)\b", text)
    if value is None:
        value = _search(r"(\d+(?:\.\d+)?)\s*(?:m|meter|metre)[^.\n]{0,20}?(?:wide\s+)?road", text)
    if value is not None:
        fields["road_width"] = value
        confidence["road_width"] = 0.8

    floors = _search(r"(?:ground|g)\s*\+\s*(\d+)", text)
    if floors is not None:
        fields["floors"] = int(floors) + 1
        confidence["floors"] = 0.85
        notes.append("'Ground + N' was interpreted as N+1 floors including the ground floor.")
    else:
        match = re.search(
            r"\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\d+)\s*"
            r"(?:floors?|storeys?|stories|levels?)\b", text, re.I)
        value = _word_or_digit(match.group(1)) if match else None
        if value is not None:
            fields["floors"] = int(value)
            confidence["floors"] = 0.8

    value = _search(r"(?:built[\s-]?up|construction|total\s+floor)\s*area[^.\n]{0,30}?(\d+(?:\.\d+)?)", text)
    if value is None:
        value = _search(r"(\d+(?:\.\d+)?)\s*(?:sq\.?\s*m|square\s*met(?:er|re)s?|m2|m²)[^.\n]{0,25}?built", text)
    if value is not None:
        fields["builtup_area"] = value
        confidence["builtup_area"] = 0.75

    value = _search(r"height[^.\n]{0,25}?(\d+(?:\.\d+)?)\s*(?:m|meter|metre)\b", text)
    if value is not None:
        fields["building_height"] = value
        confidence["building_height"] = 0.75

    value = _search(r"(\d+)\s*(?:car\s+)?(?:parking\s+)?(?:spaces?|bays?|cars?)", text)
    if value is None:
        value = _search(r"(?:car\s*)?parking[^.\n]{0,20}?(\d+)", text)
    if value is not None:
        fields["parking_provided"] = int(value)
        confidence["parking_provided"] = 0.7

    value = _search(r"front\s*(?:setback|open\s*space)[^.\n]{0,20}?(\d+(?:\.\d+)?)", text)
    if value is not None:
        fields["front_setback"] = value
        confidence["front_setback"] = 0.75
    value = _search(r"rear\s*(?:setback|open\s*space)[^.\n]{0,20}?(\d+(?:\.\d+)?)", text)
    if value is not None:
        fields["rear_setback"] = value
        confidence["rear_setback"] = 0.75
    value = _search(r"side\s*(?:setback|open\s*space)[^.\n]{0,20}?(\d+(?:\.\d+)?)", text)
    if value is not None:
        fields["side_setback_left"] = value
        fields["side_setback_right"] = value
        confidence["side_setback_left"] = 0.55
        confidence["side_setback_right"] = 0.55
        notes.append("A single side setback was detected and applied to both sides; please verify.")

    match = re.search(r"(?:in|at)\s+([A-Z][A-Za-z .-]{2,40}?)(?:,|\.|$)", text)
    if match:
        fields["location"] = match.group(1).strip()
        confidence["location"] = 0.4

    for authority in (
        "Pune Municipal Corporation", "Mumbai Municipal Corporation", "BMC", "PMC",
        "Pimpri-Chinchwad Municipal Corporation", "Nashik Municipal Corporation",
        "Nagpur Municipal Corporation", "Thane Municipal Corporation",
    ):
        if authority.lower() in lower:
            fields["local_authority"] = authority
            confidence["local_authority"] = 0.9
            break

    if fields:
        fields["name"] = fields.get("name") or "Imported project"
    return {"fields": fields, "confidence": confidence, "notes": notes, "method": "regex"}


LLM_SYSTEM = (
    "Extract building parameters from the user's description. Return ONLY JSON with "
    "two keys: 'fields' and 'confidence'. Allowed field names: "
    + ", ".join(FIELD_LABELS)
    + ". Use numbers in metres/square metres, integers for floors and parking. "
    "Use null/omit any field that is not explicitly stated. Never guess a value. "
    "confidence maps field names to 0..1. Also include 'notes' (array of strings) "
    "for ambiguities. building_type must be one of residential, commercial, industrial, mixed-use."
)


def extract_building_info(text: str, llm: LLMClient | None = None) -> dict[str, Any]:
    base = regex_extract(text)
    if llm is None or not llm.available:
        return base

    try:
        data = llm.extract_json(LLM_SYSTEM, text)
    except Exception:
        base["notes"].append("LLM parsing was unavailable; regex extraction was used.")
        return base

    llm_fields = data.get("fields") if isinstance(data.get("fields"), dict) else {}
    llm_conf = data.get("confidence") if isinstance(data.get("confidence"), dict) else {}
    merged = dict(base["fields"])
    confidence = dict(base["confidence"])
    for key, value in llm_fields.items():
        if key not in FIELD_LABELS or value in (None, ""):
            continue
        if key in NUMERIC_FIELDS:
            try:
                value = float(str(value).replace(",", ""))
            except ValueError:
                continue
            if key in ("floors", "parking_provided"):
                value = int(value)
        if key == "building_type":
            value = str(value).lower().strip()
            if value not in ("residential", "commercial", "industrial", "mixed-use"):
                continue
        merged[key] = value
        try:
            confidence[key] = max(float(confidence.get(key, 0)), float(llm_conf.get(key, 0.7)))
        except (TypeError, ValueError):
            confidence[key] = max(float(confidence.get(key, 0)), 0.7)

    notes = list(base["notes"])
    for note in data.get("notes", []) if isinstance(data.get("notes"), list) else []:
        if note and str(note) not in notes:
            notes.append(str(note))
    if llm_fields:
        notes.append("Values were merged from the configured LLM; review every field before saving.")
    return {"fields": merged, "confidence": confidence, "notes": notes, "method": "regex+llm"}


def missing_fields(fields: dict[str, Any]) -> list[str]:
    required = ["plot_area", "road_width", "building_type"]
    return [FIELD_LABELS.get(k, k) for k in required if fields.get(k) in (None, "")]
