"""DXF/DWG building-plan analysis with ezdxf.

Geometry is only converted to candidates when the drawing declares its units
($INSUNITS). When units are unknown, geometry-derived areas/lengths are omitted
and only explicit text annotations are used -- no silent unit assumptions.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterable, Iterator

from .annotations import parse_annotations

UNIT_SCALE_TO_M = {
    1: 0.0254,   # inches
    2: 0.3048,   # feet
    4: 0.001,    # millimetres
    5: 0.01,     # centimetres
    6: 1.0,      # metres
}

PLOT_HINTS = ("plot", "site", "boundary", "property")
BUILDING_HINTS = ("building", "bldg", "footprint", "structure", "block")
ROAD_HINTS = ("road", "street", "approach")
PARKING_HINTS = ("park", "vehicle", "car")


def _polygon_area(points: list[tuple[float, float]]) -> float:
    if len(points) < 3:
        return 0.0
    total = 0.0
    for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]):
        total += x1 * y2 - x2 * y1
    return abs(total) / 2.0


def _bbox(points: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def _expanded_entities(entities: Iterable[Any], depth: int = 0,
                       ancestors: frozenset[str] = frozenset()) -> Iterator[Any]:
    """Yield modelspace entities and transformed entities inside INSERT blocks."""
    for entity in entities:
        yield entity
        if entity.dxftype() != "INSERT" or depth >= 8:
            continue
        try:
            block_name = str(entity.dxf.name)
            if block_name in ancestors:
                continue
            yield from _expanded_entities(
                entity.virtual_entities(), depth + 1, ancestors | {block_name})
        except Exception:
            # Keep the INSERT itself available for diagnostics even when a
            # damaged or unsupported nested block cannot be expanded.
            continue


def _closed_polygons(entities: Iterable[Any]) -> list[dict[str, Any]]:
    polygons: list[dict[str, Any]] = []
    for entity in entities:
        kind = entity.dxftype()
        points: list[tuple[float, float]] = []
        closed = False
        try:
            if kind == "LWPOLYLINE":
                points = [(float(p[0]), float(p[1])) for p in entity.get_points("xy")]
                closed = bool(entity.closed)
            elif kind == "POLYLINE":
                points = [(float(v.dxf.location.x), float(v.dxf.location.y))
                          for v in entity.vertices]
                closed = bool(entity.is_closed)
        except Exception:
            continue
        if len(points) < 3:
            continue
        if not closed and points[0] == points[-1]:
            closed = True
        if not closed:
            continue
        area = _polygon_area(points)
        if area <= 1e-6:
            continue
        polygons.append({
            "layer": (entity.dxf.layer or "").lower(),
            "area": area,
            "bbox": _bbox(points),
            "points": len(points),
        })
    return polygons


def _pick(polygons: list[dict[str, Any]], hints: tuple[str, ...]) -> dict[str, Any] | None:
    matches = [p for p in polygons if any(h in p["layer"] for h in hints)]
    pool = matches or []
    return max(pool, key=lambda p: p["area"]) if pool else None


def analyze_dxf(path: Path) -> dict[str, Any]:
    import ezdxf

    warnings: list[str] = []
    doc = ezdxf.readfile(str(path))
    msp = doc.modelspace()

    units = int(doc.header.get("$INSUNITS", 0) or 0)
    scale = UNIT_SCALE_TO_M.get(units)
    if scale is None:
        warnings.append(
            "The DXF does not declare drawing units ($INSUNITS). Geometry-derived areas and "
            "lengths were skipped; only explicit text annotations are reported. Set drawing "
            "units in CAD and re-export for full geometric extraction."
        )

    texts: list[str] = []
    parking_blocks = 0
    layers: dict[str, int] = {}
    dimension_annotations: list[tuple[float, str]] = []
    entities = list(_expanded_entities(msp))
    for entity in entities:
        layer = (entity.dxf.layer or "").lower()
        layers[layer] = layers.get(layer, 0) + 1
        kind = entity.dxftype()
        try:
            if kind == "TEXT":
                texts.append(entity.dxf.text)
                raw = entity.dxf.text
            elif kind == "MTEXT":
                texts.append(entity.plain_text())
                raw = entity.plain_text()
            elif kind == "DIMENSION":
                measurement = float(entity.get_measurement())
                if measurement > 0:
                    dimension_annotations.append((measurement, "DXF dimension entity"))
            else:
                raw = ""
            if kind in ("TEXT", "MTEXT") and any(h in layer for h in ("dim", "dimension")):
                match = re.fullmatch(r"\s*([\d,]+(?:\.\d+)?)\s*", raw)
                if match:
                    value = float(match.group(1).replace(",", ""))
                    if value > 0:
                        dimension_annotations.append((value, f"DXF dimension text on layer '{layer}'"))
            if kind == "INSERT" and any(h in layer for h in PARKING_HINTS):
                parking_blocks += 1
        except Exception:
            continue

    annotation_text = "\n".join(texts)
    parsed = parse_annotations(annotation_text, source_prefix="DXF text: ")
    warnings.extend(parsed["warnings"])
    candidates: dict[str, dict[str, Any]] = {
        c["field"]: c for c in parsed["candidates"]
    }

    polygons = _closed_polygons(entities)
    plot = _pick(polygons, PLOT_HINTS)
    building = _pick(polygons, BUILDING_HINTS)
    road = _pick(polygons, ROAD_HINTS)

    def add(field: str, value: float, unit: str, confidence: float, source: str, note: str = "") -> None:
        current = candidates.get(field)
        candidate = {
            "field": field, "value": round(float(value), 3), "unit": unit,
            "confidence": confidence, "source": source, "note": note,
        }
        if current is None or confidence > current["confidence"]:
            candidates[field] = candidate

    if scale is not None and plot:
        area = plot["area"] * scale * scale
        x0, y0, x1, y1 = plot["bbox"]
        width = (x1 - x0) * scale
        length = (y1 - y0) * scale
        add("plot_area", area, "sq.m", 0.7, f"DXF closed polyline on layer '{plot['layer']}'",
            "Computed from a closed plot-boundary polyline.")
        add("plot_width", min(width, length), "m", 0.55,
            f"DXF plot boundary bbox ({width:.2f} x {length:.2f})",
            "Longer bbox side assigned to plot length; confirm orientation.")
        add("plot_length", max(width, length), "m", 0.55,
            f"DXF plot boundary bbox ({width:.2f} x {length:.2f})",
            "Longer bbox side assigned to plot length; confirm orientation.")

        if building:
            footprint = building["area"] * scale * scale
            add("coverage_area", footprint, "sq.m", 0.65,
                f"DXF closed polyline on layer '{building['layer']}'",
                "Ground-floor footprint computed from a closed polyline.")
            bx0, by0, bx1, by1 = building["bbox"]
            margins = {
                "bottom": (by0 - y0) * scale,
                "top": (y1 - by1) * scale,
                "left": (bx0 - x0) * scale,
                "right": (x1 - bx1) * scale,
            }
            add("front_setback", margins["bottom"], "m", 0.4,
                f"DXF bbox margin bottom={margins['bottom']:.2f} m",
                "Orientation inferred from drawing coordinates; verify front side.")
            add("rear_setback", margins["top"], "m", 0.4,
                f"DXF bbox margin top={margins['top']:.2f} m",
                "Orientation inferred from drawing coordinates; verify rear side.")
            add("side_setback_left", margins["left"], "m", 0.4,
                f"DXF bbox margin left={margins['left']:.2f} m",
                "Measured from bounding boxes, not offset lines; verify.")
            add("side_setback_right", margins["right"], "m", 0.4,
                f"DXF bbox margin right={margins['right']:.2f} m",
                "Measured from bounding boxes, not offset lines; verify.")

        if road:
            rx0, ry0, rx1, ry1 = road["bbox"]
            road_width = min(rx1 - rx0, ry1 - ry0) * scale
            add("road_width", road_width, "m", 0.45,
                f"DXF road layer '{road['layer']}' bbox",
                "Short bbox side treated as road width; verify against the road edge lines.")

    if parking_blocks:
        add("parking_provided", parking_blocks, "spaces", 0.5,
            f"{parking_blocks} block insert(s) on parking layers",
            "Counted from CAD block inserts; verify against the parking layout.")

    if dimension_annotations and scale is not None:
        converted: dict[float, str] = {}
        for raw_value, source in dimension_annotations:
            metres = round(raw_value * scale, 3)
            if metres > 0:
                converted.setdefault(metres, source)
        warnings.append(
            f"{len(converted)} unique CAD dimension annotations were found; "
            "they are listed for review and are not mapped to project fields."
        )
    else:
        converted = {}

    if not candidates:
        warnings.append("No reliable building information could be extracted from this DXF.")

    return {
        "method": "dxf",
        "candidates": list(candidates.values()),
        "dimensions": [{"value_m": value, "raw": f"{value} m", "source": source}
                       for value, source in sorted(converted.items())[:80]],
        "warnings": warnings,
        "raw": {
            "units_code": units,
            "unit_scale_to_m": scale,
            "layers": layers,
            "polygons": len(polygons),
            "dimension_entities": sum(e.dxftype() == "DIMENSION" for e in entities),
            "dimension_annotations": len(dimension_annotations),
            "parking_blocks": parking_blocks,
        },
    }


def analyze_dwg(path: Path) -> dict[str, Any]:
    # Preferred: a converted DXF sitting next to the DWG.
    sibling = path.with_suffix(".dxf")
    if sibling.exists():
        result = analyze_dxf(sibling)
        result["warnings"] = [
            f"Using the DXF file found next to the DWG: {sibling.name}. "
            "Confirm it matches the current drawing revision."
        ] + result["warnings"]
        result["method"] = "dwg-via-dxf"
        return result

    # Optional: ODA File Converter through ezdxf.
    try:
        from ezdxf.addons import odafc

        if odafc.is_installed():
            temp = path.with_suffix(".niyamai.dxf")
            odafc.convert(str(path), str(temp))
            try:
                result = analyze_dxf(temp)
            finally:
                try:
                    temp.unlink()
                except OSError:
                    pass
            result["method"] = "dwg-via-oda"
            result["warnings"] = ["Converted with the ODA File Converter."] + result["warnings"]
            return result
    except Exception as exc:  # pragma: no cover - environment dependent
        detail = str(exc)
    else:
        detail = "ODA File Converter is not installed."

    return {
        "method": "dwg-unsupported",
        "candidates": [],
        "dimensions": [],
        "warnings": [
            "Direct DWG reading is not available. Convert the DWG to DXF (for example with "
            "the free ODA File Converter) and upload the DXF, or place a same-name DXF "
            "next to the DWG. No measurements were guessed.",
            f"Details: {detail}",
        ],
        "raw": {},
    }
