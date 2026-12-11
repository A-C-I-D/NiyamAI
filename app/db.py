"""SQLite persistence layer.

A single local SQLite file stores projects, regulatory documents, chunks
(with embeddings), extracted regulatory parameters, compliance runs and
settings. Connections are short-lived and thread-safe (one per operation),
which suits both the Qt worker threads and the CLI.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from . import config

SCHEMA_VERSION = "1"

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    doc_type TEXT NOT NULL DEFAULT 'udcpr',
    authority TEXT,
    source_url TEXT,
    publication_date TEXT,
    version_label TEXT,
    status TEXT NOT NULL DEFAULT 'indexed',   -- demo | indexed | verified | superseded
    is_authoritative INTEGER NOT NULL DEFAULT 0,
    file_path TEXT,
    sha256 TEXT,
    page_count INTEGER NOT NULL DEFAULT 0,
    supersedes_id INTEGER REFERENCES documents(id) ON DELETE SET NULL,
    notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page INTEGER,
    chunk_index INTEGER NOT NULL DEFAULT 0,
    clause TEXT,
    text TEXT NOT NULL,
    embedding BLOB,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chunks_document ON chunks(document_id);

CREATE TABLE IF NOT EXISTS regulatory_parameters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_id INTEGER REFERENCES chunks(id) ON DELETE SET NULL,
    parameter_key TEXT NOT NULL,
    label TEXT,
    value_num REAL,
    value_text TEXT,
    unit TEXT,
    conditions_json TEXT NOT NULL DEFAULT '{}',
    clause TEXT,
    page INTEGER,
    quote TEXT,
    verified INTEGER NOT NULL DEFAULT 0,
    source_kind TEXT NOT NULL DEFAULT 'manual',  -- directive | heuristic | manual
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_params_key ON regulatory_parameters(parameter_key);

CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    description TEXT,
    building_type TEXT NOT NULL DEFAULT 'residential',
    occupancy TEXT,
    location TEXT,
    local_authority TEXT,
    plot_area REAL,
    plot_length REAL,
    plot_width REAL,
    road_width REAL,
    floors INTEGER,
    building_height REAL,
    builtup_area REAL,
    coverage_area REAL,
    parking_provided INTEGER,
    front_setback REAL,
    side_setback_left REAL,
    side_setback_right REAL,
    rear_setback REAL,
    source TEXT NOT NULL DEFAULT 'manual',
    status TEXT NOT NULL DEFAULT 'draft',
    extra_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS floor_areas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    floor_label TEXT NOT NULL,
    area REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS plan_extractions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER REFERENCES projects(id) ON DELETE CASCADE,
    source_file TEXT NOT NULL,
    method TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    confirmed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS compliance_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    overall_status TEXT NOT NULL,
    engine_version TEXT NOT NULL,
    explanation_mode TEXT NOT NULL DEFAULT 'template',
    summary TEXT NOT NULL DEFAULT '',
    missing_json TEXT NOT NULL DEFAULT '[]',
    conflicts_json TEXT NOT NULL DEFAULT '[]',
    demo_used INTEGER NOT NULL DEFAULT 0,
    results_json TEXT NOT NULL,
    context_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action TEXT NOT NULL,
    entity TEXT,
    entity_id INTEGER,
    detail TEXT,
    created_at TEXT NOT NULL
);
"""


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def _rows(rows: Iterable[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(r) for r in rows]


class Database:
    """Thin, explicit repository around SQLite. No ORM, no hidden magic."""

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else config.db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.init()

    # ------------------------------------------------------------------ infra
    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.path, timeout=30)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        con.execute("PRAGMA journal_mode = WAL")
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def init(self) -> None:
        with self.connect() as con:
            con.executescript(SCHEMA)
            con.execute(
                "INSERT OR REPLACE INTO schema_meta(key, value) VALUES('schema_version', ?)",
                (SCHEMA_VERSION,),
            )
        for key, value in config.DEFAULT_SETTINGS.items():
            self.set_setting_if_missing(key, value)

    def audit(self, action: str, entity: str | None = None, entity_id: int | None = None,
              detail: str | None = None) -> None:
        with self.connect() as con:
            con.execute(
                "INSERT INTO audit_log(action, entity, entity_id, detail, created_at) VALUES(?,?,?,?,?)",
                (action, entity, entity_id, detail, utcnow()),
            )

    # --------------------------------------------------------------- settings
    def get_setting(self, key: str, default: str | None = None) -> str | None:
        with self.connect() as con:
            row = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self.connect() as con:
            con.execute(
                "INSERT INTO settings(key, value) VALUES(?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, str(value)),
            )

    def set_setting_if_missing(self, key: str, value: str) -> None:
        with self.connect() as con:
            con.execute("INSERT OR IGNORE INTO settings(key, value) VALUES(?,?)", (key, str(value)))

    def all_settings(self) -> dict[str, str]:
        with self.connect() as con:
            return {r["key"]: r["value"] for r in con.execute("SELECT key, value FROM settings")}

    # -------------------------------------------------------------- documents
    def add_document(self, **fields: Any) -> int:
        now = utcnow()
        fields.setdefault("created_at", now)
        fields.setdefault("updated_at", now)
        cols = ", ".join(fields)
        marks = ", ".join("?" for _ in fields)
        with self.connect() as con:
            cur = con.execute(f"INSERT INTO documents ({cols}) VALUES ({marks})", tuple(fields.values()))
            return int(cur.lastrowid)

    def update_document(self, doc_id: int, **fields: Any) -> None:
        if not fields:
            return
        fields["updated_at"] = utcnow()
        assignments = ", ".join(f"{k}=?" for k in fields)
        with self.connect() as con:
            con.execute(f"UPDATE documents SET {assignments} WHERE id=?", (*fields.values(), doc_id))

    def get_document(self, doc_id: int) -> dict[str, Any] | None:
        with self.connect() as con:
            return _row(con.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone())

    def list_documents(self, include_superseded: bool = True) -> list[dict[str, Any]]:
        sql = "SELECT * FROM documents"
        if not include_superseded:
            sql += " WHERE status != 'superseded'"
        sql += " ORDER BY created_at DESC"
        with self.connect() as con:
            return _rows(con.execute(sql))

    def delete_document(self, doc_id: int) -> None:
        with self.connect() as con:
            con.execute("DELETE FROM documents WHERE id=?", (doc_id,))

    def find_document_by_sha(self, sha: str) -> dict[str, Any] | None:
        with self.connect() as con:
            return _row(con.execute("SELECT * FROM documents WHERE sha256=? LIMIT 1", (sha,)).fetchone())

    # ----------------------------------------------------------------- chunks
    def add_chunks(self, document_id: int, chunks: list[dict[str, Any]]) -> list[int]:
        ids: list[int] = []
        now = utcnow()
        with self.connect() as con:
            for chunk in chunks:
                cur = con.execute(
                    "INSERT INTO chunks(document_id, page, chunk_index, clause, text, embedding, created_at) "
                    "VALUES(?,?,?,?,?,?,?)",
                    (
                        document_id,
                        chunk.get("page"),
                        chunk.get("chunk_index", 0),
                        chunk.get("clause"),
                        chunk["text"],
                        chunk.get("embedding"),
                        now,
                    ),
                )
                ids.append(int(cur.lastrowid))
        return ids

    def list_chunks(self, document_id: int | None = None, active_only: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT c.*, d.title AS document_title, d.status AS document_status FROM chunks c JOIN documents d ON d.id=c.document_id"
        params: tuple = ()
        where: list[str] = []
        if document_id is not None:
            where.append("c.document_id=?")
            params = (document_id,)
        if active_only:
            where.append("d.status != 'superseded'")
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY c.document_id, c.chunk_index"
        with self.connect() as con:
            return _rows(con.execute(sql, params))

    def get_chunk(self, chunk_id: int) -> dict[str, Any] | None:
        with self.connect() as con:
            return _row(con.execute("SELECT * FROM chunks WHERE id=?", (chunk_id,)).fetchone())

    def count_chunks(self) -> int:
        with self.connect() as con:
            return int(con.execute("SELECT COUNT(*) AS n FROM chunks").fetchone()["n"])

    # --------------------------------------------------- regulatory parameters
    def add_parameter(self, **fields: Any) -> int:
        fields.setdefault("created_at", utcnow())
        fields.setdefault("conditions_json", "{}")
        cols = ", ".join(fields)
        marks = ", ".join("?" for _ in fields)
        with self.connect() as con:
            cur = con.execute(f"INSERT INTO regulatory_parameters ({cols}) VALUES ({marks})",
                              tuple(fields.values()))
            return int(cur.lastrowid)

    def list_parameters(self, parameter_key: str | None = None,
                        active_only: bool = True) -> list[dict[str, Any]]:
        sql = (
            "SELECT p.*, d.title AS document_title, d.status AS document_status, "
            "d.is_authoritative, d.version_label, d.publication_date, d.source_url, d.authority "
            "FROM regulatory_parameters p JOIN documents d ON d.id=p.document_id"
        )
        where: list[str] = []
        params: tuple = ()
        if parameter_key:
            where.append("p.parameter_key=?")
            params = (parameter_key,)
        if active_only:
            where.append("d.status != 'superseded'")
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY p.parameter_key, p.id"
        with self.connect() as con:
            return _rows(con.execute(sql, params))

    def get_parameter(self, param_id: int) -> dict[str, Any] | None:
        with self.connect() as con:
            return _row(con.execute("SELECT * FROM regulatory_parameters WHERE id=?", (param_id,)).fetchone())

    def set_parameter_verified(self, param_id: int, verified: bool) -> None:
        with self.connect() as con:
            con.execute("UPDATE regulatory_parameters SET verified=? WHERE id=?",
                        (1 if verified else 0, param_id))

    def delete_parameter(self, param_id: int) -> None:
        with self.connect() as con:
            con.execute("DELETE FROM regulatory_parameters WHERE id=?", (param_id,))

    def count_parameters(self) -> int:
        with self.connect() as con:
            return int(con.execute("SELECT COUNT(*) AS n FROM regulatory_parameters").fetchone()["n"])

    # --------------------------------------------------------------- projects
    def create_project(self, **fields: Any) -> int:
        now = utcnow()
        fields.setdefault("created_at", now)
        fields.setdefault("updated_at", now)
        fields.setdefault("extra_json", "{}")
        cols = ", ".join(fields)
        marks = ", ".join("?" for _ in fields)
        with self.connect() as con:
            cur = con.execute(f"INSERT INTO projects ({cols}) VALUES ({marks})", tuple(fields.values()))
            return int(cur.lastrowid)

    def update_project(self, project_id: int, **fields: Any) -> None:
        if not fields:
            return
        fields["updated_at"] = utcnow()
        assignments = ", ".join(f"{k}=?" for k in fields)
        with self.connect() as con:
            con.execute(f"UPDATE projects SET {assignments} WHERE id=?", (*fields.values(), project_id))

    def get_project(self, project_id: int) -> dict[str, Any] | None:
        with self.connect() as con:
            return _row(con.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone())

    def list_projects(self) -> list[dict[str, Any]]:
        with self.connect() as con:
            return _rows(con.execute("SELECT * FROM projects ORDER BY updated_at DESC"))

    def delete_project(self, project_id: int) -> None:
        with self.connect() as con:
            con.execute("DELETE FROM projects WHERE id=?", (project_id,))

    # ------------------------------------------------------------ floor areas
    def set_floor_areas(self, project_id: int, areas: list[tuple[str, float]]) -> None:
        with self.connect() as con:
            con.execute("DELETE FROM floor_areas WHERE project_id=?", (project_id,))
            con.executemany(
                "INSERT INTO floor_areas(project_id, floor_label, area) VALUES(?,?,?)",
                [(project_id, label, float(area)) for label, area in areas],
            )

    def get_floor_areas(self, project_id: int) -> list[dict[str, Any]]:
        with self.connect() as con:
            return _rows(con.execute(
                "SELECT * FROM floor_areas WHERE project_id=? ORDER BY id", (project_id,)))

    # ----------------------------------------------------------- plan extracts
    def add_extraction(self, project_id: int | None, source_file: str, method: str,
                       payload: dict[str, Any], confirmed: bool = False) -> int:
        with self.connect() as con:
            cur = con.execute(
                "INSERT INTO plan_extractions(project_id, source_file, method, payload_json, confirmed, created_at) "
                "VALUES(?,?,?,?,?,?)",
                (project_id, source_file, method, json.dumps(payload, default=str),
                 1 if confirmed else 0, utcnow()),
            )
            return int(cur.lastrowid)

    def list_extractions(self, project_id: int | None = None) -> list[dict[str, Any]]:
        sql = "SELECT * FROM plan_extractions"
        params: tuple = ()
        if project_id is not None:
            sql += " WHERE project_id=?"
            params = (project_id,)
        sql += " ORDER BY created_at DESC"
        with self.connect() as con:
            out = _rows(con.execute(sql, params))
        for item in out:
            item["payload"] = json.loads(item.pop("payload_json"))
        return out

    # -------------------------------------------------------- compliance runs
    def save_run(self, project_id: int, overall_status: str, engine_version: str,
                 explanation_mode: str, results: list[dict[str, Any]],
                 context: dict[str, Any], summary: str = "",
                 missing: list[str] | None = None,
                 conflicts: list[str] | None = None,
                 demo_used: bool = False) -> int:
        with self.connect() as con:
            cur = con.execute(
                "INSERT INTO compliance_runs(project_id, overall_status, engine_version, explanation_mode, "
                "summary, missing_json, conflicts_json, demo_used, results_json, context_json, created_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (project_id, overall_status, engine_version, explanation_mode, summary,
                 json.dumps(missing or []), json.dumps(conflicts or []),
                 1 if demo_used else 0,
                 json.dumps(results, default=str), json.dumps(context, default=str), utcnow()),
            )
            run_id = int(cur.lastrowid)
            con.execute("UPDATE projects SET status=?, updated_at=? WHERE id=?",
                        (overall_status.lower(), utcnow(), project_id))
        return run_id

    def _decode_run(self, row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row:
            row["results"] = json.loads(row.pop("results_json"))
            row["context"] = json.loads(row.pop("context_json"))
            row["missing_information"] = json.loads(row.pop("missing_json", "[]") or "[]")
            row["conflicts"] = json.loads(row.pop("conflicts_json", "[]") or "[]")
            row["demo_data_used"] = bool(row.get("demo_used"))
        return row

    def get_run(self, run_id: int) -> dict[str, Any] | None:
        with self.connect() as con:
            row = _row(con.execute("SELECT * FROM compliance_runs WHERE id=?", (run_id,)).fetchone())
        return self._decode_run(row)

    def latest_run(self, project_id: int) -> dict[str, Any] | None:
        with self.connect() as con:
            row = _row(con.execute(
                "SELECT * FROM compliance_runs WHERE project_id=? ORDER BY id DESC LIMIT 1",
                (project_id,),
            ).fetchone())
        return self._decode_run(row)

    def list_runs(self, project_id: int | None = None) -> list[dict[str, Any]]:
        sql = "SELECT id, project_id, overall_status, engine_version, explanation_mode, created_at FROM compliance_runs"
        params: tuple = ()
        if project_id is not None:
            sql += " WHERE project_id=?"
            params = (project_id,)
        sql += " ORDER BY id DESC"
        with self.connect() as con:
            return _rows(con.execute(sql, params))

    # ------------------------------------------------------------------ stats
    def stats(self) -> dict[str, Any]:
        with self.connect() as con:
            docs = con.execute("SELECT COUNT(*) n FROM documents WHERE status != 'superseded'").fetchone()["n"]
            verified_docs = con.execute("SELECT COUNT(*) n FROM documents WHERE status='verified'").fetchone()["n"]
            projects = con.execute("SELECT COUNT(*) n FROM projects").fetchone()["n"]
            runs = con.execute("SELECT COUNT(*) n FROM compliance_runs").fetchone()["n"]
            compliant = con.execute(
                "SELECT COUNT(*) n FROM compliance_runs WHERE overall_status='COMPLIANT'").fetchone()["n"]
            params = con.execute("SELECT COUNT(*) n FROM regulatory_parameters").fetchone()["n"]
            verified_params = con.execute(
                "SELECT COUNT(*) n FROM regulatory_parameters p "
                "JOIN documents d ON d.id=p.document_id "
                "WHERE p.verified=1 OR d.status='verified'").fetchone()["n"]
            chunks = con.execute("SELECT COUNT(*) n FROM chunks").fetchone()["n"]
            recent = _rows(con.execute(
                "SELECT id, name, building_type, status, updated_at FROM projects ORDER BY updated_at DESC LIMIT 8"))
        return {
            "documents": docs,
            "verified_documents": verified_docs,
            "projects": projects,
            "runs": runs,
            "compliant_runs": compliant,
            "parameters": params,
            "verified_parameters": verified_params,
            "chunks": chunks,
            "recent_projects": recent,
        }
