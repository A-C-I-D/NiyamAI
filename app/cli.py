"""Command-line interface for headless runs, demos and evaluation."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import APP_NAME, __version__, config
from .db import Database
from .evaluation import DEFAULT_DATASET, format_summary, run_evaluation
from .plans.analyze import analyze_plan
from .rag.llm import LLMClient
from .rag.nl_extract import extract_building_info
from .sample_plan import create_sample_dxf
from .seed import seed_demo, seed_demo_project
from .services import AppService


def _db() -> Database:
    return Database()


def _print_report(report) -> None:
    print(f"\nOverall status: {report.overall_status}")
    print(report.summary)
    print("-" * 78)
    for result in report.results:
        print(f"[{result.status:18}] {result.title}")
        print(f"    proposed: {result.proposed_display} | required: {result.required_display}")
        if result.document_title:
            print(f"    source: {result.document_title}"
                  + (f", Clause {result.clause}" if result.clause else "")
                  + (f", p. {result.page}" if result.page else ""))
        print(f"    {result.explanation}")
        if result.corrective:
            print(f"    corrective: {result.corrective}")
        print()
    if report.missing_information:
        print("Missing information: " + ", ".join(report.missing_information))
    if report.conflicts:
        print("Conflicts: " + "; ".join(report.conflicts))


def cmd_init(args) -> int:
    db = _db()
    print(f"Initialised database: {db.path}")
    return 0


def cmd_seed(args) -> int:
    db = _db()
    results = seed_demo(db)
    for item in results:
        print(f"- {item['title']}: {item['status']}")
    project_id = seed_demo_project(db)
    print(f"Demo project id: {project_id}")
    return 0


def cmd_demo(args) -> int:
    db = _db()
    seed_demo(db)
    project_id = seed_demo_project(db)
    service = AppService(db)
    report = service.check_project(project_id)
    _print_report(report)
    path = service.generate_report(report)
    print(f"Report written to: {path}")
    return 0


def cmd_check(args) -> int:
    db = _db()
    service = AppService(db)
    report = service.check_project(args.project_id)
    _print_report(report)
    if args.report:
        path = service.generate_report(report)
        print(f"Report written to: {path}")
    return 0


def cmd_report(args) -> int:
    db = _db()
    service = AppService(db)
    report = service.get_run_report(args.run_id)
    path = service.generate_report(report, args.out)
    print(f"Report written to: {path}")
    return 0


def cmd_ingest(args) -> int:
    db = _db()
    service = AppService(db)
    result = service.ingest_document({
        "path": args.path,
        "title": args.title or Path(args.path).stem,
        "doc_type": args.type,
        "authority": args.authority,
        "source_url": args.url,
        "publication_date": args.date,
        "version_label": args.version,
        "status": args.status,
        "is_authoritative": args.authoritative,
        "notes": args.notes,
        "supersedes_id": args.supersedes,
    })
    print(f"Document id {result.document_id}: {result.pages} pages, {result.chunks} chunks, "
          f"{result.parameters} parameters")
    for warning in result.warnings:
        print(f"  warning: {warning}")
    return 0


def cmd_list(args) -> int:
    db = _db()
    print("PROJECTS")
    for project in db.list_projects():
        print(f"  {project['id']:>4}  {project['name']}  [{project['building_type']}]  "
              f"status={project['status']}")
    print("\nDOCUMENTS")
    for doc in db.list_documents():
        print(f"  {doc['id']:>4}  {doc['status']:10}  {doc['doc_type']:14}  {doc['title']}")
    return 0


def cmd_nl(args) -> int:
    db = _db()
    result = extract_building_info(args.text, LLMClient.from_db(db))
    print(json.dumps(result, indent=2))
    return 0


def cmd_stats(args) -> int:
    db = _db()
    print(json.dumps(db.stats(), indent=2, default=str))
    return 0


def cmd_sample_plan(args) -> int:
    path = Path(args.out) if args.out else config.plans_dir() / "sample_plan.dxf"
    create_sample_dxf(path)
    print(f"Sample DXF written to: {path}")
    extraction = analyze_plan(path)
    print(f"Method: {extraction.method}")
    for candidate in extraction.candidates:
        print(f"  {candidate['field']:22} {candidate['value']:>10} {candidate['unit']:8} "
              f"confidence={candidate['confidence']:.2f}")
    for warning in extraction.warnings:
        print(f"  warning: {warning}")
    return 0


def cmd_plan(args) -> int:
    extraction = analyze_plan(args.path)
    print(json.dumps(extraction.to_dict(), indent=2, default=str))
    return 0


def cmd_evaluate(args) -> int:
    db = _db()
    if not db.list_documents():
        print("No documents are indexed. Run `python run.py --cli seed` first.")
        return 1
    result = run_evaluation(db, args.dataset, top_k=args.top_k)
    print(format_summary(result))
    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(f"\nMachine-readable report written to: {args.out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="niyamai",
        description=f"{APP_NAME} {__version__} - RAG-grounded UDCPR compliance checking",
    )
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="Initialise the local database")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("seed", help="Seed the demonstration knowledge base and project")
    p.set_defaults(func=cmd_seed)

    p = sub.add_parser("demo", help="Run the complete end-to-end demo and write a PDF report")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("check", help="Run compliance checks for a project")
    p.add_argument("project_id", type=int)
    p.add_argument("--report", action="store_true", help="Also generate a PDF report")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("report", help="Generate a PDF for a stored compliance run")
    p.add_argument("run_id", type=int)
    p.add_argument("--out", help="Output PDF path")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("ingest", help="Ingest a regulatory document")
    p.add_argument("path")
    p.add_argument("--title")
    p.add_argument("--type", default="udcpr")
    p.add_argument("--authority", default="")
    p.add_argument("--url", default="")
    p.add_argument("--date", default="")
    p.add_argument("--version", default="")
    p.add_argument("--status", default="indexed",
                   choices=["indexed", "verified", "demo"])
    p.add_argument("--authoritative", action="store_true")
    p.add_argument("--notes", default="")
    p.add_argument("--supersedes", type=int, default=None)
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("list", help="List projects and documents")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("nl", help="Extract building information from a description")
    p.add_argument("text")
    p.set_defaults(func=cmd_nl)

    p = sub.add_parser("stats", help="Show knowledge-base and project statistics")
    p.set_defaults(func=cmd_stats)

    p = sub.add_parser("sample-plan", help="Generate and analyse a sample DXF plan")
    p.add_argument("--out")
    p.set_defaults(func=cmd_sample_plan)

    p = sub.add_parser("plan", help="Analyse a plan file (PDF/image/DXF/DWG)")
    p.add_argument("path")
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("evaluate", help="Run the reproducible retrieval/compliance evaluation")
    p.add_argument("--dataset", default=str(DEFAULT_DATASET))
    p.add_argument("--top-k", type=int, default=5)
    p.add_argument("--out", help="Write the machine-readable JSON report here")
    p.set_defaults(func=cmd_evaluate)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except Exception as exc:
        print(f"Error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
