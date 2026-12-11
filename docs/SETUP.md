# Setup and operation

## 1. Prerequisites

* Python **3.11+** (tested on Python 3.13, Windows 11)
* Windows is the primary target; Linux and macOS work with the same Python stack
  (Qt platform plugins are bundled with PySide6).
* No internet connection is required at runtime.

## Local use and readiness

This is a local, single-user desktop application. No login or account setup is
needed for one person using it on their own computer; the SQLite database and
settings are stored locally. The app does not provide user roles, shared
workspaces, or access control for a network-hosted deployment.

The seeded regulatory parameters are demonstration content. An official
UDCPR consolidation through 30 January 2024 is bundled for search, but is not
ingested or verified automatically. Before using results for a real project,
index the source, check for later applicable amendments and local-authority
notifications, then verify each parameter against its clause and page. Plan
extraction is conservative: use the labelled
examples in [test-plans](../test-plans/README.md) for known-value checks, and
review all extracted candidates against the source plan.

## 2. Install

```powershell
cd C:\Users\user\Desktop\Projects\NiyamAI
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

On Linux/macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 3. Run

```powershell
python run.py
```

The first launch creates:

```
data/
├── niyamai.db
├── regulations/
│   ├── UDCPR-2020-updated-2024-01-30.pdf  # official search-only source
│   └── seed/                 # demonstration extracts
├── reports/
└── plans/
```

### First-run checklist

1. **Knowledge Base → Index official UDCPR source** to make the bundled
   consolidation searchable. It remains indexed and no regulatory values are
   extracted from it. See [`REGULATORY_SOURCES.md`](REGULATORY_SOURCES.md).
2. **Seed demonstration data** only for an illustrative workflow test, or use
   **Upload document** for other applicable official sources.
3. Add and verify parameters against the actual clauses and project context
   (see `REGULATORY_EVIDENCE.md`).
4. **Settings → Require verified documents** before evaluating real projects.
5. Create a project and run the compliance check.

## 4. Command-line quick test

```powershell
python run.py --cli demo
python run.py --cli evaluate
```

Expected: a non-compliant demo project with 5 violations, a PDF report, and
retrieval/compliance metrics on the demo corpus.

## 5. Optional OCR (scanned plans)

1. Install Tesseract OCR for Windows (UB Mannheim build).
2. `pip install pytesseract`
3. Either add Tesseract to `PATH` or set:

```powershell
$env:TESSERACT_CMD="C:\Program Files\Tesseract-OCR\tesseract.exe"
```

If OCR is unavailable the application explicitly reports that it cannot read
scanned plans; it does not guess measurements.

## 6. Optional DWG support

NiyamAI reads DXF natively with `ezdxf`. For DWG:

* Preferred: export a DXF from CAD and upload it.
* Or place a same-name `.dxf` next to the `.dwg`.
* Or install the free **ODA File Converter**; `ezdxf.addons.odafc` is used when
  available.

## 7. Optional local LLM (Ollama)

```powershell
ollama pull qwen3.5:9b
ollama serve
```

Then in **Settings**:

* Provider: `ollama`
* Model: `qwen3.5:9b`
* Base URL: `http://localhost:11434`
* Explanation mode: `ai`

These are the application defaults, so a fresh install already points at the
local Ollama server.

Click **Test connection**.

## 8. Optional OpenAI-compatible LLM

Settings:

* Provider: `openai`
* Base URL: `https://api.openai.com/v1` (or a local OpenAI-compatible server)
* Model: e.g. `gpt-4o-mini`
* API key

Or use `.env` (copy `.env.example`):

```
NIYAMAI_LLM_PROVIDER=openai
NIYAMAI_LLM_MODEL=gpt-4o-mini
NIYAMAI_LLM_BASE_URL=https://api.openai.com/v1
NIYAMAI_LLM_API_KEY=sk-...
```

The LLM is optional. All compliance verdicts and template explanations work
offline.

## 9. Data location and reset

Default: `<project>/data`.

Override:

```powershell
$env:NIYAMAI_DATA_DIR="D:\niyamai-data"
python run.py
```

To reset everything, close the application and delete `niyamai.db` (and
optionally the uploaded regulations/reports). Seed data can be re-ingested from
the Knowledge Base screen.

## 10. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `ModuleNotFoundError: PySide6` | Activate the virtual environment and reinstall requirements |
| `ModuleNotFoundError: requests` | Activate the virtual environment and run `python -m pip install -r requirements.txt` |
| Qt platform plugin error on Linux | Install the distribution's Qt/XCB runtime packages; PySide6 bundles most plugins |
| "The PDF is password protected" | Remove the PDF password before ingestion |
| Scanned PDF has little text | Install Tesseract + pytesseract, or obtain a text-based PDF |
| DWG not supported | Convert to DXF or install ODA File Converter |
| DXF geometry skipped | Drawing does not declare `$INSUNITS`; set units in CAD and re-export |
| "Unable to determine" for every rule | Knowledge base is empty or no verified parameters match the building context |
| LLM test fails | Check provider, base URL, model name, API key, and network/firewall |
| Report shows demonstration warning | Demo/unverified evidence was used; ingest and verify official documents |

## 11. Verification commands

```powershell
python -m compileall -q app run.py
python -m pytest
python run.py --cli evaluate
```

## 12. Packaging (optional)

The application is a normal Python package. If you need a single executable,
PyInstaller can be used with `run.py` as the entry point and the `app`,
`data/regulations/seed`, the bundled `data/regulations/UDCPR-2020-updated-2024-01-30.pdf`,
and `app/rules/definitions.json` files included as data.
Packaging is not required for development or evaluation.

