"""Regression checks for abstention on unlabeled public floor-plan drawings.

These drawings do not contain a site-plan boundary/access schedule. Inferring
plot area or road width from their architectural floor-plan geometry would be
unsafe, so the analyzer must keep those fields empty.
"""

from pathlib import Path

import pytest

from app.plans.analyze import analyze_plan


ROOT = Path(__file__).resolve().parents[1]
REFERENCE_DXFS = [
    ("residential-5-bedroom-22x13m.dxf", {22.0, 13.0}),
    ("multipurpose-hall-24x15m.dxf", {24.5, 15.5}),
    ("car-showroom-30x20m.dxf", {30.5, 20.25}),
]


@pytest.mark.parametrize(("filename", "known_dimensions_m"), REFERENCE_DXFS)
def test_public_floor_plan_reads_block_dimensions_but_does_not_guess_site_fields(
    filename, known_dimensions_m
):
    path = ROOT / "test-plans" / filename
    if not path.exists():
        pytest.skip(f"Reference plan is not present: {filename}")

    extraction = analyze_plan(path)
    fields = extraction.candidate_map()

    assert "plot_area" not in fields
    assert "road_width" not in fields
    assert "front_setback" not in fields
    assert "rear_setback" not in fields
    if filename == "residential-5-bedroom-22x13m.dxf":
        assert "floors" not in fields
    dimensions = {round(item["value_m"], 2) for item in extraction.dimensions}
    assert known_dimensions_m <= dimensions
