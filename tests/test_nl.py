from app.rag.nl_extract import extract_building_info, missing_fields


def test_nl_extraction_core_fields():
    text = (
        "Residential building on a 500 square meter plot facing a 15 m wide road, with four "
        "floors, built-up area 800 sq.m, height 12 m, parking 6, front setback 2.5 m, "
        "side setback 1.5 m, rear setback 2 m."
    )
    result = extract_building_info(text)
    fields = result["fields"]
    assert fields["building_type"] == "residential"
    assert fields["plot_area"] == 500.0
    assert fields["road_width"] == 15.0
    assert fields["floors"] == 4
    assert fields["builtup_area"] == 800.0
    assert fields["building_height"] == 12.0
    assert fields["parking_provided"] == 6
    assert fields["front_setback"] == 2.5
    assert fields["side_setback_left"] == 1.5
    assert fields["side_setback_right"] == 1.5
    assert fields["rear_setback"] == 2.0
    assert result["method"] == "regex"


def test_nl_ground_plus_notation():
    result = extract_building_info("Commercial building on 400 sq.m plot, G+5, road 12 m wide.")
    assert result["fields"]["floors"] == 6
    assert result["fields"]["building_type"] == "commercial"


def test_missing_fields_reports_core_requirements():
    missing = missing_fields({"building_type": "residential"})
    assert any("Plot area" in item for item in missing)
    assert any("Road width" in item for item in missing)
