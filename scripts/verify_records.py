"""Validate the released records without downloading issuer files or calling a model.

This verifies artifact identity, references and authored arithmetic. It does not
prove that a filing supports a claim, independently validate source facts, or
evaluate a model. The complete private harness has stricter source requirements.
"""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmark"))
from india_finance_bench.core import strict_json
from india_finance_bench.runtime import Calculator


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_checksums(root: Path) -> int:
    root = root.resolve()
    seen = set()
    for line in (root / "SHA256SUMS").read_text().splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        require(match is not None, "malformed checksum line")
        digest, name = match.groups()
        relative = Path(name)
        require(not relative.is_absolute() and ".." not in relative.parts, "unsafe checksum path")
        require(name not in seen, f"duplicate checksum path: {name}")
        seen.add(name)
        target = root / relative
        require(not target.is_symlink() and target.resolve().is_relative_to(root), "unsafe checksum target")
        require(target.is_file(), f"missing file: {name}")
        require(hashlib.sha256(target.read_bytes()).hexdigest() == digest, f"checksum mismatch: {name}")
    manifest = root / "SHA256SUMS"
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and p != manifest}
    require(actual == seen, "checksum list must cover every package file except SHA256SUMS")
    return len(seen)


def records(path: Path, key: str):
    rows = [strict_json(line) for line in path.read_text().splitlines() if line.strip()]
    result = {}
    for row in rows:
        require(isinstance(row, dict) and isinstance(row.get(key), str), f"invalid {key}")
        require(row[key] not in result, f"duplicate {key}: {row[key]}")
        result[row[key]] = row
    return result


def verify(root: Path):
    files = verify_checksums(root)
    tasks = records(root / "data/tasks/dev.jsonl", "task_id")
    gold = records(root / "data/gold/dev.jsonl", "task_id")
    require(set(tasks) == set(gold), "task/key membership mismatch")
    manifest = strict_json((root / "data/sources/manifest.json").read_text())
    sources = {s["doc_id"]: s for s in manifest["sources"]}
    require(len(sources) == len(manifest["sources"]), "duplicate source ID")
    calculator = Calculator()
    numeric = 0
    fields = 0
    for task_id, task in tasks.items():
        require(set(task["source_ids"]) <= set(sources), f"unknown source: {task_id}")
        schemas = {s["field"]: s for s in task["answer_schema"]}
        checks = {c["field"]: c for c in gold[task_id]["checks"]}
        require(len(schemas) == len(task["answer_schema"]), f"duplicate schema field: {task_id}")
        require(len(checks) == len(gold[task_id]["checks"]), f"duplicate check: {task_id}")
        require(set(schemas) == set(checks), f"field mismatch: {task_id}")
        for field, check in checks.items():
            fields += 1
            loc = f"{task_id}.{field}"
            require((check["kind"], check["unit"]) == (schemas[field]["kind"], schemas[field]["unit"]), f"schema mismatch: {loc}")
            evidence = {(e["doc_id"], e["page"]) for e in check["evidence"]}
            require(bool(evidence), f"missing evidence: {loc}")
            for doc, page in evidence:
                require(doc in task["source_ids"], f"evidence outside task: {loc}")
                require(type(page) is int and 1 <= page <= sources[doc]["page_count"], f"page outside source: {loc}")
            for route in check.get("evidence_sets", []):
                points = {(e["doc_id"], e["page"]) for e in route}
                require(bool(points) and points <= evidence, f"invalid evidence route: {loc}")
            if check["kind"] == "number":
                require(type(check["expected"]) in (int, float), f"invalid number: {loc}")
                expected, tolerance = Decimal(str(check["expected"])), Decimal(str(check["abs_tol"]))
                require(expected.is_finite() and tolerance.is_finite() and tolerance >= 0, f"non-finite or negative parameter: {loc}")
                derivation = gold[task_id]["derivation"][field]
                actual = Decimal(calculator.calculate(derivation["calculator_expression"])["decimal"])
                require(abs(actual - expected) <= tolerance, f"authored arithmetic mismatch: {loc}")
                numeric += 1
    return {"artifact_files_verified": files, "tasks": len(tasks), "answer_fields": fields,
            "numeric_derivations_recomputed": numeric, "sources": len(sources),
            "tracks": dict(Counter(t["track"] for t in tasks.values())),
            "source_bytes_inspected": False, "semantic_entailment_evaluated": False,
            "model_evaluation_performed": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", type=Path, default=ROOT / "datasets/depth6-60")
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.records), indent=2))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(f"Verification failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
