"""Typed domain objects shared by the RAG, rule engine, UI and report layers."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


STATUS_COMPLIANT = "COMPLIANT"
STATUS_NON_COMPLIANT = "NON_COMPLIANT"
STATUS_INCOMPLETE = "INCOMPLETE"
STATUS_UNABLE = "UNABLE_TO_DETERMINE"
STATUS_CONFLICT = "CONFLICT"

RULE_STATUSES = (
    STATUS_COMPLIANT,
    STATUS_NON_COMPLIANT,
    STATUS_INCOMPLETE,
    STATUS_UNABLE,
    STATUS_CONFLICT,
)

STATUS_LABELS = {
    STATUS_COMPLIANT: "Compliant",
    STATUS_NON_COMPLIANT: "Non-compliant",
    STATUS_INCOMPLETE: "Incomplete",
    STATUS_UNABLE: "Unable to determine",
    STATUS_CONFLICT: "Conflicting evidence",
}


@dataclass
class BuildingContext:
    building_type: str = "residential"
    occupancy: str = ""
    local_authority: str = ""
    location: str = ""
    plot_area: float | None = None
    plot_length: float | None = None
    plot_width: float | None = None
    road_width: float | None = None
    floors: int | None = None
    building_height: float | None = None
    builtup_area: float | None = None
    coverage_area: float | None = None
    parking_provided: int | None = None
    front_setback: float | None = None
    side_setback_left: float | None = None
    side_setback_right: float | None = None
    rear_setback: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_project(cls, project: dict[str, Any],
                     floor_areas: list[dict[str, Any]] | None = None) -> "BuildingContext":
        builtup = project.get("builtup_area")
        if floor_areas:
            total = sum(float(f.get("area") or 0) for f in floor_areas)
            if total > 0:
                builtup = total
        return cls(
            building_type=(project.get("building_type") or "residential").lower(),
            occupancy=project.get("occupancy") or "",
            local_authority=project.get("local_authority") or "",
            location=project.get("location") or "",
            plot_area=project.get("plot_area"),
            plot_length=project.get("plot_length"),
            plot_width=project.get("plot_width"),
            road_width=project.get("road_width"),
            floors=project.get("floors"),
            building_height=project.get("building_height"),
            builtup_area=builtup,
            coverage_area=project.get("coverage_area"),
            parking_provided=project.get("parking_provided"),
            front_setback=project.get("front_setback"),
            side_setback_left=project.get("side_setback_left"),
            side_setback_right=project.get("side_setback_right"),
            rear_setback=project.get("rear_setback"),
        )


@dataclass
class RetrievedChunk:
    chunk_id: int
    document_id: int
    document_title: str
    document_status: str
    page: int | None
    clause: str | None
    text: str
    score: float = 0.0
    vector_score: float = 0.0
    keyword_score: float = 0.0

    def citation(self) -> str:
        bits = [self.document_title]
        if self.clause:
            bits.append(f"Clause {self.clause}")
        if self.page:
            bits.append(f"p. {self.page}")
        return ", ".join(bits)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ParameterCandidate:
    id: int
    document_id: int
    document_title: str
    document_status: str
    parameter_key: str
    label: str | None
    value_num: float | None
    value_text: str | None
    unit: str | None
    conditions: dict[str, Any]
    clause: str | None
    page: int | None
    quote: str | None
    verified: bool
    source_kind: str
    authority: str | None = None
    version_label: str | None = None
    publication_date: str | None = None
    source_url: str | None = None
    specificity: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def citation(self) -> str:
        bits = [self.document_title]
        if self.clause:
            bits.append(f"Clause {self.clause}")
        if self.page:
            bits.append(f"p. {self.page}")
        if self.version_label:
            bits.append(self.version_label)
        return ", ".join(bits)


@dataclass
class Resolution:
    """Result of resolving one regulatory parameter against building context."""

    parameter_key: str
    status: str                    # resolved | missing | conflict
    value_num: float | None = None
    value_text: str | None = None
    unit: str | None = None
    candidates: list[ParameterCandidate] = field(default_factory=list)
    used: ParameterCandidate | None = None
    conflicting: list[ParameterCandidate] = field(default_factory=list)
    note: str = ""
    demo_only: bool = False

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["used"] = self.used.to_dict() if self.used else None
        data["candidates"] = [c.to_dict() for c in self.candidates]
        data["conflicting"] = [c.to_dict() for c in self.conflicting]
        return data


@dataclass
class RuleResult:
    rule_id: str
    title: str
    status: str
    parameter_key: str
    proposed_value: float | None = None
    proposed_display: str = ""
    required_value: float | None = None
    required_display: str = ""
    comparison: str = ""
    unit: str = ""
    clause: str | None = None
    page: int | None = None
    document_id: int | None = None
    document_title: str | None = None
    document_status: str | None = None
    document_version: str | None = None
    quote: str | None = None
    explanation: str = ""
    corrective: str = ""
    missing: list[str] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    demo: bool = False
    mandatory: bool = True
    conditions: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ComplianceReport:
    project: dict[str, Any]
    context: dict[str, Any]
    results: list[RuleResult]
    overall_status: str
    summary: str
    missing_information: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    engine_version: str = "1.0.0"
    explanation_mode: str = "template"
    demo_data_used: bool = False
    run_id: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "project": self.project,
            "context": self.context,
            "results": [r.to_dict() for r in self.results],
            "overall_status": self.overall_status,
            "summary": self.summary,
            "missing_information": self.missing_information,
            "conflicts": self.conflicts,
            "engine_version": self.engine_version,
            "explanation_mode": self.explanation_mode,
            "demo_data_used": self.demo_data_used,
            "run_id": self.run_id,
        }

    def counts(self) -> dict[str, int]:
        out = {s: 0 for s in RULE_STATUSES}
        for r in self.results:
            out[r.status] = out.get(r.status, 0) + 1
        return out


def overall_status(results: list[RuleResult]) -> str:
    """Aggregate rule statuses conservatively.

    Any violation makes the project non-compliant. Otherwise any unresolved
    mandatory rule blocks a 'compliant' verdict. Only a fully resolved, fully
    compliant set earns COMPLIANT.
    """
    if any(r.status == STATUS_NON_COMPLIANT for r in results):
        return STATUS_NON_COMPLIANT
    if any(r.status == STATUS_CONFLICT for r in results):
        return STATUS_CONFLICT
    if any(r.status == STATUS_INCOMPLETE for r in results):
        return STATUS_INCOMPLETE
    if any(r.status == STATUS_UNABLE for r in results):
        return STATUS_UNABLE
    return STATUS_COMPLIANT
