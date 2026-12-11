# Plan extraction validation

## DXF block and dimension support

The bundled public DXFs each store their drawing in a block inserted into
modelspace. The previous analyzer only visited modelspace entities, so all
three returned zero entities beyond the outer `INSERT` and no useful output.
The analyzer now expands transformed block contents, reads numeric text from
dimension layers using the declared `$INSUNITS`, and shows those measurements in
the Plan Analysis review panel. Dimensions remain review-only and are not
automatically mapped to project fields.

| Reference drawing | Known overall dimensions | Extracted | Plot / road / setback guessed |
|---|---:|---:|---:|
| Residential 5-bedroom | 22 × 13 m | 22.0 m, 13.0 m | No |
| Multipurpose hall | 24.5 × 15.5 m | 24.5 m, 15.5 m | No |
| Car showroom | 30.5 × 20.25 m | 30.5 m, 20.25 m | No |

The checks are automated in `tests/test_plan_reference_samples.py`. The source
drawings and their attribution are listed in [`test-plans/README.md`](../test-plans/README.md).

## Labeled workflow fixture

The synthetic labeled DXF and PDF provide the known-value checks for project
fields such as plot area, coverage, built-up area, road width, setbacks, height,
floors and parking. Tests assert the exact values and source provenance. Every
candidate still requires user review before application.

## Limits of this validation

This validates nested-block traversal and dimension-label conversion on three
architectural floor plans; it does not establish general plan-understanding
accuracy. These drawings do not contain a trusted site boundary/access plan, so
the absence of site-field candidates is the expected result. Real site-plan
validation still needs a representative sample with expert-checked ground
truth, including different CAD conventions, units, layers, rotated plots,
multiple buildings and scanned PDFs. The extraction remains assistive and must
not be used as a compliance verdict.
