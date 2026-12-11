from app.models import (
    STATUS_COMPLIANT,
    STATUS_CONFLICT,
    STATUS_INCOMPLETE,
    STATUS_NON_COMPLIANT,
    STATUS_UNABLE,
)
from app.rules.engine import ComplianceEngine, validate_project
from app.services import AppService

from conftest import make_project


def _project(db, **overrides):
    fields = make_project(**overrides)
    project_id = db.create_project(**fields)
    return db.get_project(project_id)


def test_demo_project_is_non_compliant_with_traceable_evidence(seeded):
    db, project_id = seeded
    report = ComplianceEngine(db).run(db.get_project(project_id))
    assert report.overall_status == STATUS_NON_COMPLIANT
    assert report.demo_data_used is True
    assert report.run_id is not None
    fsi = next(r for r in report.results if r.parameter_key == "fsi_permissible")
    assert fsi.status == STATUS_NON_COMPLIANT
    assert fsi.required_value == 1.20
    assert fsi.clause == "5.2"
    assert fsi.page == 12
    assert fsi.document_title
    assert fsi.quote
    assert fsi.evidence


def test_boundary_values_are_compliant(seeded):
    db, _ = seeded
    project = _project(db)  # FSI exactly 1.20, coverage 55%, height 15, parking 6/6
    report = ComplianceEngine(db).run(project, persist=False)
    assert report.overall_status == STATUS_COMPLIANT
    assert all(r.status == STATUS_COMPLIANT for r in report.results), [
        (r.rule_id, r.status, r.proposed_display, r.required_display) for r in report.results
    ]
    assert report.demo_data_used is True


def test_just_over_boundary_is_non_compliant(seeded):
    db, _ = seeded
    project = _project(db, builtup_area=600.5)
    report = ComplianceEngine(db).run(project, persist=False)
    fsi = next(r for r in report.results if r.parameter_key == "fsi_permissible")
    assert fsi.status == STATUS_NON_COMPLIANT
    assert report.overall_status == STATUS_NON_COMPLIANT


def test_missing_building_information_is_incomplete(seeded):
    db, _ = seeded
    project = _project(db, builtup_area=None, parking_provided=None)
    report = ComplianceEngine(db).run(project, persist=False)
    assert report.overall_status == STATUS_INCOMPLETE
    fsi = next(r for r in report.results if r.parameter_key == "fsi_permissible")
    parking = next(r for r in report.results if r.parameter_key == "parking_rate_per_100sqm")
    assert fsi.status == STATUS_INCOMPLETE
    assert parking.status == STATUS_INCOMPLETE
    assert any("built-up" in m for m in report.missing_information)


def test_empty_knowledge_base_cannot_determine_compliance(db):
    project = _project(db)
    report = ComplianceEngine(db).run(project, persist=False)
    assert report.overall_status == STATUS_UNABLE
    assert all(r.status == STATUS_UNABLE for r in report.results)
    assert all(r.document_title is None for r in report.results)
    assert all(r.required_value is None for r in report.results)


def test_require_verified_blocks_demo_evidence(seeded):
    db, _ = seeded
    db.set_setting("require_verified_docs", "true")
    project = _project(db)
    report = ComplianceEngine(db).run(project, persist=False)
    assert report.overall_status == STATUS_UNABLE
    assert all(r.status == STATUS_UNABLE for r in report.results)


def test_conflicting_verified_provisions_are_reported(seeded):
    db, _ = seeded
    doc_id = db.add_document(
        title="Verified conflict source", doc_type="udcpr", status="verified",
        is_authoritative=1, page_count=1,
    )
    for value in (1.05, 1.45):
        db.add_parameter(
            document_id=doc_id, parameter_key="fsi_permissible", value_num=value,
            unit="ratio", conditions_json="{}", verified=1, clause="C-1", page=1,
            quote="Conflicting verified value for testing.",
        )
    project = _project(db)
    report = ComplianceEngine(db).run(project, persist=False)
    fsi = next(r for r in report.results if r.parameter_key == "fsi_permissible")
    assert fsi.status == STATUS_CONFLICT
    assert report.overall_status == STATUS_CONFLICT
    assert report.conflicts


def test_floor_areas_override_total_area(seeded):
    db, _ = seeded
    project = _project(db, builtup_area=600.0)
    db.set_floor_areas(project["id"], [("Ground", 300.0), ("First", 300.0), ("Second", 200.0)])
    report = ComplianceEngine(db).run(db.get_project(project["id"]), db.get_floor_areas(project["id"]),
                                      persist=False)
    fsi = next(r for r in report.results if r.parameter_key == "fsi_permissible")
    assert fsi.proposed_value == 1.6
    assert fsi.status == STATUS_NON_COMPLIANT


def test_persisted_run_can_be_reloaded(seeded):
    db, project_id = seeded
    service = AppService(db)
    report = service.check_project(project_id)
    loaded = service.latest_report(project_id)
    assert loaded is not None
    assert loaded.overall_status == report.overall_status
    assert len(loaded.results) == len(report.results)
    assert loaded.demo_data_used is True
    assert loaded.summary


def test_validate_project_rejects_negative_values():
    errors = validate_project(make_project(plot_area=-1, road_width=-2), require_core=True)
    assert any("Plot area" in e for e in errors)
    assert any("Road width" in e for e in errors)


def test_validate_project_allows_draft_without_core_fields():
    assert validate_project({"name": "Draft"}, require_core=False) == []
