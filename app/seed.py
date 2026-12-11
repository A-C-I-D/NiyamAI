"""Seed the demonstration knowledge base and an example project."""

from __future__ import annotations

from pathlib import Path

from . import config
from .db import Database
from .rag.ingest import IngestService

SEED_DOCUMENTS = [
    {
        "filename": "udcpr_demo_extract.md",
        "title": "UDCPR 2020 - Demonstration Extract (not authoritative)",
        "doc_type": "udcpr",
        "authority": "Demonstration data - replace with official UDCPR",
        "version_label": "Demo extract v1",
        "notes": "Illustrative values for evaluation only. Not a statutory source.",
    },
    {
        "filename": "udcpr_demo_amendment.md",
        "title": "Amendment Demonstration - Plot-Size FSI Incentive (not authoritative)",
        "doc_type": "amendment",
        "authority": "Demonstration data - replace with official amendment",
        "version_label": "Demo amendment v1",
        "notes": "Illustrative amendment used to demonstrate more-specific evidence selection.",
    },
]

OFFICIAL_UDCPR = {
    "filename": "UDCPR-2020-updated-2024-01-30.pdf",
    "title": "UDCPR-2020 (consolidated through 30 January 2024)",
    "source_url": (
        "https://urban.maharashtra.gov.in/document/"
        "%E0%A4%8F%E0%A4%95%E0%A4%A4%E0%A5%8D%E0%A4%B0%E0%A4%BF%E0%A4%95%E0%A5%83%E0%A4%A4-%E0%A4%B5%E0%A4%BF%E0%A4%95%E0%A4%BE%E0%A4%B8-%E0%A4%A8%E0%A4%BF%E0%A4%AF%E0%A4%82%E0%A4%A4%E0%A5%8D%E0%A4%B0-3/"
    ),
}


def seed_official_udcpr(db: Database) -> dict:
    """Index the bundled official consolidated source without extracting values.

    The source covers a wide range of authority/occupancy contexts and contains
    many numeric tables. Those require expert curation before they can drive a
    compliance result, so this operation only makes the source searchable.
    """
    path = config.PROJECT_ROOT / "data" / "regulations" / OFFICIAL_UDCPR["filename"]
    if not path.exists():
        return {"title": OFFICIAL_UDCPR["title"], "status": f"missing source file: {path}"}
    outcome = IngestService(db).ingest(
        path=path,
        title=OFFICIAL_UDCPR["title"],
        doc_type="udcpr",
        authority="Government of Maharashtra, Urban Development Department",
        source_url=OFFICIAL_UDCPR["source_url"],
        publication_date="2024-01-30 (consolidated-through date)",
        version_label="UDCPR-2020, updated through 2024-01-30",
        status="indexed",
        is_authoritative=False,
        notes=(
            "Official consolidated reference. Indexed for search only; numeric parameters "
            "were not extracted or verified. Applicability excludes authorities/areas listed "
            "in the document. Check for later notifications before use."
        ),
        copy_file=False,
        extract_parameters=False,
    )
    return {
        "title": outcome.title,
        "status": "already indexed" if outcome.duplicate else "indexed",
        "document_id": outcome.document_id,
        "pages": outcome.pages,
        "chunks": outcome.chunks,
        "parameters": outcome.parameters,
        "warnings": outcome.warnings,
    }


def seed_demo(db: Database) -> list[dict]:
    existing_titles = {d["title"] for d in db.list_documents()}
    service = IngestService(db)
    results = []
    for spec in SEED_DOCUMENTS:
        if spec["title"] in existing_titles:
            results.append({"title": spec["title"], "status": "already present"})
            continue
        path = config.seed_dir() / spec["filename"]
        if not path.exists():
            results.append({"title": spec["title"], "status": f"missing seed file: {path}"})
            continue
        outcome = service.ingest(
            path=path,
            title=spec["title"],
            doc_type=spec["doc_type"],
            authority=spec["authority"],
            version_label=spec["version_label"],
            status="demo",
            is_authoritative=False,
            notes=spec["notes"],
        )
        results.append({
            "title": spec["title"],
            "status": "ingested",
            "document_id": outcome.document_id,
            "chunks": outcome.chunks,
            "parameters": outcome.parameters,
            "warnings": outcome.warnings,
        })
    return results


def seed_demo_project(db: Database) -> int:
    for project in db.list_projects():
        if project["name"] == "Demo - Residential Plot (500 sq.m)":
            return int(project["id"])
    return db.create_project(
        name="Demo - Residential Plot (500 sq.m)",
        description=(
            "Illustrative project bundled with NiyamAI. It intentionally includes several "
            "violations so the compliance workflow and report can be evaluated."
        ),
        building_type="residential",
        location="Pune, Maharashtra",
        local_authority="Pune Municipal Corporation",
        plot_area=500.0,
        plot_length=25.0,
        plot_width=20.0,
        road_width=15.0,
        floors=4,
        building_height=12.0,
        builtup_area=800.0,
        coverage_area=300.0,
        parking_provided=6,
        front_setback=2.5,
        side_setback_left=1.5,
        side_setback_right=1.5,
        rear_setback=2.5,
        source="seed",
    )
