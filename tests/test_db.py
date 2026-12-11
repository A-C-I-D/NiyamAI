from app.db import Database


def test_database_roundtrip(db):
    project_id = db.create_project(name="P1", building_type="residential", plot_area=500.0)
    project = db.get_project(project_id)
    assert project["name"] == "P1"
    assert project["plot_area"] == 500.0

    db.update_project(project_id, road_width=12.0)
    assert db.get_project(project_id)["road_width"] == 12.0

    db.set_floor_areas(project_id, [("Ground", 200.0), ("First", 180.0)])
    floors = db.get_floor_areas(project_id)
    assert len(floors) == 2
    assert sum(f["area"] for f in floors) == 380.0

    db.delete_project(project_id)
    assert db.get_project(project_id) is None


def test_settings_defaults(db):
    assert db.get_setting("llm_provider") == "ollama"
    assert db.get_setting("llm_model") == "qwen3.5:9b"
    db.set_setting("llm_provider", "none")
    assert db.get_setting("llm_provider") == "none"


def test_document_and_parameter_lifecycle(db):
    doc_id = db.add_document(
        title="Test UDCPR extract", doc_type="udcpr", status="verified",
        is_authoritative=1, page_count=1,
    )
    param_id = db.add_parameter(
        document_id=doc_id, parameter_key="fsi_permissible", value_num=1.1,
        unit="ratio", conditions_json="{}", verified=1,
    )
    assert db.count_parameters() == 1
    params = db.list_parameters("fsi_permissible")
    assert params[0]["document_title"] == "Test UDCPR extract"
    db.set_parameter_verified(param_id, False)
    assert db.get_parameter(param_id)["verified"] == 0
    db.delete_document(doc_id)
    assert db.count_parameters() == 0


def test_stats(db):
    db.create_project(name="P1", building_type="residential")
    stats = db.stats()
    assert stats["projects"] == 1
    assert stats["documents"] == 0
