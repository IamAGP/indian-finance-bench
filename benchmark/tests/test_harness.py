"""Small independent fixtures exercise adversarial validity and tool boundaries."""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from india_finance_bench.core import BenchError, Dataset, sha256, strict_json, write_json, write_jsonl
from india_finance_bench.export import export_agent
from india_finance_bench.grading import Grader
from india_finance_bench.identity import data_fingerprint, receipt_identity
from india_finance_bench.runtime import Calculator, Limits, ToolRuntime, replay


def fixture(root: Path) -> dict:
    original = root / "data/sources/originals/report.pdf"
    original.parent.mkdir(parents=True)
    original.write_bytes(b"fixture PDF bytes for hashing; no PDF parser in runtime")
    page_path = root / "data/sources/pages/report.jsonl"
    write_jsonl(page_path, [{"doc_id": "report", "page": 1, "text": "Consolidated revenue 120 crore; prior 100 crore. Segment Alpha and Beta."},
                           {"doc_id": "report", "page": 2, "text": "Standalone revenue 90 crore. Other page."}])
    source = {"doc_id": "report", "issuer": "Fixture Issuer", "title": "Annual Report", "url": "https://example.test/report.pdf",
              "retrieved_at": "2026-11-06T00:00:00Z", "sha256": sha256(original), "pages_sha256": sha256(page_path),
              "original_path": "data/sources/originals/report.pdf", "pages_path": "data/sources/pages/report.jsonl", "page_count": 2,
              "publication_date": None, "publication_date_evidence": "author-only evidence marker", "period": "FY2025-26", "document_type": "annual_report",
              "rights_status": "unknown", "redistribution_allowed": False, "terms_url": None, "notes": "secret reviewer source notes"}
    manifest = {"schema_version": "0.1", "snapshot_created_at": "2026-11-06T00:00:00Z", "sources": [source]}
    write_json(root / "data/sources/manifest.json", manifest)
    task = {"task_id": "fixture_growth", "family": "growth", "issuer": "Fixture Issuer", "question": "Compute consolidated growth, percent, (120/100-1)*100, FY2026.",
            "split": "dev", "track": "frozen_corpus", "source_ids": ["report"], "status": "reviewed", "group_id": "fixture_fy26", "notes": "secret task notes",
            "answer_schema": [{"field": "growth", "kind": "number", "unit": "%", "description": "Revenue growth"},
                              {"field": "basis", "kind": "string", "unit": None, "description": "Reporting basis"},
                              {"field": "segments", "kind": "set", "unit": None, "description": "Segments"}]}
    expected = {"growth": (20, 0.01), "basis": ("consolidated", None), "segments": (["Alpha", "Beta"], None)}
    checks = [{"field": s["field"], "kind": s["kind"], "expected": expected[s["field"]][0], "unit": s["unit"],
               "abs_tol": expected[s["field"]][1], "weight": 1, "required": True,
               "evidence": [{"doc_id": "report", "page": 1, "quote": "Consolidated revenue 120"}], "evidence_policy": "all"} for s in task["answer_schema"]]
    gold = {"task_id": task["task_id"], "checks": checks, "derivation": {"formula": "(120/100-1)*100"},
            "author": "fixture author", "review_status": "reviewed", "review_notes": "secret gold review notes"}
    second_task = copy.deepcopy(task)
    second_task["task_id"] = "fixture_second"
    second_gold = copy.deepcopy(gold)
    second_gold["task_id"] = "fixture_second"
    write_jsonl(root / "data/tasks/dev.jsonl", [task, second_task])
    write_jsonl(root / "data/gold/dev.jsonl", [gold, second_gold])
    answer = {"task_id": task["task_id"], "answers": {s["field"]: {"value": expected[s["field"]][0], "unit": s["unit"],
              "citations": [{"doc_id": "report", "page": 1}]} for s in task["answer_schema"]}}
    return {"manifest": manifest, "task": task, "gold": gold, "answer": answer, "page_path": page_path, "original": original}


class HarnessTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name) / "private"
        self.fx = fixture(self.root)
        self.data = Dataset.load(self.root)
        self.grader = Grader(self.data)
        self.answer = copy.deepcopy(self.fx["answer"])

    def tearDown(self):
        self.temporary.cleanup()

    def grade_one(self, answer=None):
        return self.grader.grade([answer or self.answer], ["fixture_growth"])

    def export(self):
        path = Path(self.temporary.name) / "agent"
        export_agent(self.data, path)
        return path, Dataset.load(path, public=True)

    def test_complete_valid_submission(self):
        second = copy.deepcopy(self.answer)
        second["task_id"] = "fixture_second"
        result = self.grader.grade([self.answer, second])
        self.assertTrue(result["all_required_pass"])
        self.assertEqual(result["task_accuracy"], 1)
        self.assertEqual(result["scope"], "whole_dev")
        self.assertEqual(result["data_fingerprint"], data_fingerprint(self.data))
        self.assertEqual(result["harness_version"], "2.0.0rc1")
        self.assertEqual(len(result["harness_source_sha256"]), 64)

    def test_data_fingerprint_tracks_tasks_gold_and_sources(self):
        original = data_fingerprint(self.data)
        self.assertEqual(original, data_fingerprint(Dataset.load(self.root)))
        for owner, key, replacement in ((self.data.tasks["fixture_growth"], "question", "A changed question"),
                                        (self.data.gold["fixture_growth"], "review_notes", "A changed gold review"),
                                        (self.data.manifest["sources"][0], "title", "A changed source title")):
            previous = owner[key]
            owner[key] = replacement
            self.assertNotEqual(original, data_fingerprint(self.data))
            owner[key] = previous
            self.assertEqual(original, data_fingerprint(self.data))
        # A real frozen-page edit, accompanied by its new valid manifest hash,
        # creates a distinct snapshot rather than being mistaken for the old one.
        self.fx["page_path"].write_text(self.fx["page_path"].read_text() + "\n", encoding="utf-8")
        manifest = copy.deepcopy(self.fx["manifest"])
        manifest["sources"][0]["pages_sha256"] = sha256(self.fx["page_path"])
        write_json(self.root / "data/sources/manifest.json", manifest)
        self.assertNotEqual(original, data_fingerprint(Dataset.load(self.root)))

    def test_export_fingerprint_is_deterministic_and_tracks_page_artifacts(self):
        path, public = self.export()
        before = receipt_identity(public)
        self.assertEqual(before, receipt_identity(Dataset.load(path, public=True)))
        self.assertNotEqual(before["data_fingerprint"], data_fingerprint(self.data))
        public.tasks["fixture_growth"]["question"] += " Modified."
        self.assertNotEqual(before["data_fingerprint"], data_fingerprint(public))
        public = Dataset.load(path, public=True)
        artifact = path / "pages/report.jsonl"
        artifact.write_text(artifact.read_text() + "\n", encoding="utf-8")
        manifest = copy.deepcopy(public.manifest)
        manifest["sources"][0]["pages_sha256"] = sha256(artifact)
        write_json(path / "manifest.json", manifest)
        changed = receipt_identity(Dataset.load(path, public=True))
        self.assertNotEqual(before["data_fingerprint"], changed["data_fingerprint"])
        self.assertEqual(before["harness_source_sha256"], changed["harness_source_sha256"])

    def test_whole_dev_denominator_penalizes_missing_tasks(self):
        result = self.grader.grade([self.answer])
        self.assertEqual(result["task_count"], 2)
        self.assertEqual(result["missing_task_count"], 1)
        self.assertEqual(result["task_accuracy"], 0.5)
        self.assertEqual(result["joint_score"], 0.5)
        self.assertFalse(result["valid_submission"])
        subset = self.grade_one()
        self.assertEqual(subset["scope"], "explicit_task_subset")
        self.assertEqual(subset["evaluated_task_ids"], ["fixture_growth"])
        self.assertTrue(subset["all_required_pass"])

    def test_wrong_units_and_basis_fail(self):
        self.answer["answers"]["growth"]["unit"] = "basis points"
        self.answer["answers"]["basis"]["value"] = "standalone"
        result = self.grade_one()
        checks = result["tasks"][0]["checks"]
        self.assertFalse(checks[0]["value_correct"])
        self.assertFalse(checks[1]["value_correct"])
        self.assertTrue(checks[0]["citation_location_correct"])
        self.assertFalse(result["all_required_pass"])

    def test_bad_citations_are_separate_from_values(self):
        self.answer["answers"]["growth"]["citations"] = [{"doc_id": "report", "page": 2}]
        result = self.grade_one()
        check = result["tasks"][0]["checks"][0]
        self.assertTrue(check["value_correct"])
        self.assertFalse(check["citation_location_correct"])
        self.assertFalse(result["all_required_pass"])

    def test_correct_plus_irrelevant_citation_fails(self):
        self.answer["answers"]["growth"]["citations"].append({"doc_id": "report", "page": 2})
        self.assertFalse(self.grade_one()["tasks"][0]["checks"][0]["citation_location_correct"])

    def test_duplicate_citation_fails(self):
        self.answer["answers"]["growth"]["citations"] *= 2
        self.assertFalse(self.grade_one()["all_required_pass"])

    def test_all_evidence_policy_requires_each_page(self):
        check = self.data.gold["fixture_growth"]["checks"][0]
        check["evidence"].append({"doc_id": "report", "page": 2, "quote": "Standalone"})
        self.assertFalse(self.grade_one()["all_required_pass"])
        check["evidence_policy"] = "any"
        self.assertTrue(self.grade_one()["all_required_pass"])

    def test_alternate_sufficient_evidence_sets(self):
        # Observed real case: reconciliation page 19 alone is sufficient, page 18
        # alone is not, and the reader may also cite the original balance sheet.
        for page in (18, 19, 20):
            self.data.pages[("report", page)] = {"doc_id": "report", "page": page, "text": "fixture"}
        check = self.data.gold["fixture_growth"]["checks"][0]
        check["evidence"] = [{"doc_id": "report", "page": p, "quote": "fixture"} for p in (18, 19)]
        check["evidence_sets"] = [[{"doc_id": "report", "page": 19}],
                                  [{"doc_id": "report", "page": 18}, {"doc_id": "report", "page": 19}]]
        for pages, expected in (([19], True), ([18, 19], True), ([18], False), ([19, 20], False)):
            with self.subTest(pages=pages):
                self.answer["answers"]["growth"]["citations"] = [{"doc_id": "report", "page": p} for p in pages]
                self.assertEqual(self.grade_one()["tasks"][0]["checks"][0]["citation_location_correct"], expected)

    def test_invalid_sufficient_evidence_sets_fail_validation(self):
        location = {"doc_id": "report", "page": 1}
        for groups in ([], [[]], "invalid", [[location, location]], [[location], [location]],
                       [[{"doc_id": "report", "page": 2}]], [[{"doc_id": "report", "page": True}]],
                       [[{"doc_id": "report", "page": 1, "extra": True}]]):
            with self.subTest(groups=groups):
                gold = copy.deepcopy(self.fx["gold"])
                gold["checks"][0]["evidence_sets"] = groups
                second = copy.deepcopy(gold)
                second["task_id"] = "fixture_second"
                write_jsonl(self.root / "data/gold/dev.jsonl", [gold, second])
                self.assertFalse(Dataset.inspect(self.root).report.valid)
        gold["checks"][0]["evidence_sets"] = [[location]]
        second = copy.deepcopy(gold)
        second["task_id"] = "fixture_second"
        write_jsonl(self.root / "data/gold/dev.jsonl", [gold, second])
        self.assertTrue(Dataset.inspect(self.root).report.valid)

    def test_missing_extra_duplicate_task_ids(self):
        duplicate = self.grader.grade([self.answer, self.answer], ["fixture_growth"])
        self.assertFalse(duplicate["all_required_pass"])
        self.assertEqual(duplicate["task_accuracy"], 0)
        unknown = copy.deepcopy(self.answer)
        unknown["task_id"] = "unknown"
        extra = self.grader.grade([self.answer, unknown], ["fixture_growth"])
        self.assertFalse(extra["valid_submission"])
        self.assertFalse(extra["all_required_pass"])

    def test_missing_extra_and_malformed_fields(self):
        for mutation in (lambda a: a["answers"].pop("basis"),
                         lambda a: a["answers"].update(extra=a["answers"]["basis"]),
                         lambda a: a.update(secret="unexpected"),
                         lambda a: a["answers"]["basis"].update(extra="unexpected")):
            with self.subTest(mutation=mutation):
                answer = copy.deepcopy(self.answer)
                mutation(answer)
                self.assertFalse(self.grade_one(answer)["all_required_pass"])

    def test_nan_bool_infinity_numeric_rejected(self):
        for invalid in (True, False, float("nan"), float("inf"), "20", None):
            with self.subTest(value=invalid):
                answer = copy.deepcopy(self.answer)
                answer["answers"]["growth"]["value"] = invalid
                self.assertFalse(self.grade_one(answer)["all_required_pass"])

    def test_sets_order_independent_exact_unique(self):
        self.answer["answers"]["segments"]["value"] = ["Beta", "Alpha"]
        self.assertTrue(self.grade_one()["all_required_pass"])
        for invalid in (["Alpha", "Alpha"], ["alpha", "Beta"], [True, "Beta"]):
            self.answer["answers"]["segments"]["value"] = invalid
            self.assertFalse(self.grade_one()["all_required_pass"])

    def test_strings_trim_only(self):
        self.answer["answers"]["basis"]["value"] = " consolidated "
        self.assertTrue(self.grade_one()["all_required_pass"])
        self.answer["answers"]["basis"]["value"] = "Consolidated"
        self.assertFalse(self.grade_one()["all_required_pass"])

    def test_tolerance_boundary(self):
        self.answer["answers"]["growth"]["value"] = 20.01
        self.assertTrue(self.grade_one()["all_required_pass"])
        self.answer["answers"]["growth"]["value"] = 20.0100001
        self.assertFalse(self.grade_one()["all_required_pass"])

    def test_duplicate_keys_and_invalid_json_are_logged(self):
        for raw in ('{"x":1,"x":2}', '{"x":NaN}', '{"x":Infinity}', '{"x":-Infinity}', '{"x":1e999}', '{'):
            with self.subTest(raw=raw), self.assertRaises(BenchError):
                strict_json(raw)
        path = self.root / "submission.jsonl"
        path.write_text('{"task_id":"fixture_growth","task_id":"fixture_growth","answers":{}}\n', encoding="utf-8")
        result = self.grader.grade_file(path)
        self.assertFalse(result["valid_submission"])
        self.assertEqual(result["missing_task_count"], 2)
        self.assertIn("duplicate JSON key", result["issues"][0]["error"])

    def test_nonfinite_negative_and_boolean_gold_parameters(self):
        for field, invalid in (("weight", 0), ("weight", -1), ("weight", True), ("weight", float("inf")), ("weight", 1e308),
                               ("abs_tol", -0.1), ("abs_tol", True), ("abs_tol", float("nan"))):
            with self.subTest(field=field, value=invalid):
                gold = copy.deepcopy(self.fx["gold"])
                gold["checks"][0][field] = invalid
                (self.root / "data/gold/dev.jsonl").write_text(json.dumps(gold) + "\n", encoding="utf-8")
                report = Dataset.inspect(self.root).report
                self.assertFalse(report.valid)

    def test_task_gold_mismatch_and_duplicate_fields_rejected(self):
        gold = copy.deepcopy(self.fx["gold"])
        gold["checks"].append(copy.deepcopy(gold["checks"][0]))
        write_jsonl(self.root / "data/gold/dev.jsonl", [gold])
        errors = Dataset.inspect(self.root).report.errors
        self.assertTrue(any("duplicate check" in error for error in errors))
        self.assertTrue(any("IDs must match" in error for error in errors))

    def test_path_traversal_and_symlink_escape(self):
        for path in ("../outside.jsonl", "/tmp/outside.jsonl", "data\\sources\\pages.jsonl"):
            with self.subTest(path=path):
                manifest = copy.deepcopy(self.fx["manifest"])
                manifest["sources"][0]["pages_path"] = path
                write_json(self.root / "data/sources/manifest.json", manifest)
                self.assertFalse(Dataset.inspect(self.root).report.valid)
        external = Path(self.temporary.name) / "outside.jsonl"
        external.write_text(self.fx["page_path"].read_text(), encoding="utf-8")
        self.fx["page_path"].unlink()
        self.fx["page_path"].symlink_to(external)
        write_json(self.root / "data/sources/manifest.json", self.fx["manifest"])
        errors = Dataset.inspect(self.root).report.errors
        self.assertTrue(any("escapes dataset root" in error for error in errors))

    def test_original_and_page_hash_drift(self):
        self.fx["original"].write_bytes(b"tampered")
        self.assertTrue(any("original SHA256 drift" in e for e in Dataset.inspect(self.root).report.errors))
        self.fx["page_path"].write_text(self.fx["page_path"].read_text() + "\n", encoding="utf-8")
        self.assertTrue(any("page-text SHA256 drift" in e for e in Dataset.inspect(self.root).report.errors))

    def test_page_numbers_and_evidence_bounds(self):
        gold = copy.deepcopy(self.fx["gold"])
        gold["checks"][0]["evidence"][0]["page"] = 3
        write_jsonl(self.root / "data/gold/dev.jsonl", [gold])
        self.assertTrue(any("evidence page not found" in e for e in Dataset.inspect(self.root).report.errors))

    def test_export_is_allowlisted_and_hash_checked(self):
        (self.root / "work").mkdir()
        (self.root / "work/answers.txt").write_text("secret work marker", encoding="utf-8")
        path, public = self.export()
        self.assertTrue(public.report.valid)
        self.assertEqual(public.gold, {})
        files = sorted(str(p.relative_to(path)) for p in path.rglob("*") if p.is_file())
        self.assertEqual(files, ["manifest.json", "pages/report.jsonl", "tasks.jsonl"])
        content = "\n".join(p.read_text() for p in path.rglob("*") if p.is_file())
        for secret in ("secret", "original_path", "review_notes", "publication_date_evidence", "derivation"):
            self.assertNotIn(secret, content)
        (path / "pages/report.jsonl").write_text("[]\n", encoding="utf-8")
        self.assertFalse(Dataset.inspect(path, public=True).report.valid)
        with self.assertRaises(BenchError):
            export_agent(self.data, path)

    def test_extraction_provenance_typed_and_history_private(self):
        previous = self.root / "work/extraction_before/report.jsonl"
        previous.parent.mkdir(parents=True)
        previous.write_bytes(self.fx["page_path"].read_bytes())
        base = {"library": "pypdf", "version": "6.6.0", "mode": "layout", "page_numbering": "1-based physical PDF page",
                "empty_pages": [], "low_text_pages": []}
        extraction = {**base, "library": "pdfplumber", "mode": "coordinate_order", "policy": "coordinate-filter-v1",
                      "parameters": {"x_tolerance": 3, "y_tolerance": 3}, "glyph_filter": "Whitespace overlap filter",
                      "removed_overlapping_space_glyphs_per_page": [5, 0], "whitespace_policy": "Collapse spaces"}
        source = self.fx["manifest"]["sources"][0]
        source["extraction"] = extraction
        source["extraction_policy"] = "coordinate-filter-v1"
        source["extraction_history"] = [{"changed_at": "2026-11-06T00:00:00Z", "previous_pages_sha256": sha256(previous),
                                          "previous_extraction": base, "previous_pages_path": "work/extraction_before/report.jsonl"}]
        write_json(self.root / "data/sources/manifest.json", self.fx["manifest"])
        self.data = Dataset.load(self.root)
        path, public = self.export()
        exported = (path / "manifest.json").read_text()
        self.assertNotIn("extraction_history", exported)
        self.assertNotIn("previous_pages_path", exported)
        self.assertNotIn("work/", exported)
        self.assertEqual(public.sources["report"]["extraction"]["parameters"]["x_tolerance"], 3)
        for mutation in (lambda x: x["parameters"].update(x_tolerance=True),
                         lambda x: x.update(removed_overlapping_space_glyphs_per_page=[5]),
                         lambda x: x.update(unrecognized="private marker")):
            changed = copy.deepcopy(self.fx["manifest"])
            mutation(changed["sources"][0]["extraction"])
            write_json(self.root / "data/sources/manifest.json", changed)
            self.assertFalse(Dataset.inspect(self.root).report.valid)

    def test_tools_cannot_receive_private_dataset(self):
        with self.assertRaises(BenchError):
            ToolRuntime(self.data, "fixture_growth")

    def test_tools_scoped_deterministic_and_finish(self):
        _, public = self.export()
        runtime = ToolRuntime(public, "fixture_growth")
        request = {"tool": "search_sources", "arguments": {"query": "consolidated revenue", "limit": 2}}
        first = runtime.call(request)
        second = runtime.call(request)
        self.assertEqual(first, second)
        self.assertEqual(first["result"]["hits"][0]["page"], 1)
        for request in ({"tool": "read_document", "arguments": {"doc_id": "../gold", "page": 1}},
                        {"tool": "read_document", "arguments": {"doc_id": "report", "page": True}},
                        {"tool": "search_sources", "arguments": {"query": "revenue", "doc_ids": ["missing"]}},
                        {"tool": "read_gold", "arguments": {}}):
            self.assertFalse(runtime.call(request)["ok"])
        result = runtime.call({"tool": "finish", "arguments": {"answers": self.answer["answers"]}})
        self.assertTrue(result["ok"])
        self.assertTrue(runtime.finished)
        self.assertFalse(runtime.call({"tool": "calculate", "arguments": {"expression": "1+1"}})["ok"])

    def test_calculator_bounded_safe_decimal_arithmetic(self):
        calculator = Calculator()
        self.assertEqual(calculator.calculate("(120 / 100 - 1) * 100")["value"], 20)
        self.assertEqual(calculator.calculate("0.1 + 0.2")["decimal"], "0.3")
        self.assertEqual(calculator.calculate("2**-3")["value"], 0.125)
        for expression in ("__import__('os').system('pwd')", "open('/tmp/secret')", "(1).__class__", "[1][0]", "True + 1",
                           "2 ** 100000000", "2 ** 0.5", "1 / 0", "1e309", "9" * 300, "1 + " * 100 + "1", "0x10", "sum([1,2])"):
            with self.subTest(expression=expression), self.assertRaises(BenchError):
                calculator.calculate(expression)

    def test_budgets_and_read_truncation(self):
        _, public = self.export()
        runtime = ToolRuntime(public, "fixture_growth", limits=Limits(max_calls=1))
        self.assertTrue(runtime.call({"tool": "calculate", "arguments": {"expression": "1+1"}})["ok"])
        with self.assertRaises(BenchError):
            runtime.call({"tool": "calculate", "arguments": {"expression": "1+1"}})
        runtime = ToolRuntime(public, "fixture_growth", limits=Limits(max_response_bytes=1024, max_single_response_bytes=512))
        public.pages[("report", 1)]["text"] = "अ" * 10000
        response = runtime.call({"tool": "read_document", "arguments": {"doc_id": "report", "page": 1}})
        self.assertFalse(response["ok"])
        self.assertTrue(runtime.exhausted)
        runtime = ToolRuntime(public, "fixture_growth")
        response = runtime.call({"tool": "read_document", "arguments": {"doc_id": "report", "page": 1}})
        self.assertTrue(response["ok"])
        self.assertTrue(response["result"]["truncated"])
        self.assertIsNotNone(response["result"]["next_offset"])
        assembled = response["result"]["text"]
        offset = response["result"]["next_offset"]
        while offset is not None:
            chunk = runtime.call({"tool": "read_document", "arguments": {"doc_id": "report", "page": 1, "offset": offset}})["result"]
            assembled += chunk["text"]
            offset = chunk["next_offset"]
        self.assertEqual(assembled, public.pages[("report", 1)]["text"])

    def test_response_budget_accounting_including_malformed_json(self):
        _, public = self.export()
        runtime = ToolRuntime(public, "fixture_growth", limits=Limits(max_calls=100, max_response_bytes=1024, max_single_response_bytes=512))
        while not runtime.exhausted:
            runtime.call(None, decode_error="malformed input " + "x" * 300)
        self.assertLessEqual(runtime.response_bytes, runtime.limits.max_response_bytes)
        self.assertEqual(runtime.response_bytes, sum(e["response_bytes"] for e in runtime.events))
        self.assertTrue(all(e["response_bytes"] <= runtime.limits.max_single_response_bytes for e in runtime.events))

    def test_replay_has_receipts_and_is_not_model_evaluation(self):
        path, public = self.export()
        trace_path = self.root / "trace.json"
        write_json(trace_path, {"task_id": "fixture_growth", "calls": [
            {"tool": "read_document", "arguments": {"doc_id": "report", "page": 1}},
            {"tool": "calculate", "arguments": {"expression": "(120/100-1)*100"}},
            {"tool": "finish", "arguments": {"answers": self.answer["answers"]}}]})
        result = replay(public, trace_path, self.root / "logs/replay.json")
        self.assertTrue(result["successful"])
        self.assertFalse(result["is_model_evaluation"])
        self.assertEqual(result["run_kind"], "harness_replay")
        self.assertEqual(result["data_fingerprint"], data_fingerprint(public))
        self.assertEqual(result["harness_version"], "2.0.0rc1")
        self.assertEqual(len(result["harness_source_sha256"]), 64)
        self.assertEqual(len(Path(result["events_path"]).read_text().splitlines()), 3)
        grade = self.grader.grade_file(Path(result["submission_path"]), ["fixture_growth"])
        self.assertTrue(grade["all_required_pass"])
        with self.assertRaises(BenchError):
            replay(public, trace_path, self.root / "logs/overbudget.json", limits=Limits(max_calls=2))

    def test_cli_validate_grade_and_tools(self):
        process = subprocess.run([sys.executable, "-m", "india_finance_bench", "--root", str(self.root), "validate"], capture_output=True, text=True)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertTrue(json.loads(process.stdout)["valid"])
        self.assertTrue((self.root / "logs/validation.json").exists())
        path, _ = self.export()
        request = json.dumps({"tool": "finish", "arguments": {"answers": self.answer["answers"]}}) + "\n"
        process = subprocess.run([sys.executable, "-m", "india_finance_bench", "tools", "--export", str(path), "--task", "fixture_growth", "--log", str(self.root / "logs/tools.jsonl")], input=request, capture_output=True, text=True)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertTrue(json.loads(process.stdout)["ok"])
        self.assertEqual(len((self.root / "logs/tools.jsonl").read_text().splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
