import fitz
import pytest

from app.report.pdf_report import build_report_pdf
from app.rules.engine import ComplianceEngine
from app.services import AppService


def test_report_pdf_is_generated_and_contains_key_sections(seeded, tmp_path):
    db, project_id = seeded
    report = ComplianceEngine(db).run(db.get_project(project_id))
    path = tmp_path / "report.pdf"
    result = build_report_pdf(report, path)
    assert result.exists()
    assert result.stat().st_size > 5000
    with result.open("rb") as handle:
        assert handle.read(5) == b"%PDF-"

    with fitz.open(result) as doc:
        text = "\n".join(page.get_text() for page in doc)
    assert "OVERALL COMPLIANCE STATUS" in text
    assert "NON-COMPLIANT" in text.upper()
    assert "Floor Space Index" in text
    assert "Disclaimer" in text
    assert "Demonstration" in text or "DEMONSTRATION" in text
    assert "Clause 5.2" in text


def test_service_report_generation(seeded, tmp_path):
    db, project_id = seeded
    service = AppService(db)
    report = service.check_project(project_id)
    path = service.generate_report(report, tmp_path / "service_report.pdf")
    assert path.exists()
    assert path.stat().st_size > 5000
