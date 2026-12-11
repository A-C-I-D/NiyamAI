# NiyamAI plan-analysis test files

These drawings are for checking file loading and extraction behavior. They are
not compliant designs, approved plans, or construction documents. Do not use
their values for a regulatory decision.

## Start with the labelled fixtures

Run `python test-plans/generate_fixtures.py` from the project root to recreate
the two synthetic fixtures:

* `niyamai-labelled-residential-500sqm.dxf`
* `niyamai-labelled-residential-500sqm.pdf`

Both intentionally contain explicit labels and should produce these candidate
values in **Plan Analysis**:

| Field | Expected value |
|---|---:|
| Plot area | 500 sq.m |
| Coverage area | 320 sq.m |
| Built-up area | 900 sq.m |
| Road width | 15 m |
| Front setback | 3 m |
| Side setback | 2 m |
| Rear setback | 2 m |
| Building height | 12 m |
| Floors | 4 |
| Parking spaces | 6 |

The DXF also contains a 20 m by 25 m plot, a 16 m by 20 m building footprint,
semantic `PLOT`, `BUILDING`, `ROAD`, and `PARKING` layers, and declared
millimetre units. The PDF includes the same explicit callouts on a schematic
drawing. Review every result against the source drawing before applying it.

## Public sample drawings

These real-world reference drawings provide additional formats and layer/text
patterns. They are openly licensed; the license or attribution for each file
is recorded here:

| File | Source and license | Expected app behavior |
|---|---|---|
| `residential-5-bedroom-22x13m.dxf` | [Innerscene source](https://www.innerscene.com/tools/library/drawings/five-bedroom-house-floor-plan-22-x-13-m-1-100-casa-de-5-quar-5b07e548), CC0 public domain | Opens as DXF; generic CAD layers do not reliably identify supported project fields. |
| `multipurpose-hall-24x15m.dxf` | [Innerscene source](https://www.innerscene.com/tools/library/drawings/multipurpose-hall-plan-1-100-24-x-15-m-with-stage-and-courts-3e02c603), CC0 public domain | Opens as DXF; generic CAD layers do not reliably identify supported project fields. |
| `car-showroom-30x20m.dxf` | [Innerscene source](https://www.innerscene.com/tools/library/drawings/car-showroom-plan-1-100-sales-floor-30-x-20-m-0274b7d3), CC0 public domain | Opens as DXF; generic CAD layers do not reliably identify supported project fields. |
| `floor-plan-wikimedia-commons.pdf` | [Wikimedia Commons source](https://commons.wikimedia.org/wiki/File:Floor_Plan.pdf), Zaidaudi, [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | Opens as a text PDF; room names alone are not mapped to regulatory fields. |

The public drawings contain a single modelspace block insert. The analyzer now
expands nested DXF blocks and reads their CAD dimension text. It recovers the
overall dimensions shown in each drawing, but does not infer site-regulatory
values such as plot area, access-road width, or site setbacks from a floor plan.
That abstention is deliberate: these are architectural floor plans, not site
plans. See [the extraction validation report](../docs/PLAN_EXTRACTION_VALIDATION.md).

The public drawings are also regression checks for **abstention**: they are
architectural floor plans, not site plans, so the extractor must not invent a
plot area, road width, or site setback from room geometry. These checks live in
`tests/test_plan_reference_samples.py`. Reliable extraction of regulatory site
fields still needs representative site plans with trusted annotations and
field-by-field accuracy targets.

## In the app

Open **Plan Analysis** and choose **Choose a test plan**, or click **Try a sample
plan** from the dashboard to load the labelled DXF directly. Select the labelled
PDF from this folder to check PDF text extraction. The app only applies checked
values after you select a project and confirm them.
