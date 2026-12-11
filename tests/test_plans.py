from pathlib import Path

import pytest

from app.plans.analyze import analyze_plan
from app.sample_plan import create_sample_dxf
from app.services import AppService


def test_sample_dxf_extraction(tmp_path):
    path = create_sample_dxf(tmp_path / "sample.dxf")
    extraction = analyze_plan(path)
    assert extraction.method == "dxf"
    fields = extraction.candidate_map()
    assert fields["plot_area"]["value"] == pytest.approx(500.0, abs=0.5)
    assert fields["coverage_area"]["value"] == pytest.approx(320.0, abs=0.5)
    assert fields["road_width"]["value"] == pytest.approx(15.0, abs=0.1)
    assert fields["parking_provided"]["value"] == 6
    assert fields["floors"]["value"] == 4
    assert fields["plot_length"]["value"] == pytest.approx(25.0, abs=0.1)
    assert fields["plot_width"]["value"] == pytest.approx(20.0, abs=0.1)
    # Every candidate must be reviewable.
    for candidate in extraction.candidates:
        assert candidate["confidence"] > 0
        assert candidate["source"]


def test_pdf_text_plan_extraction(tmp_path):
    import fitz

    path = tmp_path / "plan.pdf"
    doc = fitz.open()
    page = doc.new_page()
    text = (
        "PLOT AREA 500 SQ.M\n"
        "GROUND COVERAGE AREA 320 SQ.M\n"
        "TOTAL BUILT UP AREA 900 SQ.M\n"
        "ROAD WIDTH 15 M\n"
        "FRONT SETBACK 3 M\n"
        "REAR SETBACK 2 M\n"
        "SIDE SETBACK 2 M\n"
        "BUILDING HEIGHT 12 M\n"
        "G+3\n"
        "PARKING 6 NOS\n"
    )
    page.insert_textbox(fitz.Rect(50, 50, 550, 700), text, fontsize=11)
    doc.save(path)
    doc.close()

    extraction = analyze_plan(path)
    assert extraction.method == "pdf-text"
    fields = extraction.candidate_map()
    assert fields["plot_area"]["value"] == pytest.approx(500.0)
    assert fields["coverage_area"]["value"] == pytest.approx(320.0)
    assert fields["builtup_area"]["value"] == pytest.approx(900.0)
    assert fields["road_width"]["value"] == pytest.approx(15.0)
    assert fields["front_setback"]["value"] == pytest.approx(3.0)
    assert fields["building_height"]["value"] == pytest.approx(12.0)
    assert fields["floors"]["value"] == 4
    assert fields["parking_provided"]["value"] == 6


def test_image_without_ocr_never_guesses(tmp_path):
    from PIL import Image

    path = tmp_path / "plan.png"
    Image.new("RGB", (400, 300), "white").save(path)
    extraction = analyze_plan(path)
    assert extraction.method in ("image-ocr", "image-ocr-unavailable")
    if extraction.method == "image-ocr-unavailable":
        assert extraction.candidates == []
        assert extraction.warnings


def test_dwg_without_converter_returns_instructions(tmp_path):
    path = tmp_path / "plan.dwg"
    path.write_bytes(b"not a real dwg")
    extraction = analyze_plan(path)
    assert extraction.method == "dwg-unsupported"
    assert extraction.candidates == []
    assert any("DXF" in warning for warning in extraction.warnings)


def test_unsupported_format_raises(tmp_path):
    path = tmp_path / "plan.xyz"
    path.write_text("x")
    with pytest.raises(ValueError):
        analyze_plan(path)


def test_apply_plan_candidates_updates_project(db):
    project_id = db.create_project(name="P", building_type="residential")
    service = AppService(db)
    applied = service.apply_plan_candidates(project_id, [
        {"field": "plot_area", "value": 500},
        {"field": "floors", "value": 4.0},
        {"field": "not_a_field", "value": 1},
    ])
    assert "plot_area" in applied and "floors" in applied
    project = db.get_project(project_id)
    assert project["plot_area"] == 500.0
    assert project["floors"] == 4
