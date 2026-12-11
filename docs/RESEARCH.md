# Research methodology

**Working title:** *A RAG-Grounded Hybrid AI and Deterministic Rule Engine for
Explainable Building Regulation Compliance Checking.*

This document describes a reproducible research design that the implementation
supports. It does **not** report validated regulatory performance. The bundled
knowledge base is demonstration data; any metric computed on it must be labelled
accordingly.

## 1. Problem

Building-regulation compliance checking is document-heavy, context-dependent and
consequential. LLM-only approaches can produce fluent but unsupported regulatory
claims, while rule engines alone struggle with natural-language inputs and
explanation. The project tests a hybrid design:

* retrieval supplies clause-level evidence;
* a deterministic engine performs all numeric comparisons;
* an LLM, when enabled, only explains the engine's verdict using the retrieved
  evidence.

## 2. Research questions

**RQ1 — Retrieval.** Can hybrid lexical+dense retrieval with applicability
filters surface the correct UDCPR clause for a building-context query?

**RQ2 — Grounding.** Does restricting explanations to retrieved evidence reduce
unsupported regulatory claims compared with an ungrounded LLM?

**RQ3 — Compliance accuracy.** Does a deterministic rule engine, fed by verified
parameters, reproduce expert compliance classifications across valid, invalid and
boundary cases?

**RQ4 — Missing/conflicting evidence.** Does the system correctly abstain
(`INCOMPLETE`, `UNABLE_TO_DETERMINE`, `CONFLICT`) instead of guessing?

**RQ5 — Plan extraction.** How accurately can PDF/OCR/DXF pipelines recover plot
area, coverage, setbacks, floors, road width and parking, and how much human
correction is required?

## 3. System contribution

1. A clause-level evidence schema (document, version, clause, page, quote,
   conditions, verification).
2. Context-aware parameter resolution with verified-evidence preference and
   explicit conflict detection.
3. A deterministic rule engine that never delegates numeric verdicts to an LLM.
4. Conservative status aggregation that cannot certify compliance on missing
   information or evidence.
5. A reproducible evaluation harness for retrieval, compliance and abstention.
6. An end-to-end desktop implementation suitable for professional workflow
   studies.

## 4. Corpus construction

### 4.1 Official documents

Collect:

* UDCPR 2020 and subsequent official amendments/corrigenda.
* Relevant Government of Maharashtra resolutions and circulars.
* Local-authority development control regulations for the study area.

Record metadata and SHA-256 hashes. Keep versions; do not overwrite.

### 4.2 Ground truth

Two annotators (ideally a licensed architect/engineer and a regulatory expert)
independently:

1. Identify the clause(s) that govern each parameter for a defined building
   context.
2. Extract the numeric requirement, unit, conditions and exceptions.
3. Resolve disagreements; record inter-annotator agreement.
4. Build a gold set of `(context → clause → value → status)` records.

Report Cohen's κ for clause selection and status classification.

### 4.3 Query set

Create 100–200 retrieval queries from realistic user phrasings, stratified by:

* parameter (FSI, coverage, setbacks, height, road, parking, other);
* building type;
* road-width and plot-size bands;
* direct clause wording vs paraphrased user language;
* amendment-sensitive cases.

Each query has one or more acceptable clauses and a supporting span.

### 4.4 Building cases

Create at least 60 cases:

| Category | Count guidance |
|---|---|
| Clearly compliant | 15 |
| Clearly non-compliant | 15 |
| Boundary values (exact limit, ±ε) | 10 |
| Missing building inputs | 8 |
| Missing/unverified evidence | 6 |
| Conflicting provisions | 6 |

Each case records inputs, applicable clauses, expected per-rule status, expected
overall status, and source evidence.

## 5. Conditions and ablations

Run at least:

1. **Full system** (hybrid retrieval + verified parameters + deterministic engine).
2. **Lexical only** (BM25).
3. **Dense only**.
4. **No applicability filtering** (retrieve globally, take top value).
5. **LLM-only baseline** (prompt with the same documents, no rule engine).
6. **Rule engine with unverified parameters** (to measure the effect of
   verification).

The LLM-only baseline must be scored for factual regulatory errors, not fluency.

## 6. Metrics

### 6.1 Retrieval

* **Hit@k** — fraction of queries with an acceptable clause in the top *k*.
* **MRR** — mean reciprocal rank of the first acceptable clause.
* **Clause precision** — fraction of returned clauses that are applicable.
* **Citation coverage** — fraction of returned passages with document, version
  and page metadata.
* **Evidence sufficiency** — fraction of queries where the retrieved set contains
  the value and conditions needed by the rule.

### 6.2 Compliance

* Per-rule accuracy, precision, recall and F1 for `COMPLIANT` vs
  `NON_COMPLIANT`.
* Exact overall-status accuracy across all five statuses.
* **Abstention correctness** — when evidence/input is missing, did the system
  abstain rather than guess?
* **Conflict detection rate** on the conflict set.
* **Boundary accuracy** at exact limits and ±ε.

### 6.3 Explanation quality

* Citation precision: proportion of cited clauses that actually support the
  stated requirement.
* Unsupported-claim rate: regulatory claims without a retrieved source.
* Expert Likert ratings for correctness, clarity and actionability.
* Comparison of grounded vs ungrounded LLM explanations.

### 6.4 Plan extraction

* Field-level precision/recall/MAE against manually measured drawings.
* Human correction count per drawing.
* OCR-only vs text-PDF vs DXF performance.
* Abstention rate when units/annotations are missing.

## 7. Reproducibility

```powershell
python -m pytest
python run.py --cli seed
python run.py --cli evaluate --out evaluation/run.json
```

`evaluation/cases.json` is the versioned dataset. `app/evaluation.py` contains the
metric implementation. The JSON output includes the knowledge-base composition
(verified vs demo) so results cannot be confused with validated performance.

To evaluate an official corpus, ingest the documents, verify parameters, replace
the dataset with expert-validated cases, and set **Require verified documents**.

## 8. Current status (honest reporting)

At the time of writing:

* 34 automated tests pass.
* On the bundled **demonstration** corpus, the evaluation harness reports
  hit@5 = 100%, MRR = 0.875, citation coverage = 100%, and 100% rule/overall
  accuracy on six synthetic cases.

These numbers demonstrate that the harness and pipeline work. They are **not**
evidence of regulatory accuracy and must not be reported as such. The demo corpus
contains 2 documents and 26 parameters, all marked `demo`.

## 9. Threats to validity

* **Corpus validity** — official PDFs may be scanned, poorly ordered or amended;
  extraction errors propagate.
* **Annotation subjectivity** — applicability and exceptions require expert
  judgment; measure agreement.
* **Coverage** — eight core parameters do not cover all UDCPR requirements.
* **Local variation** — local-authority rules may override generic provisions.
* **Plan extraction** — OCR and geometry are noisy; user confirmation is part of
  the workflow and must be measured.
* **LLM variability** — model updates change explanations; pin model versions.
* **Small samples** — synthetic cases can inflate accuracy; use expert cases.

## 10. Publication guidance

* Report verified-corpus results separately from demo results.
* Publish the dataset version, document versions, model versions and prompts.
* Include per-category results, not only aggregate accuracy.
* Report abstention and conflict performance; they are central claims.
* Do not claim legal validity or replacement of statutory approval.
* Include the disclaimer used in the application.

## 11. Ethics and professional responsibility

The system is decision support. It must communicate uncertainty, preserve
evidence, and defer to competent authorities. Do not deploy it in a way that
pressures users to treat an `UNABLE_TO_DETERMINE` result as approval, or that
hides the demonstration-data warning.
