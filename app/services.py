"""Application services used by both the desktop UI and the CLI."""

from __future__ import annotations

from dataclasses import fields as dataclass_fields
from pathlib import Path
from typing import Any

from .db import Database
from .models import ComplianceReport, RuleResult
from .plans.analyze import PlanExtraction, analyze_plan
from .rag.ingest import IngestResult, IngestService
from .report.pdf_report import build_report_pdf
from .rules.engine import ComplianceEngine, validate_project

PROJECT_COLUMNS = {
    "name", "description", "building_type", "occupancy", "location", "local_authority",
    "plot_area", "plot_length", "plot_width", "road_width", "floors", "building_height",
    "builtup_area", "coverage_area", "parking_provided", "front_setback",
    "side_setback_left", "side_setback_right", "rear_setback",
}

INT_FIELDS = {"floors", "parking_provided"}


def report_from_run(run: dict[str, Any], project: dict[str, Any]) -> ComplianceReport:
    allowed = {f.name for f in dataclass_fields(RuleResult)}
    results = []
    for item in run.get("results", []):
        payload = {k: v for k, v in item.items() if k in allowed}
        results.append(RuleResult(**payload))
    return ComplianceReport(
        project=project,
        context=run.get("context", {}),
        results=results,
        overall_status=run.get("overall_status", "UNABLE_TO_DETERMINE"),
        summary=run.get("summary", ""),
        missing_information=run.get("missing_information", []),
        conflicts=run.get("conflicts", []),
        engine_version=run.get("engine_version", "1.0.0"),
        explanation_mode=run.get("explanation_mode", "template"),
        demo_data_used=run.get("demo_data_used", False),
        run_id=run.get("id"),
    )


class AppService:
    def __init__(self, db: Database):
        self.db = db

    # ------------------------------------------------------------------ checks
    def check_project(self, project_id: int, persist: bool = True) -> ComplianceReport:
        project = self.db.get_project(project_id)
        if not project:
            raise ValueError(f"Project {project_id} was not found.")
        floor_areas = self.db.get_floor_areas(project_id)
        engine = ComplianceEngine(self.db)
        report = engine.run(project, floor_areas, persist=persist)
        self.db.audit("compliance_run", "project", project_id,
                      f"{report.overall_status} ({len(report.results)} rules)")
        return report

    def latest_report(self, project_id: int) -> ComplianceReport | None:
        run = self.db.latest_run(project_id)
        if not run:
            return None
        project = self.db.get_project(project_id)
        if not project:
            return None
        report = report_from_run(run, project)
        # Stored runs persist summary fields alongside results.
        summary = run.get("summary")
        if summary:
            report.summary = summary
        return report

    def get_run_report(self, run_id: int) -> ComplianceReport:
        run = self.db.get_run(run_id)
        if not run:
            raise ValueError(f"Run {run_id} was not found.")
        project = self.db.get_project(int(run["project_id"]))
        if not project:
            raise ValueError("The project for this run no longer exists.")
        return report_from_run(run, project)

    def generate_report(self, report: ComplianceReport, path: str | Path | None = None) -> Path:
        path = build_report_pdf(report, path)
        if report.project.get("id"):
            self.db.audit("report_generated", "project", int(report.project["id"]), str(path))
        return path

    # --------------------------------------------------------------- ingestion
    def ingest_document(self, payload: dict[str, Any]) -> IngestResult:
        service = IngestService(self.db)
        return service.ingest(**payload)

    # ---------------------------------------------------------------- projects
    def create_project(self, fields: dict[str, Any],
                       floor_areas: list[tuple[str, float]] | None = None) -> int:
        errors = validate_project(fields)
        if errors:
            raise ValueError("; ".join(errors))
        clean = {k: v for k, v in fields.items() if k in PROJECT_COLUMNS}
        project_id = self.db.create_project(**clean)
        if floor_areas:
            self.db.set_floor_areas(project_id, floor_areas)
        self.db.audit("project_created", "project", project_id, clean.get("name"))
        return project_id

    def update_project(self, project_id: int, fields: dict[str, Any],
                       floor_areas: list[tuple[str, float]] | None = None) -> None:
        errors = validate_project(fields)
        if errors:
            raise ValueError("; ".join(errors))
        clean = {k: v for k, v in fields.items() if k in PROJECT_COLUMNS}
        self.db.update_project(project_id, **clean)
        if floor_areas is not None:
            self.db.set_floor_areas(project_id, floor_areas)
        self.db.audit("project_updated", "project", project_id, clean.get("name"))

    # ------------------------------------------------------------ plan analysis
    def analyze_plan(self, path: str | Path) -> PlanExtraction:
        return analyze_plan(path)

    def apply_plan_candidates(self, project_id: int,
                              candidates: list[dict[str, Any]]) -> list[str]:
        project = self.db.get_project(project_id)
        if not project:
            raise ValueError("Select a project before applying extracted values.")
        updates: dict[str, Any] = {}
        applied: list[str] = []
        for candidate in candidates:
            field = candidate.get("field")
            if field not in PROJECT_COLUMNS:
                continue
            raw = candidate.get("value")
            if raw in (None, ""):
                continue
            try:
                value = float(raw)
            except (TypeError, ValueError):
                continue
            if field in INT_FIELDS:
                value = int(value)
            updates[field] = value
            applied.append(field)
        if updates:
            self.db.update_project(project_id, **updates)
            self.db.audit("plan_values_applied", "project", project_id, ", ".join(sorted(applied)))
        return applied
