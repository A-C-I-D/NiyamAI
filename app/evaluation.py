"""Reproducible evaluation harness for retrieval and compliance accuracy.

This is deliberately small and transparent: it loads a JSON dataset, runs the
real retriever and the real rule engine, and reports per-case outcomes plus
aggregate metrics. It does not invent results and it labels the knowledge base
used (verified vs demonstration).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .db import Database
from .rag.retriever import Retriever
from .rules.engine import ComplianceEngine

DEFAULT_DATASET = Path(__file__).resolve().parent.parent / "evaluation" / "cases.json"


def load_dataset(path: str | Path | None = None) -> dict[str, Any]:
    path = Path(path) if path else DEFAULT_DATASET
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    data.setdefault("retrieval", [])
    data.setdefault("compliance", [])
    return data


def evaluate_retrieval(db: Database, cases: list[dict[str, Any]], top_k: int = 5) -> dict[str, Any]:
    retriever = Retriever(db)
    outcomes = []
    hits = 0
    reciprocal_rank = 0.0
    citation_ok = 0
    total_results = 0

    for case in cases:
        results = retriever.search(case["query"], top_k=top_k)
        expected_clause = case.get("expected_clause")
        expected_text = (case.get("expected_text") or "").lower()
        rank = None
        for index, result in enumerate(results, start=1):
            clause_match = expected_clause and result.clause == expected_clause
            text_match = expected_text and expected_text in (result.text or "").lower()
            if clause_match or text_match:
                rank = index
                break
        if rank is not None:
            hits += 1
            reciprocal_rank += 1.0 / rank
        for result in results:
            total_results += 1
            if result.document_title and result.document_status:
                citation_ok += 1
        outcomes.append({
            "id": case.get("id"),
            "query": case["query"],
            "expected_clause": expected_clause,
            "expected_text": case.get("expected_text"),
            "rank": rank,
            "hit": rank is not None,
            "top_results": [
                {
                    "document": r.document_title,
                    "status": r.document_status,
                    "clause": r.clause,
                    "page": r.page,
                    "score": r.score,
                }
                for r in results
            ],
        })

    n = max(len(cases), 1)
    return {
        "cases": outcomes,
        "top_k": top_k,
        "hit_at_k": round(hits / n, 4),
        "mrr": round(reciprocal_rank / n, 4),
        "citation_coverage": round(citation_ok / max(total_results, 1), 4),
        "case_count": len(cases),
    }


def evaluate_compliance(db: Database, cases: list[dict[str, Any]]) -> dict[str, Any]:
    engine = ComplianceEngine(db)
    outcomes = []
    rule_correct = 0
    rule_total = 0
    overall_correct = 0
    overall_total = 0

    for case in cases:
        project = dict(case["project"])
        project.setdefault("id", None)
        report = engine.run(project, persist=False)
        by_key = {r.parameter_key: r for r in report.results}
        expected = case.get("expected", {})
        case_rules = []
        for key, expected_status in expected.items():
            actual = by_key.get(key)
            actual_status = actual.status if actual else "MISSING_RULE"
            correct = actual_status == expected_status
            rule_total += 1
            rule_correct += 1 if correct else 0
            case_rules.append({
                "parameter_key": key,
                "expected": expected_status,
                "actual": actual_status,
                "correct": correct,
            })
        overall_expected = case.get("expected_overall")
        overall_actual = report.overall_status
        overall_correct_case = None
        if overall_expected:
            overall_total += 1
            overall_correct_case = overall_expected == overall_actual
            overall_correct += 1 if overall_correct_case else 0
        outcomes.append({
            "id": case.get("id"),
            "name": case.get("name"),
            "overall_expected": overall_expected,
            "overall_actual": overall_actual,
            "overall_correct": overall_correct_case,
            "demo_data_used": report.demo_data_used,
            "rules": case_rules,
        })

    return {
        "cases": outcomes,
        "rule_accuracy": round(rule_correct / max(rule_total, 1), 4),
        "overall_accuracy": round(overall_correct / max(overall_total, 1), 4),
        "rule_checks": rule_total,
        "case_count": len(cases),
    }


def run_evaluation(db: Database, dataset_path: str | Path | None = None,
                   top_k: int = 5) -> dict[str, Any]:
    dataset = load_dataset(dataset_path)
    documents = db.list_documents(include_superseded=False)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset": str(dataset_path or DEFAULT_DATASET),
        "knowledge_base": {
            "documents": len(documents),
            "verified_documents": sum(1 for d in documents if d["status"] == "verified"),
            "demo_documents": sum(1 for d in documents if d["status"] == "demo"),
            "parameters": db.count_parameters(),
        },
        "retrieval": evaluate_retrieval(db, dataset["retrieval"], top_k=top_k),
        "compliance": evaluate_compliance(db, dataset["compliance"]),
    }


def format_summary(result: dict[str, Any]) -> str:
    retrieval = result["retrieval"]
    compliance = result["compliance"]
    kb = result["knowledge_base"]
    lines = [
        "NiyamAI evaluation summary",
        "=" * 60,
        f"Dataset: {result['dataset']}",
        f"Knowledge base: {kb['documents']} docs ({kb['verified_documents']} verified, "
        f"{kb['demo_documents']} demo), {kb['parameters']} parameters",
        "",
        f"Retrieval: hit@{retrieval['top_k']}={retrieval['hit_at_k']:.2%} | "
        f"MRR={retrieval['mrr']:.4f} | citation coverage={retrieval['citation_coverage']:.2%}",
    ]
    for case in retrieval["cases"]:
        mark = "PASS" if case["hit"] else "FAIL"
        lines.append(f"  [{mark}] {case['id']}: rank={case['rank']} query={case['query']!r}")
    lines.append("")
    lines.append(
        f"Compliance: rule accuracy={compliance['rule_accuracy']:.2%} "
        f"({compliance['rule_checks']} checks) | "
        f"overall-status accuracy={compliance['overall_accuracy']:.2%}")
    for case in compliance["cases"]:
        mark = "PASS" if all(r["correct"] for r in case["rules"]) else "FAIL"
        lines.append(f"  [{mark}] {case['id']}: {case['name']} "
                     f"(overall {case['overall_actual']})")
        for rule in case["rules"]:
            if not rule["correct"]:
                lines.append(
                    f"      - {rule['parameter_key']}: expected {rule['expected']}, "
                    f"got {rule['actual']}")
    if kb["verified_documents"] == 0:
        lines.append("")
        lines.append(
            "NOTE: no verified documents are present. Metrics reflect demonstration data and "
            "must not be reported as validated regulatory performance.")
    return "\n".join(lines)
