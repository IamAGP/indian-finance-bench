"""Deterministic value and citation-location grading, separate from agent tools."""
from __future__ import annotations

from collections import Counter
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Any

from .core import BenchError, Dataset, MAX_LINE_BYTES, identifier, read_text, strict_json, valid_value
from .identity import receipt_identity


def answer_errors(answer: Any, schema: dict, dataset: Dataset, task: dict) -> list[str]:
    errors = []
    if not isinstance(answer, dict):
        return ["answer must be an object"]
    if set(answer) != {"value", "unit", "citations"}:
        errors.append("answer must contain exactly value, unit, citations")
    if not valid_value(answer.get("value"), schema["kind"]):
        errors.append(f"invalid {schema['kind']} value")
    if answer.get("unit") != schema["unit"]:
        errors.append("unit mismatch")
    citations = answer.get("citations")
    if not isinstance(citations, list) or not citations:
        errors.append("citations must be a nonempty array")
        return errors
    seen = set()
    for citation in citations:
        if not isinstance(citation, dict) or set(citation) != {"doc_id", "page"}:
            errors.append("citation must contain exactly doc_id, page")
            continue
        doc, page = citation["doc_id"], citation["page"]
        if not identifier(doc) or type(page) is not int or page <= 0:
            errors.append("invalid citation location")
            continue
        location = (doc, page)
        if location in seen:
            errors.append("duplicate citation")
        seen.add(location)
        if doc not in task["source_ids"]:
            errors.append("citation outside task sources")
        if location not in dataset.pages:
            errors.append("citation page not found")
    return errors


def value_matches(answer: dict, check: dict) -> bool:
    value, expected = answer.get("value"), check["expected"]
    if not valid_value(value, check["kind"]) or answer.get("unit") != check["unit"]:
        return False
    if check["kind"] == "number":
        # Decimal string conversion avoids float subtraction near declared tolerance.
        with localcontext() as context:
            context.prec = 400
            if check.get("integer_required") is True:
                number = Decimal(str(value))
                if number != number.to_integral_value():
                    return False
            return abs(Decimal(str(value)) - Decimal(str(expected))) <= Decimal(str(check["abs_tol"]))
    if check["kind"] == "string":
        return value.strip() in {label.strip() for label in [expected, *check.get("accepted_strings", [])]}
    return set(value) == set(expected)


def citation_matches(answer: dict, check: dict, errors: list[str]) -> bool:
    # Location matching is NOT semantic entailment or verification of a derivation.
    if any("citation" in error for error in errors):
        return False
    locations = {(c["doc_id"], c["page"]) for c in answer["citations"]}
    expected = {(e["doc_id"], e["page"]) for e in check["evidence"]}
    if not locations or not locations <= expected:
        return False
    if "evidence_sets" in check:
        return any({(item["doc_id"], item["page"]) for item in group} <= locations
                   for group in check["evidence_sets"])
    return expected <= locations if check["evidence_policy"] == "all" else bool(expected & locations)


def citation_diagnostics(answer: Any, check: dict, errors: list[str]) -> dict[str, Any]:
    """Explain reviewed-location checks without claiming semantic entailment."""
    if not isinstance(answer, dict) or any("citation" in error for error in errors):
        return {"status": "invalid_citation_format_or_location", "review_required": False,
                "reviewed_evidence_set_covered": False, "unadjudicated_locations": []}
    locations = {(c["doc_id"], c["page"]) for c in answer["citations"]}
    expected = {(e["doc_id"], e["page"]) for e in check["evidence"]}
    groups = [{(e["doc_id"], e["page"]) for e in group} for group in check.get("evidence_sets", [])]
    if not groups:
        groups = [expected] if check["evidence_policy"] == "all" else [{e} for e in expected]
    covered = any(group <= locations for group in groups)
    unfamiliar = locations - expected
    return {"status": "needs_evidence_adjudication" if unfamiliar else
                      ("reviewed_locations_sufficient" if covered else "reviewed_evidence_incomplete"),
            "review_required": bool(unfamiliar), "reviewed_evidence_set_covered": covered,
            "unadjudicated_locations": [{"doc_id": doc, "page": page} for doc, page in sorted(unfamiliar)],
            "semantic_entailment_evaluated": False}


class Grader:
    def __init__(self, dataset: Dataset):
        if dataset.public or not dataset.report.valid:
            raise BenchError("grader requires a validated private dataset")
        self.dataset = dataset

    def grade_file(self, path: Path, task_ids: list[str] | None = None) -> dict[str, Any]:
        rows, issues = [], []
        # Preserve Unicode line/paragraph separators inside valid JSON strings.
        for line_number, line in enumerate(read_text(path).split("\n"), 1):
            if not line.strip():
                continue
            try:
                if len(line.encode("utf-8")) > MAX_LINE_BYTES:
                    raise BenchError("submission line too large")
                rows.append(strict_json(line))
            except BenchError as exc:
                issues.append({"line": line_number, "error": str(exc)})
        return self.grade(rows, task_ids, issues)

    def grade(self, rows: list[Any], task_ids: list[str] | None = None,
              initial_issues: list[dict] | None = None) -> dict[str, Any]:
        selected = list(self.dataset.tasks) if task_ids is None else task_ids
        if not selected or len(selected) != len(set(selected)) or not set(selected) <= set(self.dataset.tasks):
            raise BenchError("task subset must contain unique known task IDs and cannot be empty")
        issues = list(initial_issues or [])
        submissions, duplicate_ids = {}, set()
        counts = Counter()
        for index, row in enumerate(rows):
            if not isinstance(row, dict) or not identifier(row.get("task_id")):
                issues.append({"row": index + 1, "error": "submission requires valid task_id object"})
                continue
            task_id = row["task_id"]
            counts[task_id] += 1
            if counts[task_id] > 1:
                duplicate_ids.add(task_id)
                issues.append({"task_id": task_id, "error": "duplicate task ID"})
            if task_id not in selected:
                issues.append({"task_id": task_id, "error": "unexpected task ID (outside evaluation scope)"})
                continue
            if task_id not in submissions:
                submissions[task_id] = row
        task_results = []
        total_weight = value_weight = citation_weight = joint_weight = 0.0
        for task_id in selected:
            task, gold = self.dataset.tasks[task_id], self.dataset.gold[task_id]
            row = submissions.get(task_id)
            task_errors = []
            if row is None:
                task_errors.append("missing task submission")
            elif set(row) != {"task_id", "answers"}:
                task_errors.append("submission must contain exactly task_id, answers")
            if task_id in duplicate_ids:
                task_errors.append("duplicate task ID")
            answers = row.get("answers") if row else None
            if not isinstance(answers, dict):
                task_errors.append("answers must be an object")
                answers = {}
            schemas = {schema["field"]: schema for schema in task["answer_schema"]}
            missing = sorted(set(schemas) - set(answers))
            unexpected = sorted(set(answers) - set(schemas))
            if missing:
                task_errors.append("missing answer fields: " + ", ".join(missing))
            if unexpected:
                task_errors.append("unexpected answer fields: " + ", ".join(unexpected))
            check_results = []
            for check in gold["checks"]:
                field = check["field"]
                answer = answers.get(field)
                errors = answer_errors(answer, schemas[field], self.dataset, task)
                value_ok = isinstance(answer, dict) and value_matches(answer, check)
                citation_ok = isinstance(answer, dict) and citation_matches(answer, check, errors)
                citation_detail = citation_diagnostics(answer, check, errors)
                semantic_review = (isinstance(answer, dict) and check['kind'] == 'string'
                                   and valid_value(answer.get('value'), 'string')
                                   and answer.get('unit') == check['unit']
                                   and answer['value'].strip() not in
                                   {label.strip() for label in [check['expected'], *check.get('accepted_strings', [])]})
                answer_detail = {"status": "unrecognized_label_needs_adjudication" if semantic_review
                                 else ("deterministic_match" if value_ok else "deterministic_mismatch"),
                                 "review_required": semantic_review, "semantic_judge_run": False}
                # Bad object shape invalidates both; otherwise retain separate diagnostics.
                if not isinstance(answer, dict) or set(answer) != {"value", "unit", "citations"}:
                    value_ok = citation_ok = False
                if task_id in duplicate_ids:
                    value_ok = citation_ok = False
                passed = value_ok and citation_ok and not errors
                weight = float(check["weight"])
                total_weight += weight
                value_weight += weight * value_ok
                citation_weight += weight * citation_ok
                joint_weight += weight * passed
                check_results.append({"field": field, "required": check["required"], "weight": weight,
                                      "value_correct": value_ok, "citation_location_correct": citation_ok,
                                      "citation_diagnostics": citation_detail,
                                      "answer_diagnostics": answer_detail,
                                      "passed": passed, "errors": errors})
            all_required_pass = not task_errors and all(c["passed"] for c in check_results if c["required"])
            # Malformed optional answers may not bypass strict task validity.
            all_required_pass = all_required_pass and not any(c["errors"] for c in check_results)
            task_results.append({"task_id": task_id, "submitted": row is not None,
                                 "all_required_pass": all_required_pass, "errors": task_errors,
                                 "checks": check_results,
                                 "reviewed": task["status"] == "reviewed" and gold["review_status"] == "reviewed"})
        passed_count = sum(item["all_required_pass"] for item in task_results)
        valid_submission = not issues and all(not t["errors"] and all(not c["errors"] for c in t["checks"]) for t in task_results)
        review_required = any(c["citation_diagnostics"]["review_required"] or c["answer_diagnostics"]["review_required"]
                              for t in task_results for c in t["checks"])
        return {"schema_version": "0.1", "evaluation_kind": "offline_submission_grading",
                **receipt_identity(self.dataset),
                "scope": "whole_dev" if task_ids is None else "explicit_task_subset",
                "evaluated_task_ids": selected, "task_count": len(selected),
                "submitted_task_count": len(submissions), "missing_task_count": len(selected) - len(submissions),
                "passed_task_count": passed_count, "task_accuracy": passed_count / len(selected),
                "valid_submission": valid_submission, "all_required_pass": valid_submission and passed_count == len(selected),
                "value_score": value_weight / total_weight, "citation_location_score": citation_weight / total_weight,
                "joint_score": joint_weight / total_weight, "total_check_weight": total_weight,
                "citation_metric_limit": "Document/page match only; no semantic entailment verification.",
                "evaluation_review_required": review_required,
                "score_status": "provisional_review_required" if review_required else "deterministic_checks_complete",
                "score_interpretation": "Scores describe reviewed value/location matches. Unrecognized labels or evidence routes need adjudication; these are not final semantic failure rates.",
                "semantic_judge_status": "not_run",
                "issues": issues, "tasks": task_results}
