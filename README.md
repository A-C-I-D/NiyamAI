# NiyamAI

**RAG-grounded UDCPR compliance checking for Maharashtra building plans.**

NiyamAI is a working local desktop application (Python + PySide6) that combines a
page-aware regulatory knowledge base, hybrid retrieval, a deterministic rule engine,
building-plan extraction, grounded explanations and PDF reporting. It is designed
for architects, engineers, planners, students and researchers who need a fast
preliminary compliance assessment with **traceable evidence**.

> **Regulatory notice.** The repository ships with a clearly labelled
> **demonstration** knowledge base so the complete workflow can be evaluated
> immediately. Those values are illustrative, not statutory. Ingest the official
> UDCPR 2020 documents and amendments, verify every extracted parameter against
> its clause and page, and mark the documents `verified` before relying on any
> result. NiyamAI never replaces official approval or professional judgment.

---

## What is implemented

| Area | Status |
|---|---|
| Desktop application (Dashboard, Projects, Plan Analysis, Compliance, Knowledge Base, Settings) | ✅ |
| SQLite persistence for projects, floors, documents, chunks, parameters, runs, audit log | ✅ |
| Regulatory ingestion for PDF / TXT / Markdown with page-aware chunking | ✅ |
| Hybrid retrieval (BM25 + dense hashing embeddings + reciprocal rank fusion) | ✅ |
| Context-aware parameter resolution (building type, road width, plot area, height, authority) | ✅ |
| Deterministic rule engine: FSI, coverage, front/side/rear setbacks, height, road width, parking | ✅ |
| Traceable evidence on every resolved decision: document, version, clause, page, quote | ✅ |
| Missing / unverified / conflicting evidence handling | ✅ |
| Grounded LLM explanations (optional: OpenAI-compatible API or Ollama) | ✅ |
| Free-text building-description extraction with confirmation | ✅ |
| PDF plan text extraction, optional OCR, DXF geometry, DWG conversion workflow | ✅ |
| Professional PDF compliance report with evidence register and disclaimer | ✅ |
| Reproducible evaluation harness (retrieval + compliance accuracy) | ✅ |
| Test suite | ✅ |
| CLI for seeding, checking, ingesting, plan analysis, evaluation | ✅ |

---

## Quick start (Windows primary)

```powershell
cd C:\Users\user\Desktop\Projects\NiyamAI
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py
```

The database and data folders are created automatically under `data/`.

### Local-use scope

NiyamAI is a local, single-user desktop tool. It has no account or user
management because it is intended to run on one person's computer; it is not a
shared or hosted multi-user service. Project data is stored locally in SQLite.
The seeded regulatory parameters are demonstration data. An official UDCPR
consolidation is bundled for search, but it is not ingested or verified by
default. The app is ready for local workflow and extraction evaluation, but not
for authoritative statutory decisions until applicable provisions, amendments
and evidence are verified. See [local setup](docs/SETUP.md#local-use-and-readiness),
[regulatory sources](docs/REGULATORY_SOURCES.md), and [plan analysis fixtures](test-plans/README.md).

### First run

1. Open **Knowledge Base** and click **Index official UDCPR source** to make the
   bundled 2024 consolidation searchable. This does not verify parameters.
2. Click **Seed demonstration data** only to exercise the workflow with
   illustrative values.
3. Open **Projects** and create a project (or use the seeded demo project).
4. Add and verify applicable parameters against the official source before
   relying on real-project results. See [regulatory sources](docs/REGULATORY_SOURCES.md)
   and [rule coverage](docs/RULE_COVERAGE.md).
5. Open **Compliance**, select the project and click **Run compliance check**;
   generate a PDF report to review its evidence and limitations.

### Headless end-to-end demo

```powershell
python run.py --cli demo
python run.py --cli evaluate
```

`demo` seeds the knowledge base, creates a 500 sq.m residential example with
several deliberate violations, runs the engine and writes a PDF. `evaluate` runs
the reproducible retrieval/compliance dataset in `evaluation/cases.json`.

---

## Architecture at a glance

```
                 ┌────────────────────────────────────────────────┐
                 │                PySide6 desktop UI              │
                 │ Dashboard · Projects · Plans · Compliance · KB │
                 └───────────────┬────────────────────────────────┘
                                 │ services
        ┌────────────────────────┼───────────────────────────┐
        ▼                        ▼                           ▼
┌───────────────┐      ┌──────────────────┐        ┌─────────────────┐
│ Regulatory    │      │  Hybrid RAG      │        │ Deterministic   │
│ ingestion     │─────▶│ BM25 + dense +   │───────▶│ rule engine     │
│ PDF/OCR/chunk │      │ metadata filters │        │ 8 rules, JSON   │
└───────┬───────┘      └────────┬─────────┘        └────────┬────────┘
        │                       │                           │
        ▼                       ▼                           ▼
┌───────────────────────────────────────────────────────────────────┐
│ SQLite: documents · chunks · regulatory_parameters · projects ·   │
│ floor areas · plan extractions · compliance runs · audit log      │
└───────────────────────────────────────────────────────────────────┘
        │                                                           │
        ▼                                                           ▼
┌───────────────┐                                          ┌─────────────────┐
│ Plan analysis │                                          │ PDF report      │
│ PDF/OCR/DXF   │                                          │ ReportLab       │
└───────────────┘                                          └─────────────────┘
```

Key design rules:

* **Regulatory numbers are data, not code.** Values live in
  `regulatory_parameters`, tied to a source document, clause, page and quote.
* **The LLM never calculates or decides compliance.** It only parses language and
  writes explanations grounded in supplied evidence.
* **No silent assumptions.** Missing inputs produce `INCOMPLETE`; missing
  evidence produces `UNABLE_TO_DETERMINE`; contradictory evidence produces
  `CONFLICT`. A project is only `COMPLIANT` when every rule is resolved and
  satisfied.
* **Newer documents never silently override older ones.** Supersession is an
  explicit administrator action; applicability is determined by parameter
  conditions and specificity.

More detail: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## Evidence model (important)

Each regulatory parameter has:

| Field | Purpose |
|---|---|
| `parameter_key` | Which rule consumes it (e.g. `fsi_permissible`) |
| `value_num`, `unit` | The requirement |
| `conditions_json` | Applicability: building types, road/plot/height ranges, authority |
| `clause`, `page` | Where it appears |
| `quote` | Verbatim supporting text |
| `document_id` | Source document + version/status |
| `verified` | Administrator confirmation |

Resolution rules:

1. Parameters whose applicability conditions match the building context are
   considered.
2. Verified evidence outranks unverified evidence.
3. Among equally verified evidence, the most specific applicable condition set
   wins.
4. Different values at the same specificity produce `CONFLICT`.
5. No matching evidence produces `UNABLE_TO_DETERMINE`.
6. With **Require verified documents** enabled, demo/unverified values are
   rejected entirely.

Curated directives (`:::parameter` blocks) outrank heuristic prose extraction.
Once a parameter key has curated evidence, heuristics for that key are ignored so
they cannot broaden a real provision's applicability.

### Official ingestion workflow

1. **Upload** the official PDF in Knowledge Base.
2. Review the document metadata: authority, source URL, publication date,
   version, type (UDCPR / amendment / circular / notification).
3. Review extracted parameter candidates. Heuristic candidates are always
   unverified.
4. Use **Add / verify parameter** to enter the value with clause, page and a
   verbatim quote when automatic extraction is incomplete.
5. **Verify** each parameter against the official source.
6. **Mark document verified**.
7. Recommended: Settings → enable **Require verified documents**.

Detailed checklist: [`docs/REGULATORY_EVIDENCE.md`](docs/REGULATORY_EVIDENCE.md).

---

## Using the application

### Projects

Create residential, commercial, industrial or mixed-use projects. Core fields
are plot area, road width, floors, height, built-up area, coverage area, parking
and setbacks. Optional floor-wise areas override the single built-up area for FSI
and parking calculations. Draft projects may be saved incomplete; the compliance
report will list missing fields.

### Plan analysis

Supported inputs:

| Format | Method |
|---|---|
| PDF | PyMuPDF text extraction + annotation parsing |
| PNG/JPG/TIFF/BMP/WEBP | OpenCV preprocessing + Tesseract OCR (optional) |
| DXF | ezdxf geometry (closed polylines, bounding boxes, dimensions, blocks) |
| DWG | Same-name DXF, or ODA File Converter via `ezdxf.addons.odafc` |

Every extracted value is a **candidate** with confidence, source line and note.
Nothing is applied automatically: select the fields you have checked and click
**Apply selected values to project**. Geometry is only converted when the DXF
declares `$INSUNITS`; otherwise only explicit text annotations are used.

### Compliance

The rule engine evaluates:

| Rule | Parameter | Comparison |
|---|---|---|
| FSI | `fsi_permissible` | proposed FSI ≤ permissible |
| Ground coverage | `ground_coverage_permissible` | proposed % ≤ permissible |
| Front / side / rear setback | `*_setback_min` | provided ≥ minimum |
| Building height | `building_height_max` | height ≤ maximum |
| Road width | `road_width_min` | road ≥ minimum |
| Parking | `parking_rate_per_100sqm` | provided ≥ ceil(area/100 × rate) |

Results include proposed value, required value, status, clause/page, quote,
retrieved context, explanation and corrective suggestion. Select a row to read
the evidence.

### PDF report

Includes project information, overall status, parameter-wise results, proposed
vs permissible values, violations, explanations, corrective actions, missing
information, conflicts, evidence register, methodology and disclaimer.
Demonstration runs carry an explicit warning banner.

---

## CLI

```powershell
python run.py --cli init
python run.py --cli seed
python run.py --cli demo
python run.py --cli check <project_id> --report
python run.py --cli report <run_id> --out report.pdf
python run.py --cli ingest official_udcpr.pdf --title "UDCPR 2020" --type udcpr --status indexed
python run.py --cli list
python run.py --cli nl "Residential building on 500 sq.m plot, 15 m road, G+3, 800 sq.m BUA"
python run.py --cli sample-plan
python run.py --cli plan path\to\drawing.dxf
python run.py --cli evaluate --out evaluation.json
python run.py --cli stats
```

Use a separate data directory for experiments:

```powershell
$env:NIYAMAI_DATA_DIR="C:\temp\niyamai-test"
python run.py --cli demo
```

---

## Optional dependencies

| Feature | Package / binary |
|---|---|
| OCR for scanned plans | `pip install pytesseract` + [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) |
| Dense neural embeddings | `pip install sentence-transformers` and set `NIYAMAI_EMBEDDER=sentence-transformers` |
| DWG conversion | [ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter) |
| Local LLM | [Ollama](https://ollama.com) and a model such as `qwen3.5:9b` |
| Cloud LLM | Any OpenAI-compatible endpoint |

The application works fully offline with the default hashing embedder and
template explanations.

### LLM configuration

In **Settings** or `.env`:

```
NIYAMAI_LLM_PROVIDER=ollama
NIYAMAI_LLM_MODEL=qwen3.5:9b
NIYAMAI_LLM_BASE_URL=http://localhost:11434
NIYAMAI_LLM_API_KEY=
```

`explanation_mode=ai` adds grounded LLM explanations for violations and
unresolved rules. The deterministic verdict is never changed by the LLM.

---

## Testing and evaluation

```powershell
python -m pytest
python run.py --cli seed
python run.py --cli evaluate
```

The suite covers compliant, non-compliant, boundary, missing-input, missing-
evidence, conflict, plan-extraction and report cases. See
[`docs/TESTING.md`](docs/TESTING.md).

The evaluation harness measures:

* retrieval **hit@k** and **MRR** against expected clauses;
* **citation coverage** (every retrieved passage has document + status);
* per-rule and overall **compliance accuracy** against manually specified
  expectations.

The bundled dataset is for the demonstration corpus. Replace/augment it with
cases validated against official UDCPR text before publishing research claims.
See [`docs/RESEARCH.md`](docs/RESEARCH.md).

---

## Project structure

```
NiyamAI/
├── run.py                      # GUI / CLI entry point
├── requirements.txt
├── app/
│   ├── config.py               # paths, env, defaults
│   ├── db.py                   # SQLite schema + repository
│   ├── models.py               # domain objects + status aggregation
│   ├── services.py             # orchestration used by UI and CLI
│   ├── seed.py                 # demonstration knowledge base
│   ├── evaluation.py           # reproducible metrics harness
│   ├── sample_plan.py          # generated DXF for demos/tests
│   ├── cli.py                  # command-line interface
│   ├── rag/
│   │   ├── chunking.py         # page-aware, directive-aware chunks
│   │   ├── embeddings.py       # hashing / sentence-transformers
│   │   ├── retriever.py        # BM25 + dense + RRF
│   │   ├── ingest.py           # PDF/TXT/MD ingestion
│   │   ├── parameters.py       # extraction, resolution, conflicts
│   │   ├── llm.py              # OpenAI-compatible / Ollama adapter
│   │   └── nl_extract.py       # free-text building parsing
│   ├── rules/
│   │   ├── definitions.json    # rule metadata, separate from code
│   │   └── engine.py           # deterministic evaluation + evidence
│   ├── plans/
│   │   ├── annotations.py      # labelled measurement parsing
│   │   ├── pdf_plan.py
│   │   ├── image_plan.py       # optional OCR
│   │   ├── dxf_plan.py         # geometry + DWG workflow
│   │   └── analyze.py
│   ├── report/pdf_report.py    # ReportLab report
│   └── ui/                     # PySide6 pages, dialogs, theme
├── data/regulations/seed/      # labelled demonstration extracts
├── evaluation/cases.json       # reproducible evaluation dataset
├── tests/                      # pytest suite
└── docs/                       # architecture, setup, research, evidence
```

---

## Limitations and honest boundaries

* The bundled regulatory values are **demonstration data**, not legal text.
* The bundled official source is consolidated only through 30 January 2024. Check
  for later notifications and authority-specific requirements before use.
* Automatic parameter extraction from arbitrary official PDFs is heuristic and
  must be verified by a human.
* OCR and geometry extraction are assistive; all values require confirmation.
* DWG needs an external converter or a same-name DXF.
* The engine covers the eight core parameters above. Additional regulations
  require new rule definitions and verified parameters.
* The current checks do not cover the full building-permission process. See
  [`docs/RULE_COVERAGE.md`](docs/RULE_COVERAGE.md) for implemented checks and gaps.
* Local authority-specific development control rules and special schemes must be
  ingested separately.
* This is not a substitute for statutory approval.

---

## Roadmap (incremental, not a prerequisite)

1. More rules: margin/open-space tables by height, amenity space, fire access,
   parking dimensions, rooftop structures, inclusive housing.
2. Table-aware PDF ingestion and clause hierarchy reconstruction.
3. Better plan understanding: room/area schedules, dimension chains, title-block
   metadata, PDF vector geometry.
4. Retrieval evaluation on official UDCPR with expert-annotated queries.
5. Grounded-explanation evaluation (citation precision, hallucination audit).

---

## Disclaimer

NiyamAI is a preliminary, technology-assisted compliance tool. It does not
replace official building-plan approval, statutory interpretation by a competent
authority, or the professional judgment of a licensed architect, engineer or
legal adviser. Regulatory values must be verified against the official UDCPR, its
amendments, corrigenda and applicable local-authority notifications. The
software never certifies compliance when mandatory information or verified
evidence is missing.
