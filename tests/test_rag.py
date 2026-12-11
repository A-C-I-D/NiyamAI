from app.rag.ingest import IngestService
from app.rag.parameters import ParameterResolver
from app.rag.retriever import Retriever
from app.seed import seed_demo
from app.models import BuildingContext


def test_seed_ingests_documents_and_parameters(db):
    results = seed_demo(db)
    assert all(item["status"] == "ingested" for item in results)
    docs = db.list_documents()
    assert len(docs) == 2
    assert all(doc["status"] == "demo" for doc in docs)
    assert db.count_chunks() > 0
    assert db.count_parameters() > 0


def test_retrieval_finds_fsi_clause_with_citation(db):
    seed_demo(db)
    retriever = Retriever(db)
    results = retriever.search("permissible FSI residential road width", top_k=5)
    assert results
    joined = " ".join(r.text for r in results).lower()
    assert "fsi" in joined
    top = results[0]
    assert top.document_title
    assert top.document_status == "demo"
    assert "UDCPR" in top.document_title or "Amendment" in top.document_title


def test_retrieval_respects_document_filter(db):
    seed_demo(db)
    docs = db.list_documents()
    target = docs[0]
    results = Retriever(db).search("FSI", top_k=5, document_ids=[target["id"]])
    assert results
    assert all(r.document_id == target["id"] for r in results)


def test_resolver_selects_most_specific_parameter(db):
    seed_demo(db)
    resolver = ParameterResolver(db)

    small = resolver.resolve("fsi_permissible", BuildingContext(
        building_type="residential", plot_area=500, road_width=15))
    assert small.status == "resolved"
    assert small.value_num == 1.20
    assert small.used.clause == "5.2"

    large = resolver.resolve("fsi_permissible", BuildingContext(
        building_type="residential", plot_area=1200, road_width=15))
    assert large.status == "resolved"
    assert large.value_num == 1.35
    assert large.used.clause == "A-1"


def test_resolver_commercial_and_unmatched(db):
    seed_demo(db)
    resolver = ParameterResolver(db)
    commercial = resolver.resolve("fsi_permissible", BuildingContext(
        building_type="commercial", plot_area=500, road_width=10))
    assert commercial.status == "resolved"
    assert commercial.value_num == 1.50

    narrow = resolver.resolve("fsi_permissible", BuildingContext(
        building_type="commercial", plot_area=500, road_width=6))
    assert narrow.status == "missing"


def test_resolver_requires_verified_when_configured(db):
    seed_demo(db)
    db.set_setting("require_verified_docs", "true")
    resolution = ParameterResolver(db).resolve("fsi_permissible", BuildingContext(
        building_type="residential", plot_area=500, road_width=15))
    assert resolution.status == "missing"
    assert "verified" in resolution.note.lower()


def test_resolver_detects_conflicting_verified_values(db):
    doc_id = db.add_document(
        title="Verified conflicting extract", doc_type="udcpr", status="verified",
        is_authoritative=1, page_count=2,
    )
    for value in (1.10, 1.30):
        db.add_parameter(
            document_id=doc_id, parameter_key="fsi_permissible", value_num=value,
            unit="ratio", conditions_json="{}", verified=1, clause="X", page=1,
            quote="conflicting test value",
        )
    resolution = ParameterResolver(db).resolve("fsi_permissible", BuildingContext(
        building_type="residential", plot_area=500, road_width=15))
    assert resolution.status == "conflict"
    assert len(resolution.conflicting) == 2


def test_ingest_is_idempotent_for_identical_file(db):
    seed_demo(db)
    from app import config

    path = config.seed_dir() / "udcpr_demo_extract.md"
    result = IngestService(db).ingest(path=path, title="Duplicate", status="demo")
    assert result.duplicate is True
    assert len(db.list_documents()) == 2


def test_search_only_ingestion_does_not_create_parameter_candidates(db, tmp_path):
    path = tmp_path / "consolidated-law.md"
    path.write_text(
        "FSI 1.20 maximum on 500 sq.m plot.\n\n"
        ":::parameter\nkey: fsi_permissible\nvalue: 1.2\nunit: ratio\n"
        "clause: 5.2\npage: 12\nquote: \"FSI 1.20\"\n:::\n",
        encoding="utf-8",
    )
    result = IngestService(db).ingest(
        path=path,
        title="Search only source",
        status="indexed",
        extract_parameters=False,
    )

    assert result.chunks > 0
    assert result.parameters == 0
    assert db.list_parameters() == []


def test_official_seed_is_search_only_and_not_marked_verified(db, tmp_path, monkeypatch):
    from types import SimpleNamespace

    import app.seed as seed_module

    source = tmp_path / "data" / "regulations" / seed_module.OFFICIAL_UDCPR["filename"]
    source.parent.mkdir(parents=True)
    source.write_bytes(b"fixture pdf placeholder")
    monkeypatch.setattr(seed_module.config, "PROJECT_ROOT", tmp_path)
    captured = {}

    class FakeIngestService:
        def __init__(self, _db):
            pass

        def ingest(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(
                title=kwargs["title"], duplicate=False, document_id=7, pages=511,
                chunks=120, parameters=0, warnings=[],
            )

    monkeypatch.setattr(seed_module, "IngestService", FakeIngestService)
    result = seed_module.seed_official_udcpr(db)

    assert result["status"] == "indexed"
    assert captured["status"] == "indexed"
    assert captured["is_authoritative"] is False
    assert captured["extract_parameters"] is False
