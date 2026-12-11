import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("NIYAMAI_DATA_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def db(data_dir):
    from app.db import Database

    return Database()


@pytest.fixture
def seeded(db):
    from app.seed import seed_demo, seed_demo_project

    seed_demo(db)
    project_id = seed_demo_project(db)
    return db, project_id


def make_project(**overrides):
    base = {
        "name": "Test project",
        "building_type": "residential",
        "location": "Pune",
        "local_authority": "Pune Municipal Corporation",
        "plot_area": 500.0,
        "plot_length": 25.0,
        "plot_width": 20.0,
        "road_width": 15.0,
        "floors": 4,
        "building_height": 12.0,
        "builtup_area": 600.0,
        "coverage_area": 275.0,
        "parking_provided": 6,
        "front_setback": 3.0,
        "side_setback_left": 2.0,
        "side_setback_right": 2.0,
        "rear_setback": 2.0,
    }
    base.update(overrides)
    return base
