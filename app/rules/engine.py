"""Deterministic compliance rule engine.

The engine owns every numerical verdict. It resolves regulatory values from
the knowledge base (via ParameterResolver), evaluates comparisons, records
evidence and produces structured results. The LLM may only enrich explanation
text afterwards.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from .. import config
from ..db import Database
from ..models import (
    BuildingContext,
    ComplianceReport,
    Resolution,
    RuleResult,
    STATUS_COMPLIANT,
    STATUS_CONFLICT,
    STATUS_INCOMPLETE,
    STATUS_NON_COMPLIANT,
    STATUS_UNABLE,
    STATUS_LABELS,
    overall_status,
)
from ..rag.llm import LLMClient
from ..rag.parameters import PARAMETER_DEFINITIONS, ParameterResolver
from ..rag.retriever import Retriever

DEFINITIONS_PATH = Path(__file__).with_name("definitions.json")
EPSILON = 1e-9

FIELD_LABELS = {
    "plot_area": "plot area",
    "plot_length": "plot length",
    "plot_width": "plot width",
    "road_width": "road width",
    "floors": "number of floors",
    "building_height": "building height",
    "builtup_area": "total built-up area",
    "coverage_area": "ground coverage area",
    "parking_provided": "parking spaces provided",
    "front_setback": "front setback",
    "side_setback_left": "left side setback",
    "side_setback_right": "right side setback",
    "rear_setback": "rear setback",
}


def load_definitions(path: Path | None = None) -> dict[str, Any]:
    with (path or DEFINITIONS_PATH).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def fmt(value: float | None, unit: str) -> str:
    if value is None:
        return "not available"
    if unit == "ratio":
        return f"{value:.3f}"
    if unit == "%":
        return f"{value:.2f}%"
    if unit == "spaces":
        return f"{value:.0f} spaces"
    if unit == "m":
        return f"{value:.2f} m"
    if unit == "sq.m":
        return f"{value:.2f} sq.m"
    return f"{value:g} {unit}".strip()


class ComplianceEngine:
    def __init__(self, db: Database, retriever: Retriever | None = None,
                 llm: LLMClient | None = None, definitions: dict[str, Any] | None = None):
        self.db = db
        self.retriever = retriever or Retriever(db)
        self.llm = llm or LLMClient.from_db(db)
        self.definitions = definitions or load_definitions()

    # ------------------------------------------------------------------ helpers
    def _explanation_mode(self) -> str:
        return str(self.db.get_setting("explanation_mode", "template") or "template").lower()

    def _proposed_values(self, ctx: BuildingContext) -> dict[str, float | None]:
        plot = ctx.plot_area
        total = ctx.builtup_area
        coverage = ctx.coverage_area
        sides = [v for v in (ctx.side_setback_left, ctx.side_setback_right) if v is not None]
        return {
            "proposed_fsi": (total / plot) if total is not None and plot else None,
            "coverage_pct": (coverage / plot * 100.0) if coverage is not None and plot else None,
            "front_setback": ctx.front_setback,
            "side_setback": min(sides) if len(sides) == 2 else None,
            "rear_setback": ctx.rear_setback,
            "building_height": ctx.building_height,
            "road_width": ctx.road_width,
            "parking_provided": ctx.parking_provided,
            "plot_area": ctx.plot_area,
            "floors": ctx.floors,
        }

    def _missing_inputs(self, rule: dict[str, Any], ctx: BuildingContext) -> list[str]:
        missing = []
        for key in rule.get("required_inputs", []):
            if getattr(ctx, key, None) in (None, ""):
                missing.append(FIELD_LABELS.get(key, key))
        return missing

    def _citation(self, resolution: Resolution) -> str:
        if not resolution.used:
            return "no source available"
        used = resolution.used
        bits = [used.document_title]
        if used.clause:
            bits.append(f"Clause {used.clause}")
        if used.page:
            bits.append(f"p. {used.page}")
        if used.version_label:
            bits.append(used.version_label)
        return ", ".join(bits)

    def _evidence(self, resolution: Resolution, rule: dict[str, Any],
                  context: BuildingContext) -> list[dict[str, Any]]:
        evidence: list[dict[str, Any]] = []
        if resolution.used:
            used = resolution.used
            evidence.append({
                "kind": "parameter",
                "document_id": used.document_id,
                "document_title": used.document_title,
                "document_status": used.document_status,
                "clause": used.clause,
                "page": used.page,
                "quote": used.quote,
                "value": used.value_num,
                "unit": used.unit,
                "verified": used.verified,
                "version": used.version_label,
                "source_url": used.source_url,
            })
        for candidate in resolution.conflicting:
            evidence.append({
                "kind": "conflict",
                "document_id": candidate.document_id,
                "document_title": candidate.document_title,
                "document_status": candidate.document_status,
                "clause": candidate.clause,
                "page": candidate.page,
                "quote": candidate.quote,
                "value": candidate.value_num,
                "unit": candidate.unit,
                "verified": candidate.verified,
                "version": candidate.version_label,
                "source_url": candidate.source_url,
            })
        try:
            chunks = self.retriever.search(
                rule.get("topic_query", rule["title"]),
                top_k=3,
                active_only=True,
            )
        except Exception:
            chunks = []
        for chunk in chunks:
            evidence.append({
                "kind": "chunk",
                "document_id": chunk.document_id,
                "document_title": chunk.document_title,
                "document_status": chunk.document_status,
                "clause": chunk.clause,
                "page": chunk.page,
                "text": chunk.text,
            })
        return evidence

    def _corrective(self, rule: dict[str, Any], proposed: float | None,
                    required: float | None, ctx: BuildingContext) -> str:
        base = rule.get("corrective", "")
        if proposed is None or required is None:
            return base
        comparison = rule["comparison"]
        if comparison == "max" and proposed > required:
            if rule["parameter_key"] == "fsi_permissible" and ctx.plot_area:
                excess = (proposed - required) * ctx.plot_area
                return base + f" Excess floor area is approximately {excess:.1f} sq.m."
            if rule["parameter_key"] == "ground_coverage_permissible" and ctx.plot_area:
                excess = (proposed - required) / 100.0 * ctx.plot_area
                return base + f" The footprint should reduce by approximately {excess:.1f} sq.m."
            if rule["parameter_key"] == "building_height_max":
                return base + f" The height exceeds the limit by approximately {proposed - required:.2f} m."
        if comparison == "min" and proposed < required:
            if rule["parameter_key"] in ("front_setback_min", "side_setback_min", "rear_setback_min"):
                return base + f" The shortfall is approximately {required - proposed:.2f} m."
            if rule["parameter_key"] == "road_width_min":
                return base + f" The road is approximately {required - proposed:.2f} m narrower than required."
        if comparison == "parking" and proposed < required:
            return base + f" Approximately {math.ceil(required - proposed)} additional spaces are needed."
        return base

    def _template_explanation(self, rule: dict[str, Any], status: str,
                              proposed_display: str, required_display: str,
                              resolution: Resolution, missing: list[str]) -> str:
        citation = self._citation(resolution)
        if status == STATUS_COMPLIANT:
            return (f"The proposed value of {proposed_display} satisfies the applicable "
                    f"requirement of {required_display} ({citation}).")
        if status == STATUS_NON_COMPLIANT:
            verb = "exceeds" if rule["comparison"] == "max" else "is below"
            return (f"The proposed value of {proposed_display} {verb} the applicable "
                    f"requirement of {required_display} ({citation}).")
        if status == STATUS_INCOMPLETE:
            return ("Unable to complete this check because required building information is missing: "
                    + ", ".join(missing) + ". No compliance conclusion is drawn.")
        if status == STATUS_CONFLICT:
            clauses = "; ".join(c.citation() for c in resolution.conflicting) or "multiple sources"
            return ("Conflicting applicable provisions were retrieved (" + clauses + "). "
                    "The conflict must be resolved by a qualified professional before compliance "
                    "can be determined.")
        return ("Unable to determine compliance because sufficient verified regulatory evidence is "
                "unavailable for " + rule["title"].lower() + ". " + (resolution.note or ""))

    # ---------------------------------------------------------------------- run
    def run(self, project: dict[str, Any], floor_areas: list[dict[str, Any]] | None = None,
            persist: bool = True) -> ComplianceReport:
        ctx = BuildingContext.from_project(project, floor_areas)
        proposed = self._proposed_values(ctx)
        mode = self._explanation_mode()
        results: list[RuleResult] = []
        llm_calls = 0

        for rule in self.definitions.get("rules", []):
            key = rule["parameter_key"]
            unit = rule.get("unit", "")
            resolution = ParameterResolver(self.db).resolve(key, ctx)
            missing = self._missing_inputs(rule, ctx)
            evidence = self._evidence(resolution, rule, ctx)
            required = resolution.value_num if resolution.status == "resolved" else None

            proposed_value = proposed.get(rule.get("proposed", ""))
            required_display = fmt(required, unit)
            proposed_display = fmt(proposed_value, unit)

            if resolution.status == "conflict":
                status = STATUS_CONFLICT
                required_display = "conflicting values"
            elif resolution.status == "missing":
                status = STATUS_UNABLE
                required_display = "no verified value available"
            elif missing:
                status = STATUS_INCOMPLETE
            elif proposed_value is None:
                status = STATUS_INCOMPLETE
            else:
                if rule["comparison"] == "parking":
                    rate = float(required or 0)
                    area = ctx.builtup_area or 0
                    required_spaces = math.ceil(area / 100.0 * rate - EPSILON)
                    required = float(required_spaces)
                    required_display = (f"{required_spaces} spaces (rate {rate:g} per 100 sq.m "
                                        f"x {area:g} sq.m)")
                    proposed_display = f"{int(proposed_value)} spaces"
                    ok = proposed_value + EPSILON >= required
                elif rule["comparison"] == "max":
                    ok = proposed_value <= required + EPSILON
                else:
                    ok = proposed_value + EPSILON >= required
                status = STATUS_COMPLIANT if ok else STATUS_NON_COMPLIANT

            if rule["comparison"] == "parking" and resolution.status == "resolved" and required is not None:
                # Ensure required display is populated for incomplete/conflict paths too.
                if status in (STATUS_INCOMPLETE, STATUS_CONFLICT):
                    rate = float(resolution.value_num or 0)
                    area = ctx.builtup_area or 0
                    if area:
                        required_display = f"{math.ceil(area / 100.0 * rate - EPSILON)} spaces"

            if status == STATUS_INCOMPLETE:
                required_display = required_display if resolution.status == "resolved" else "unavailable"
            if status == STATUS_UNABLE:
                proposed_display = proposed_display if proposed_value is not None else "not provided"

            explanation = self._template_explanation(
                rule, status, proposed_display, required_display, resolution, missing)

            demo = resolution.demo_only or (
                resolution.used is not None and resolution.used.document_status == "demo")
            corrective = self._corrective(rule, proposed_value, required, ctx) if status == STATUS_NON_COMPLIANT else ""
            if status == STATUS_UNABLE:
                corrective = ("Provide the missing verified regulatory source (upload the applicable "
                              "official UDCPR clause and confirm its extracted parameter) before "
                              "concluding compliance.")

            result = RuleResult(
                rule_id=rule["id"],
                title=rule["title"],
                status=status,
                parameter_key=key,
                proposed_value=proposed_value,
                proposed_display=proposed_display,
                required_value=required,
                required_display=required_display,
                comparison=rule["comparison"],
                unit=unit,
                clause=resolution.used.clause if resolution.used else None,
                page=resolution.used.page if resolution.used else None,
                document_id=resolution.used.document_id if resolution.used else None,
                document_title=resolution.used.document_title if resolution.used else None,
                document_status=resolution.used.document_status if resolution.used else None,
                document_version=resolution.used.version_label if resolution.used else None,
                quote=resolution.used.quote if resolution.used else None,
                explanation=explanation,
                corrective=corrective,
                missing=missing,
                evidence=evidence,
                demo=demo,
                mandatory=bool(rule.get("mandatory", True)),
                conditions=resolution.used.conditions if resolution.used else {},
            )

            if mode == "ai" and self.llm.available and llm_calls < 4 and status in (
                    STATUS_NON_COMPLIANT, STATUS_UNABLE, STATUS_CONFLICT):
                ai_text = self.llm.explain_compliance(result.to_dict(), ctx.to_dict())
                if ai_text:
                    result.explanation = result.explanation + " AI explanation (grounded on cited evidence): " + ai_text
                    llm_calls += 1

            results.append(result)

        status = overall_status(results)
        counts = {s: sum(1 for r in results if r.status == s) for s in STATUS_LABELS}
        missing_information = sorted({m for r in results for m in r.missing})
        conflicts = [f"{r.rule_id}: {r.title}" for r in results if r.status == STATUS_CONFLICT]
        demo_used = any(r.demo for r in results)

        summary_bits = []
        for key, label in (
            (STATUS_COMPLIANT, "compliant"),
            (STATUS_NON_COMPLIANT, "non-compliant"),
            (STATUS_INCOMPLETE, "incomplete"),
            (STATUS_UNABLE, "unable to determine"),
            (STATUS_CONFLICT, "conflicting"),
        ):
            if counts.get(key):
                summary_bits.append(f"{counts[key]} {label}")
        summary = (f"Overall status: {STATUS_LABELS[status]}. "
                   + ", ".join(summary_bits) + ".")
        if demo_used:
            summary += (" Demonstration/unverified regulatory data was used. "
                        "Results are for evaluation only and must not be used for statutory approval.")
        if status != STATUS_COMPLIANT:
            summary += " The project cannot be certified compliant on the available evidence."

        report = ComplianceReport(
            project=project,
            context=ctx.to_dict(),
            results=results,
            overall_status=status,
            summary=summary,
            missing_information=missing_information,
            conflicts=conflicts,
            engine_version=self.definitions.get("engine_version", "1.0.0"),
            explanation_mode=mode,
            demo_data_used=demo_used,
        )

        if persist and project.get("id"):
            run_id = self.db.save_run(
                project_id=int(project["id"]),
                overall_status=status,
                engine_version=report.engine_version,
                explanation_mode=mode,
                results=[r.to_dict() for r in results],
                context=ctx.to_dict(),
                summary=summary,
                missing=missing_information,
                conflicts=conflicts,
                demo_used=demo_used,
            )
            report.run_id = run_id
        return report


def validate_project(project: dict[str, Any], require_core: bool = True) -> list[str]:
    """Lightweight validation. Draft projects may omit core fields."""
    errors: list[str] = []
    if not (project.get("name") or "").strip():
        errors.append("Project name is required.")
    if require_core and project.get("plot_area") in (None, 0, ""):
        errors.append("Plot area must be greater than zero.")
    if require_core and project.get("road_width") in (None, 0, ""):
        errors.append("Road width is required for development checks.")
    for field, label in (
        ("plot_area", "Plot area"), ("plot_length", "Plot length"), ("plot_width", "Plot width"),
        ("road_width", "Road width"), ("building_height", "Building height"),
        ("builtup_area", "Built-up area"), ("coverage_area", "Coverage area"),
        ("front_setback", "Front setback"), ("rear_setback", "Rear setback"),
        ("side_setback_left", "Left side setback"), ("side_setback_right", "Right side setback"),
    ):
        value = project.get(field)
        if value is not None and value != "":
            try:
                if float(value) < 0:
                    errors.append(f"{label} cannot be negative.")
            except (TypeError, ValueError):
                errors.append(f"{label} must be numeric.")
    if project.get("floors") not in (None, ""):
        try:
            if int(project["floors"]) < 1:
                errors.append("Number of floors must be at least 1.")
        except (TypeError, ValueError):
            errors.append("Number of floors must be a whole number.")
    return errors
