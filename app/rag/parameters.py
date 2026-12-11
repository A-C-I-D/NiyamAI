"""Regulatory parameter extraction, storage and context-aware resolution.

Two principles are enforced here:

1. Numeric regulatory values live in the database, tied to a source document,
   clause, page and verbatim quote -- never in rule code.
2. When evidence is missing, unverified or contradictory, resolution returns
   that fact instead of inventing a value.
"""

from __future__ import annotations

import json
import re
from typing import Any

from ..db import Database
from ..models import BuildingContext, ParameterCandidate, Resolution

# Parameter catalogue shared by ingestion, the rule engine and the admin UI.
PARAMETER_DEFINITIONS: dict[str, dict[str, str]] = {
    "fsi_permissible": {
        "label": "Permissible Floor Space Index (FSI)",
        "unit": "ratio",
        "topic": "permissible FSI floor space index basic FSI residential commercial plot road width",
    },
    "ground_coverage_permissible": {
        "label": "Permissible ground coverage",
        "unit": "%",
        "topic": "permissible ground coverage percentage plot area building footprint",
    },
    "front_setback_min": {
        "label": "Minimum front setback / front open space",
        "unit": "m",
        "topic": "minimum front setback open space road width building height",
    },
    "side_setback_min": {
        "label": "Minimum side setback / side open space",
        "unit": "m",
        "topic": "minimum side setback open space building height",
    },
    "rear_setback_min": {
        "label": "Minimum rear setback / rear open space",
        "unit": "m",
        "topic": "minimum rear setback open space building height",
    },
    "building_height_max": {
        "label": "Maximum permissible building height",
        "unit": "m",
        "topic": "maximum permissible building height road width floors",
    },
    "road_width_min": {
        "label": "Minimum road width for development permission",
        "unit": "m",
        "topic": "minimum road width development permission approach road",
    },
    "parking_rate_per_100sqm": {
        "label": "Parking requirement per 100 sq.m of floor area",
        "unit": "spaces/100 sq.m",
        "topic": "parking requirement car spaces per 100 square metre built up area",
    },
    "min_plot_area_for_development": {
        "label": "Minimum plot area for development",
        "unit": "sq.m",
        "topic": "minimum plot area development permission sub division",
    },
    "max_floors": {
        "label": "Maximum number of floors",
        "unit": "floors",
        "topic": "maximum number of floors storeys building height",
    },
}

RESERVED_KEYS = {
    "key", "label", "value", "value_num", "value_text", "unit", "clause", "page",
    "quote", "conditions", "conditions_json", "building_types", "source_kind",
    "verified", "priority",
}

NUMERIC_CONDITION_KEYS = {
    "min_road_width", "max_road_width", "min_plot_area", "max_plot_area",
    "min_height", "max_height", "min_floors", "max_floors",
}

TEXT_CONDITION_KEYS = {"authority", "occupancy"}

DIRECTIVE_RE = re.compile(r":::\s*parameter\s*\n(.*?)\n\s*:::", re.S | re.I)


# --------------------------------------------------------------------- parsing
def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _coerce(value: str) -> Any:
    value = _unquote(value)
    try:
        return float(value) if "." in value else int(value)
    except ValueError:
        return value


def parse_directive_blocks(text: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Parse explicit ``:::parameter`` blocks from a structured extract.

    This is the reliable path used for curated extracts. Each block carries its
    own clause, page and verbatim quote, so every value remains traceable.
    """
    records: list[dict[str, Any]] = []
    warnings: list[str] = []
    for match in DIRECTIVE_RE.finditer(text or ""):
        block = match.group(1)
        data: dict[str, Any] = {}
        conditions: dict[str, Any] = {}
        for raw_line in block.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or ":" not in line:
                continue
            key, value = line.split(":", 1)
            key = key.strip().lower()
            value = value.strip()
            if key == "conditions_json":
                try:
                    conditions.update(json.loads(value))
                except json.JSONDecodeError:
                    warnings.append(f"Invalid conditions_json in parameter block: {value[:60]}")
                continue
            if key in ("key", "label", "unit", "clause", "quote", "value_text", "source_kind"):
                data[key] = _unquote(value)
            elif key == "page":
                try:
                    data["page"] = int(value)
                except ValueError:
                    warnings.append(f"Invalid page value '{value}' in parameter block")
            elif key == "value":
                try:
                    data["value_num"] = float(value)
                except ValueError:
                    data["value_text"] = _unquote(value)
            elif key == "verified":
                data["verified"] = _unquote(value).lower() in ("1", "true", "yes")
            elif key == "priority":
                try:
                    conditions["priority"] = int(value)
                except ValueError:
                    pass
            elif key == "building_types":
                conditions["building_types"] = [
                    part.strip().lower() for part in _unquote(value).split(",") if part.strip()
                ]
            elif key in NUMERIC_CONDITION_KEYS:
                try:
                    conditions[key] = float(value)
                except ValueError:
                    warnings.append(f"Invalid numeric condition {key}: {value}")
            elif key in TEXT_CONDITION_KEYS:
                conditions[key] = _unquote(value)
            elif key not in RESERVED_KEYS:
                conditions[key] = _coerce(value)

        if not data.get("key"):
            warnings.append("Skipped parameter block without a key")
            continue
        if data["key"] not in PARAMETER_DEFINITIONS:
            warnings.append(f"Unknown parameter key '{data['key']}' (kept, but no rule uses it)")
        data["conditions"] = conditions
        data.setdefault("source_kind", "directive")
        data.setdefault("verified", False)
        records.append(data)
    return records, warnings


HEURISTIC_PATTERNS: list[tuple[str, re.Pattern, str]] = [
    ("fsi_permissible", re.compile(
        r"permissible\s+(?:basic\s+)?(?:FSI|floor\s+space\s+index)[^.\n]{0,90}?(\d+(?:\.\d+)?)", re.I), "ratio"),
    ("ground_coverage_permissible", re.compile(
        r"(?:ground\s+)?coverage[^.\n]{0,90}?(\d+(?:\.\d+)?)\s*%", re.I), "%"),
    ("road_width_min", re.compile(
        r"minimum\s+(?:approach\s+)?road\s+width[^.\n]{0,70}?(\d+(?:\.\d+)?)\s*(?:m|meter|metre)", re.I), "m"),
    ("front_setback_min", re.compile(
        r"front\s+(?:open\s+space|setback)[^.\n]{0,80}?(\d+(?:\.\d+)?)\s*(?:m|meter|metre)", re.I), "m"),
    ("side_setback_min", re.compile(
        r"side\s+(?:open\s+space|setback)[^.\n]{0,80}?(\d+(?:\.\d+)?)\s*(?:m|meter|metre)", re.I), "m"),
    ("rear_setback_min", re.compile(
        r"rear\s+(?:open\s+space|setback)[^.\n]{0,80}?(\d+(?:\.\d+)?)\s*(?:m|meter|metre)", re.I), "m"),
    ("building_height_max", re.compile(
        r"(?:maximum|permissible)\s+(?:building\s+)?height[^.\n]{0,70}?(\d+(?:\.\d+)?)\s*(?:m|meter|metre)", re.I), "m"),
    ("parking_rate_per_100sqm", re.compile(
        r"(\d+(?:\.\d+)?)\s*(?:car\s+)?(?:parking\s+)?spaces?[^.\n]{0,50}?per\s+(\d+(?:\.\d+)?)\s*(?:sq\.?\s*m|square\s*metre|square\s*meter)", re.I), "spaces/100 sq.m"),
]


def heuristic_parameters(text: str, page: int | None, chunk_id: int | None,
                         document_status: str) -> list[dict[str, Any]]:
    """Conservative candidate extraction from ordinary PDF prose.

    Candidates are always unverified and must be confirmed by an administrator
    against the source page before they can drive a verified compliance result.
    """
    out: list[dict[str, Any]] = []
    for key, pattern, unit in HEURISTIC_PATTERNS:
        for match in pattern.finditer(text or ""):
            value = None
            if key == "parking_rate_per_100sqm":
                spaces, area = match.group(1), match.group(2)
                try:
                    value = float(spaces) / (float(area) / 100.0)
                except (ValueError, ZeroDivisionError):
                    continue
            else:
                try:
                    value = float(match.group(1))
                except (ValueError, IndexError):
                    continue
            quote = text[max(0, match.start() - 40): match.end() + 40].replace("\n", " ").strip()
            lower = quote.lower()
            building_types: list[str] = []
            for bt in ("residential", "commercial", "industrial", "mixed"):
                if bt in lower:
                    building_types.append(bt)
            conditions: dict[str, Any] = {}
            if building_types:
                conditions["building_types"] = building_types
            out.append({
                "parameter_key": key,
                "label": PARAMETER_DEFINITIONS.get(key, {}).get("label", key),
                "value_num": value,
                "unit": unit,
                "conditions": conditions,
                "clause": None,
                "page": page,
                "quote": quote,
                "verified": False,
                "source_kind": "heuristic",
                "chunk_id": chunk_id,
                "document_status": document_status,
            })
    return out


# ------------------------------------------------------------------- resolution
def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "verified")


def _candidate_from_row(row: dict[str, Any]) -> ParameterCandidate:
    try:
        conditions = json.loads(row.get("conditions_json") or "{}")
    except json.JSONDecodeError:
        conditions = {}
    verified = _as_bool(row.get("verified")) or (row.get("document_status") == "verified") \
        or bool(row.get("is_authoritative"))
    return ParameterCandidate(
        id=int(row["id"]),
        document_id=int(row["document_id"]),
        document_title=row.get("document_title") or "Untitled",
        document_status=row.get("document_status") or "indexed",
        parameter_key=row["parameter_key"],
        label=row.get("label"),
        value_num=row.get("value_num"),
        value_text=row.get("value_text"),
        unit=row.get("unit"),
        conditions=conditions,
        clause=row.get("clause"),
        page=row.get("page"),
        quote=row.get("quote"),
        verified=verified,
        source_kind=row.get("source_kind") or "manual",
        authority=row.get("authority"),
        version_label=row.get("version_label"),
        publication_date=row.get("publication_date"),
        source_url=row.get("source_url"),
        specificity=sum(1 for k in conditions if k in NUMERIC_CONDITION_KEYS
                        or k in TEXT_CONDITION_KEYS or k == "building_types"),
    )


def condition_matches(conditions: dict[str, Any], ctx: BuildingContext) -> bool:
    if not conditions:
        return True
    types = conditions.get("building_types")
    if types:
        if isinstance(types, str):
            types = [types]
        types = [str(t).lower() for t in types]
        if "all" not in types and ctx.building_type.lower() not in types:
            return False
    checks = [
        ("min_road_width", ctx.road_width, lambda a, b: a >= b),
        ("max_road_width", ctx.road_width, lambda a, b: a <= b),
        ("min_plot_area", ctx.plot_area, lambda a, b: a >= b),
        ("max_plot_area", ctx.plot_area, lambda a, b: a <= b),
        ("min_height", ctx.building_height, lambda a, b: a >= b),
        ("max_height", ctx.building_height, lambda a, b: a <= b),
        ("min_floors", ctx.floors, lambda a, b: a >= b),
        ("max_floors", ctx.floors, lambda a, b: a <= b),
    ]
    for key, actual, compare in checks:
        if key in conditions:
            if actual is None:
                return False
            try:
                if not compare(float(actual), float(conditions[key])):
                    return False
            except (TypeError, ValueError):
                return False
    if "authority" in conditions and conditions["authority"]:
        if not ctx.local_authority:
            return False
        if str(conditions["authority"]).lower() not in ctx.local_authority.lower():
            return False
    if "occupancy" in conditions and conditions["occupancy"]:
        if str(conditions["occupancy"]).lower() not in (ctx.occupancy or "").lower():
            return False
    return True


class ParameterResolver:
    def __init__(self, db: Database):
        self.db = db

    def _settings(self) -> tuple[bool, bool]:
        require_verified = str(self.db.get_setting("require_verified_docs", "false")).lower() == "true"
        allow_demo = str(self.db.get_setting("allow_demo_data", "true")).lower() == "true"
        return require_verified, allow_demo

    def resolve(self, parameter_key: str, ctx: BuildingContext) -> Resolution:
        require_verified, allow_demo = self._settings()
        rows = self.db.list_parameters(parameter_key, active_only=True)
        candidates = [_candidate_from_row(r) for r in rows]

        # Curated evidence (explicit directives or manually verified entries) always
        # outranks heuristic prose extraction. Once a key has curated evidence,
        # heuristics for that key are ignored entirely so they cannot broaden the
        # applicability conditions of a real provision.
        has_curated = any(c.source_kind in ("directive", "manual") for c in candidates)
        if has_curated:
            candidates = [c for c in candidates if c.source_kind != "heuristic"]

        matching = [c for c in candidates if condition_matches(c.conditions, ctx)]

        if not matching:
            return Resolution(
                parameter_key=parameter_key,
                status="missing",
                note=("No regulatory parameter was found for this parameter under the "
                      "submitted building conditions."),
            )

        verified = [c for c in matching if c.verified]
        if require_verified:
            pool = verified
            if not pool:
                return Resolution(
                    parameter_key=parameter_key,
                    status="missing",
                    candidates=matching,
                    note=("Verified regulatory evidence is required by the current settings, "
                          "but only unverified/demonstration evidence is available."),
                )
            demo_only = False
        elif verified:
            pool = verified
            demo_only = False
        else:
            if not allow_demo:
                return Resolution(
                    parameter_key=parameter_key,
                    status="missing",
                    candidates=matching,
                    note=("Only demonstration/unverified evidence is available and the "
                          "application is configured to reject it."),
                )
            pool = matching
            demo_only = True

        max_spec = max(c.specificity for c in pool)
        top = [c for c in pool if c.specificity == max_spec]
        source_priority = {"directive": 0, "manual": 1, "heuristic": 2}
        top.sort(key=lambda c: (
            0 if c.verified else 1,
            -c.specificity,
            source_priority.get(c.source_kind, 3),
            0 if c.clause else 1,
            0 if c.quote else 1,
            c.id,
        ))

        values = {round(float(c.value_num), 6) for c in top if c.value_num is not None}
        units = {c.unit for c in top if c.unit}
        if len(values) > 1 or len(units) > 1:
            return Resolution(
                parameter_key=parameter_key,
                status="conflict",
                candidates=matching,
                conflicting=top,
                note=("Multiple applicable provisions give different values for the same "
                      "building conditions. Manual regulatory verification is required."),
                demo_only=demo_only,
            )

        used = top[0]
        if used.value_num is None:
            return Resolution(
                parameter_key=parameter_key,
                status="missing",
                candidates=matching,
                note="The retrieved provision has no numeric value that can be applied.",
                demo_only=demo_only,
            )

        return Resolution(
            parameter_key=parameter_key,
            status="resolved",
            value_num=float(used.value_num),
            value_text=used.value_text,
            unit=used.unit,
            candidates=matching,
            used=used,
            demo_only=demo_only,
        )

    def resolve_all(self, ctx: BuildingContext, keys: list[str] | None = None) -> dict[str, Resolution]:
        keys = keys or list(PARAMETER_DEFINITIONS)
        return {key: self.resolve(key, ctx) for key in keys}

    def add_manual_parameter(self, document_id: int, parameter_key: str, value_num: float | None,
                             unit: str | None, clause: str | None, page: int | None,
                             quote: str | None, conditions: dict[str, Any] | None = None,
                             label: str | None = None, verified: bool = False,
                             value_text: str | None = None) -> int:
        return self.db.add_parameter(
            document_id=document_id,
            parameter_key=parameter_key,
            label=label or PARAMETER_DEFINITIONS.get(parameter_key, {}).get("label"),
            value_num=value_num,
            value_text=value_text,
            unit=unit or PARAMETER_DEFINITIONS.get(parameter_key, {}).get("unit"),
            conditions_json=json.dumps(conditions or {}),
            clause=clause,
            page=page,
            quote=quote,
            verified=1 if verified else 0,
            source_kind="manual",
        )
