# Testing and validation

## Running

```powershell
python -m pytest
python -m pytest -v
python -m pytest --cov=app --cov-report=term-missing
```

Current result: **39 passed** on Python 3.13 / Windows. `compileall` also
completed successfully after the current changes.

## Test matrix

| Area | Test file | Cases |
|---|---|---|
| Persistence | `tests/test_db.py` | project CRUD, floor areas, settings, document/parameter lifecycle, stats |
| Ingestion | `tests/test_rag.py` | demo ingestion, duplicate hash detection, document filtering |
| Retrieval | `tests/test_rag.py` | FSI clause retrieval, citations, metadata filter |
| Resolution | `tests/test_rag.py` | most-specific selection, amendment override, commercial context, unmatched context, verified-only policy, conflict detection |
| Rule engine | `tests/test_engine.py` | demo non-compliance, boundary compliance, just-over-boundary, missing inputs, empty knowledge base, verified-only abstention, conflict, floor-area override, persisted run reload, validation |
| Free-text parsing | `tests/test_nl.py` | core fields, G+N notation, missing-field reporting |
| Plan analysis | `tests/test_plans.py` | DXF geometry/annotations/blocks, PDF text, image without OCR, DWG instructions, unsupported format, applying candidates |
| Public plan validation | `tests/test_plan_reference_samples.py` | Real residential, hall and showroom DXFs must recover overall dimensions from blocks without guessing site regulatory fields |
| Report | `tests/test_report.py` | PDF signature/size, key sections, evidence clause, demonstration banner, service path |

## What the tests assert

### Compliance correctness

* Exact boundary values are compliant (`FSI = 1.200`, coverage `55%`, height
  `15.0 m`, parking `6/6`).
* A value just above a maximum is non-compliant.
* Missing built-up area yields `INCOMPLETE`, not a guessed value.
* An empty knowledge base yields `UNABLE_TO_DETERMINE` for every rule and no
  fabricated required values.
* `require_verified_docs=true` rejects demonstration evidence.
* Two verified values at the same specificity yield `CONFLICT`.
* Floor-wise areas override the single total area.

### Evidence traceability

* Every non-empty result carries a document, clause and page where available.
* The demo FSI result cites Clause 5.2, page 12.
* The report contains the clause and the demonstration warning.
* Retrieval results always include a document title and status.

### Safety properties

* No OCR → no plan candidates, only warnings.
* Unknown DXF units → geometry skipped; text annotations still parsed.
* DWG without converter → instructions, no candidates.
* Unsupported file formats raise a clear error.
* Duplicate uploads reuse the existing document.

## Reproducible evaluation

```powershell
python run.py --cli seed
python run.py --cli evaluate --out evaluation/run.json
```

Dataset: `evaluation/cases.json` (8 retrieval cases, 6 compliance cases, 19 rule
expectations).

Metrics:

* hit@5
* MRR
* citation coverage
* per-rule accuracy
* overall-status accuracy

On the bundled demonstration corpus the harness reports hit@5 = 100%, MRR =
0.875, citation coverage = 100%, rule accuracy = 100%, overall accuracy = 100%.
This is a pipeline check on **demo data**, not a validated regulatory result. See
`docs/RESEARCH.md`.

## Manual QA checklist

1. Launch `python run.py`; all six pages open without errors.
2. Seed demo data; documents appear as `demo`; parameters appear unverified.
3. Create a project with missing fields; save succeeds as draft.
4. Run compliance; missing fields appear as `INCOMPLETE`.
5. Edit the project with complete values; run; statuses update.
6. Select a result; evidence and explanation appear.
7. Generate PDF; open it; verify overall status, table, evidence and disclaimer.
8. Analyse `python run.py --cli sample-plan` output; confirm candidates.
9. Apply selected plan values; confirm project fields change.
10. Mark a document superseded; confirm it disappears from active resolution.
11. Enable "Require verified documents"; confirm demo results become `UNABLE`.
12. Configure an invalid LLM endpoint; confirm compliance still runs with template
    explanations.

## Adding tests

* Use the `db` fixture (isolated temporary data directory) and `seeded` fixture.
* Build projects with `make_project()` from `tests/conftest.py`.
* Never assert on wall-clock text or report filenames.
* For new rules, add a boundary case and an abstention case.
* For new extraction fields, add both a positive case and a “no reliable value”
  case.

## Known test-environment notes

* `fitz` emits a deprecation warning on PyMuPDF 2.x; functionality is unaffected.
* OCR tests adapt to whether Tesseract is installed.
* DWG tests do not require the ODA converter.
