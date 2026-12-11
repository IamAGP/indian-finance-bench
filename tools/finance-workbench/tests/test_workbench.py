import json
import subprocess
import sys
import unittest
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from finance_workbench.catalog import catalog
from finance_workbench.numeric import Expression, WorkbenchError
from finance_workbench.runtime import Limits, Workbench, canonical, digest


REF = [{"doc_id": "reportA", "page": 12}]


def inp(value, unit="INR crore", kind="reported"):
    return {"value": value, "unit": unit, "kind": kind, "citations": REF if kind == "reported" else [], "note": "Synthetic test input; not a company fact."}


def model():
    return {"inputs": {"cash": inp("150.10"), "restricted": inp("30.10"), "debt": inp("200"), "rate": inp("0.10", "ratio", "assumption")},
            "formulas": {"interest": {"expression": "net_debt * rate", "unit": "INR crore"},
                         "available": {"expression": "cash - restricted", "unit": "INR crore"},
                         "net_debt": {"expression": "debt - available", "unit": "INR crore"}},
            "scenarios": [{"name": "stress", "overrides": {"rate": "0.125"}, "note": "Authored test assumption"}]}


def table():
    return {"table_id": "cashflows", "columns": {"period": {"type": "text", "unit": "quarter"}, "cash": {"type": "decimal", "unit": "INR crore"}},
            "rows": [{"period": {"value": q, "citations": REF}, "cash": {"value": v, "citations": REF}} for q, v in [("Q1", "-10.25"), ("Q2", "20.50"), ("Q3", "30.75")]],
            "note": "Synthetic test cash flows"}


class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.w = Workbench({("reportA", 12)})

    def call(self, tool, args):
        result = self.w.call({"tool": tool, "arguments": args})
        self.assertTrue(result["ok"], result)
        return result["result"]

    def test_formula_graph_and_scenarios(self):
        r = self.call("calculate_model", model())
        self.assertEqual(r["formula_order"], ["available", "net_debt", "interest"])
        self.assertEqual(Decimal(r["scenarios"][0]["results"]["interest"]["decimal"]), Decimal("8"))
        self.assertEqual(Decimal(r["scenarios"][1]["results"]["interest"]["decimal"]), Decimal("10"))
        self.assertEqual(r["scenarios"][1]["results"]["interest"]["citations"], REF)

    def test_model_selects_different_formula(self):
        a = model()
        a["formulas"]["available"]["expression"] = "cash"
        r = self.call("calculate_model", a)
        self.assertEqual(Decimal(r["scenarios"][0]["results"]["net_debt"]["decimal"]), Decimal("49.9"))

    def test_rounding_is_explicit_and_propagates(self):
        a = {"inputs": {"x": inp("1.005")}, "formulas": {"r": {"expression": "x", "unit": "INR crore", "rounding": {"places": 2, "mode": "half_up"}}, "d": {"expression": "r * 2", "unit": "INR crore"}}}
        r = self.call("calculate_model", a)["scenarios"][0]["results"]
        self.assertEqual(r["r"]["decimal"], "1.01")
        self.assertEqual(r["d"]["decimal"], "2.02")

    def test_expression_rejects_execution_and_overflow(self):
        for bad in ["__import__('os')", "x.__class__", "[x for x in y]", "(lambda: 2)()", "True", "float('nan')", "1e101", "2 ** 121", "1 / 0"]:
            with self.subTest(bad=bad), self.assertRaises(WorkbenchError):
                Expression(bad).evaluate({})

    def test_expressions_keep_decimal_precision(self):
        self.assertEqual(Expression("0.1 + 0.2").evaluate({}), Decimal("0.3"))
        self.assertEqual(Expression("max(abs(x), 3) + min(2, 8)").evaluate({"x": Decimal("-5")}), Decimal("7"))

    def test_rejects_cycles_unknowns_float_inputs(self):
        for change in ["cycle", "unknown", "float", "badsource", "boolean_page", "duplicate_scenario"]:
            a = model()
            if change == "cycle": a["formulas"]["available"]["expression"] = "net_debt"
            if change == "unknown": a["formulas"]["available"]["expression"] = "secret_key"
            if change == "float": a["inputs"]["cash"]["value"] = 150.1
            if change == "badsource": a["inputs"]["cash"]["citations"] = [{"doc_id": "hidden", "page": 12}]
            if change == "boolean_page": a["inputs"]["cash"]["citations"] = [{"doc_id": "reportA", "page": True}]
            if change == "duplicate_scenario": a["scenarios"].append(deepcopy(a["scenarios"][0]))
            with self.subTest(change=change):
                self.assertFalse(self.w.call({"tool": "calculate_model", "arguments": a})["ok"])

    def test_table_aggregate_not_page(self):
        self.call("create_table", table())
        r = self.call("query_table", {"table_id": "cashflows", "where": [{"column": "cash", "op": "gt", "value": "0"}], "limit": 1, "aggregate": {"column": "cash", "op": "sum"}})
        self.assertEqual(r["matched_rows"], 2)
        self.assertEqual(len(r["rows"]), 1)
        self.assertEqual(r["next_offset"], 1)
        self.assertEqual(Decimal(r["aggregate"]["decimal"]), Decimal("51.25"))
        self.assertEqual(r["aggregate"]["citations"], REF)

    def test_empty_aggregate_is_null_not_invented_zero(self):
        self.call("create_table", table())
        r = self.call("query_table", {"table_id": "cashflows", "where": [{"column": "cash", "op": "gt", "value": "1000"}], "aggregate": {"column": "cash", "op": "mean"}})
        self.assertIsNone(r["aggregate"]["decimal"])

    def test_no_silent_duplicate_or_mutation(self):
        t = table()
        self.call("create_table", t)
        t["rows"][0]["cash"]["value"] = "999"
        self.assertFalse(self.w.call({"tool": "create_table", "arguments": t})["ok"])
        r = self.call("query_table", {"table_id": "cashflows"})
        self.assertEqual(r["rows"][0]["cells"]["cash"]["value"], "-10.25")
        r["rows"][0]["cells"]["cash"]["value"] = "5000"
        self.assertEqual(self.w.tables["cashflows"]["rows"][0]["cash"]["value"], "-10.25")

    def test_csv_escape_and_immutable_artifact(self):
        t = table()
        t["rows"][1]["period"]["value"] = "=HYPERLINK(\"bad\")"
        self.call("create_table", t)
        r = self.call("export_table_csv", {"table_id": "cashflows", "artifact_id": "flows_csv"})
        self.assertEqual(len(r["escaped_cells"]), 2)
        artifact = self.call("read_artifact", {"artifact_id": "flows_csv"})
        self.assertIn("'-10.25", artifact["content"])
        self.assertEqual(digest(artifact["content"]), r["sha256"])
        self.assertFalse(self.w.call({"tool": "write_artifact", "arguments": {"artifact_id": "flows_csv", "format": "markdown", "content": "replace"}})["ok"])

    def test_artifact_pagination_unicode(self):
        content = "भारत भारत भारत"
        self.call("write_artifact", {"artifact_id": "memo", "format": "markdown", "content": content})
        parts, offset = [], 0
        while offset is not None:
            r = self.call("read_artifact", {"artifact_id": "memo", "offset": offset, "max_chars": 3})
            parts.append(r["content"])
            offset = r["next_offset"]
        self.assertEqual("".join(parts), content)

    def test_bad_paths_and_unknown_tools(self):
        for identifier in ["../gold", "/tmp/file", "a.b", "", "__secret"]:
            self.assertFalse(self.w.call({"tool": "write_artifact", "arguments": {"artifact_id": identifier, "format": "markdown", "content": "x"}})["ok"])
        self.assertFalse(self.w.call({"tool": "run_python", "arguments": {"code": "print(1)"}})["ok"])

    def test_failed_calls_consume_budget(self):
        w = Workbench(limits=Limits(max_calls=2))
        self.assertFalse(w.call(None)["ok"])
        self.assertFalse(w.call({"tool": "unknown", "arguments": {}})["ok"])
        self.assertTrue(w.closed)
        with self.assertRaises(WorkbenchError): w.call({"tool": "list_workspace", "arguments": {}})

    def test_workspace_failure_is_atomic(self):
        w = Workbench(limits=Limits(max_workspace_bytes=100))
        self.assertFalse(w.call({"tool": "write_artifact", "arguments": {"artifact_id": "x", "format": "markdown", "content": "x" * 100}})["ok"])
        self.assertEqual(w.artifacts, {})

    def test_oversized_response_rolls_back(self):
        w = Workbench({("reportA", 12)}, limits=Limits(max_single_response_bytes=256))
        t = table()
        t["rows"][0]["period"]["value"] = "=" * 800
        self.assertTrue(w.call({"tool": "create_table", "arguments": t})["ok"])
        r = w.call({"tool": "export_table_csv", "arguments": {"table_id": "cashflows", "artifact_id": "file"}})
        self.assertFalse(r["ok"])
        self.assertEqual(w.artifacts, {})
        self.assertTrue(w.closed)

    def test_snapshot_is_copy_and_deterministic(self):
        requests = [{"tool": "create_table", "arguments": table()}, {"tool": "query_table", "arguments": {"table_id": "cashflows"}}]
        w2 = Workbench({("reportA", 12)})
        for req in requests:
            self.assertEqual(self.w.call(req), w2.call(req))
        self.assertEqual(self.w.snapshot(), w2.snapshot())
        snap = self.w.snapshot()
        self.assertFalse(snap["is_model_evaluation"])
        snap["state"]["tables"].clear()
        self.assertIn("cashflows", self.w.tables)

    def test_untrusted_shapes_do_not_crash_session(self):
        for req in [[], {}, {"tool": [], "arguments": {}}, {"tool": "query_table", "arguments": {"table_id": []}}, {"tool": "calculate_model", "arguments": {"inputs": [], "formulas": {}}}, {"tool": "write_artifact", "arguments": {"artifact_id": "x", "format": "json", "content": float("nan")}}]:
            with self.subTest(req=req): self.assertFalse(self.w.call(req)["ok"])

    def test_catalog_and_process_workflow(self):
        self.assertEqual(len(catalog()), 7)
        with TemporaryDirectory() as tmp:
            registry, receipt = Path(tmp) / "pages.json", Path(tmp) / "receipt.json"
            registry.write_text(json.dumps([["reportA", 12]]))
            requests = [{"tool": "calculate_model", "arguments": model()}, {"tool": "create_table", "arguments": table()}, {"tool": "export_table_csv", "arguments": {"table_id": "cashflows", "artifact_id": "csv_output"}}, {"tool": "list_workspace", "arguments": {}}]
            run = subprocess.run([sys.executable, "-m", "finance_workbench", "--evidence-pages", str(registry), "--receipt", str(receipt)], input="\n".join(canonical(r) for r in requests) + "\n", text=True, capture_output=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            responses = [json.loads(x) for x in run.stdout.splitlines()]
            self.assertTrue(all(x["ok"] for x in responses), responses)
            saved = json.loads(receipt.read_text())
            self.assertEqual(saved["calls"], 4)
            self.assertFalse(saved["is_model_evaluation"])
            repeat = subprocess.run([sys.executable, "-m", "finance_workbench", "--receipt", str(receipt)], text=True, input="", capture_output=True)
            self.assertNotEqual(repeat.returncode, 0)


if __name__ == "__main__":
    unittest.main()
