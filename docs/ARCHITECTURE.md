# Architecture

## Goals

NiyamAI is a local, single-user desktop application. The architecture optimises
for **regulatory traceability**, **deterministic verdicts**, **offline-first
operation** and **fast incremental extension** rather than distributed scale.

## Layers

```
app/ui            PySide6 widgets, pages, dialogs, theme
app/services      Use-case orchestration (checks, ingestion, plan apply, reports)
app/rules         Deterministic engine + JSON rule definitions
app/rag           Ingestion, chunking, embeddings, retrieval, parameter resolution
app/plans         PDF / image / DXF / DWG plan extraction
app/report        ReportLab PDF generation
app/db.py         SQLite schema + repository
app/models.py     Domain dataclasses and conservative status aggregation
```

Dependencies point inward: UI → services → domain modules → database. The rule
engine does not import the UI. The report layer consumes plain report objects.

## Data model

| Table | Purpose |
|---|---|
| `documents` | Source metadata, authority, version, status, hash, supersession |
| `chunks` | Page-aware passages with clause hint and float32 embedding |
| `regulatory_parameters` | Values + conditions + clause/page/quote + verification |
| `projects` | Building parameters and current compliance status |
| `floor_areas` | Optional floor-wise areas (override total built-up area) |
| `plan_extractions` | Raw candidate payloads for audit/review |
| `compliance_runs` | Snapshot of context, results, summary, missing/conflicts |
| `settings` | Local configuration |
| `audit_log` | Document/project/parameter/report actions |

Embeddings are stored as BLOBs. The corpus is local and modest, so scoring in
Python is simpler than operating a separate vector database. The `Retriever`
interface is narrow enough to swap in Chroma or another store later.

## RAG workflow

1. Ingest a document; extract page text (OCR only if available).
2. Split into page-aware chunks. Curated `:::parameter` blocks stay atomic and
   keep their declared clause.
3. Embed chunks with the configured embedder.
4. Extract parameters:
   * explicit directives (reliable, curated);
   * conservative heuristic candidates from prose (always unverified).
5. At check time, build a `BuildingContext`.
6. Resolve each parameter:
   * filter by applicability conditions;
   * prefer verified evidence;
   * select highest specificity;
   * detect equal-specificity conflicts;
   * fall back to heuristics only when the key has no curated evidence.
7. Retrieve top passages for each rule topic to attach context.
8. Evaluate deterministically and produce evidence-bearing results.

The retrieval layer fuses BM25 and dense cosine ranks with reciprocal rank fusion
(`k=60`). This behaves well for legal text where exact terms ("FSI", "setback",
"9.0 m") matter as much as semantic similarity.

## Rule engine

`app/rules/definitions.json` describes each rule:

```json
{
  "id": "R-FSI-01",
  "title": "Permissible Floor Space Index (FSI)",
  "parameter_key": "fsi_permissible",
  "proposed": "proposed_fsi",
  "comparison": "max",
  "unit": "ratio",
  "required_inputs": ["plot_area", "builtup_area"],
  "topic_query": "permissible FSI ...",
  "corrective": "..."
}
```

The engine computes derived values (`proposed_fsi`, `coverage_pct`, parking
requirement), compares with a tolerance of `1e-9`, and emits one of:

* `COMPLIANT`
* `NON_COMPLIANT`
* `INCOMPLETE` (building input missing)
* `UNABLE_TO_DETERMINE` (regulatory evidence missing/unverified)
* `CONFLICT` (contradictory applicable evidence)

Aggregation is conservative:

1. Any violation → `NON_COMPLIANT`.
2. Else any conflict → `CONFLICT`.
3. Else any missing input → `INCOMPLETE`.
4. Else any missing evidence → `UNABLE_TO_DETERMINE`.
5. Only a fully resolved, fully satisfied set → `COMPLIANT`.

Adding a rule requires a definition and verified parameters; no engine rewrite.

## Evidence resolution

`ParameterCandidate` carries the document, status, value, conditions, clause,
page, quote and source kind. `ParameterResolver` applies:

```
matching = candidates whose conditions match the building context
if any curated evidence exists for this key:
    ignore heuristic candidates for this key
pool = verified(matching) if any else matching (subject to policy)
top  = highest specificity in pool
if top has >1 distinct value/unit: CONFLICT
else: resolved with top candidate
```

`verified` means the parameter flag is set, or its document status is
`verified`, or the document is marked authoritative. This lets an administrator
verify a whole document without editing every row.

## Plan pipeline

* **PDF**: text per page, annotation parsing with labelled regexes and unit
  conversion (mm/cm/m/ft/in; sq.m/sq.ft).
* **Images**: OpenCV grayscale/denoise/upscale/threshold, Tesseract OCR, then the
  same annotation parser. No OCR → no candidates, only a warning.
* **DXF**: closed LWPOLYLINE/POLYLINE areas (shoelace), bounding boxes, layer
  heuristics (`PLOT`, `BUILDING`, `ROAD`, `PARKING`), text/MTEXT/DIMENSION
  entities, block counts. Geometry is only used when `$INSUNITS` is declared.
* **DWG**: sibling DXF, or ODA File Converter via ezdxf; otherwise instructions.
* All results are candidates with confidence and provenance; the UI requires
  explicit selection before updating a project.

## UI and threading

Long operations (ingestion, compliance, PDF generation, plan analysis, LLM
tests) run in `QThread` workers (`app/ui/widgets.py:Worker`). Results are
delivered through Qt signals. Blocking work never runs on the UI thread.

## Extension points

| Need | Change |
|---|---|
| New compliance parameter | Add to `PARAMETER_DEFINITIONS`, ingest/verify value, add rule JSON |
| New document type | Use existing metadata field; retrieval filters can be extended |
| Different embeddings | Set `NIYAMAI_EMBEDDER` or implement the embedder interface |
| Different vector store | Replace `Retriever._load`/scoring internals |
| Different LLM | Add a branch in `LLMClient.chat` |
| Additional report sections | Extend `ReportBuilder.build` |

## Failure behaviour

* Corrupt/encrypted PDF → explicit ingestion error.
* Scanned page without OCR → warning; text may be incomplete.
* Duplicate file → existing document reused (hash check).
* Unknown DXF units → geometry skipped, annotations still parsed.
* LLM unavailable → template explanations; no failure of the compliance run.
* LLM returns malformed JSON → regex fallback for text import; no verdict impact.
