# Regulatory evidence policy

This document defines how regulatory information enters NiyamAI and how it is
allowed to influence a compliance decision. It is the most important operational
policy in the project.

## 1. Source hierarchy

Use, in order:

1. Official UDCPR documents.
2. Official amendments and corrigenda.
3. Official government resolutions and circulars.
4. Official local-authority regulations, notifications and development control
   regulations.

Blogs, commercial websites, YouTube videos, coaching notes and unofficial
summaries may inform background research but **must never** support a compliance
decision. Do not ingest them as authoritative evidence.

## 2. Document metadata

Every upload records:

* title
* type (`udcpr`, `amendment`, `corrigendum`, `circular`, `notification`,
  `supplementary`, `local-authority`)
* issuing authority
* source URL
* publication date
* version / amendment label
* evidence status (`indexed`, `verified`, `demo`, `superseded`)
* authoritative flag
* supersedes link (explicit only)
* SHA-256 hash (duplicate detection)

A newer upload does **not** automatically override an older document. Marking a
document superseded is a deliberate administrator action.

## 3. What counts as evidence

A compliance decision needs a numeric parameter with:

* source document
* document version/status
* clause number (where available)
* page number (where available)
* verbatim supporting quote
* applicability conditions
* verification state

The report exposes this for every rule. If any of it is missing, the engine does
not invent it.

## 4. Verification checklist

For each extracted parameter:

- [ ] The document is the correct official version.
- [ ] The clause number matches the source.
- [ ] The page number is correct.
- [ ] The quote appears verbatim on that page.
- [ ] The numeric value and unit are correct.
- [ ] The applicability conditions match the clause (building type, road width,
      plot area, height, authority, occupancy).
- [ ] Any proviso, exception or footnote is captured as a separate condition or
      parameter.
- [ ] The parameter is marked verified.
- [ ] The document is marked verified only after all parameters are checked.

Use **Knowledge Base → Add / verify parameter** for manual entry. Use the
parameter table's **Verify selected** action after checking a row.

## 5. Conditions and specificity

Conditions are stored as JSON, for example:

```json
{
  "building_types": ["residential"],
  "min_road_width": 9,
  "max_road_width": 11.99,
  "min_plot_area": 1000
}
```

At resolution time:

1. Only parameters whose conditions match the building context are considered.
2. Verified evidence outranks unverified/demo evidence.
3. The most specific matching condition set wins.
4. Equal specificity with different values is a **conflict**, not a choice.
5. Missing matching evidence is **unable to determine**.

Boundary values matter. If a clause says "less than 12 m", do not encode
`max_road_width: 12` because 12 would match. Use an explicit exclusive boundary
in the condition (for example `11.99`) or add a dedicated condition key.

## 6. Supersession and amendments

* Amendments are separate documents.
* An amendment that changes a value should carry more specific conditions or a
  later version; do not overwrite history.
* If two provisions both apply and conflict, the engine reports `CONFLICT`.
* If you intentionally supersede a document, use **Mark superseded** or select
  "Supersedes" during upload. The audit log records the action.

## 7. Demonstration data

The bundled `data/regulations/seed/*.md` files are explicitly labelled
**NOT AUTHORITATIVE**. They exist so the application can be evaluated before
official documents are available.

* Document status: `demo`
* Parameters: unverified
* Reports: prominent demonstration banner
* Settings: **Require verified documents** rejects them

Do not cite demo values in professional work or research as regulatory facts.

## 8. Audit and reproducibility

The `audit_log` records document ingestion, status changes, parameter
verification, project edits, plan-value application, compliance runs and report
generation. Compliance runs store the full result snapshot, building context,
missing information and conflicts, so a report can be regenerated later.

## 9. Prohibited behaviour

The software must never:

* fabricate a clause number or page;
* assume a missing building value;
* use general LLM knowledge as a substitute for retrieved evidence;
* silently choose between conflicting provisions;
* mark a project compliant while mandatory information or evidence is missing;
* treat an unofficial summary as an authoritative source.

If you find any code path that violates these rules, treat it as a defect.
