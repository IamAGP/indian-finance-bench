"""Image-track boundary and real PDF round-trip."""
import base64
import io
import json
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

from india_finance_bench.core import Dataset, sha256, write_json, write_jsonl
from india_finance_bench.export import export_agent
from india_finance_bench.visual import VisualSession, export_visual
from test_harness import fixture


@unittest.skipUnless(find_spec("PIL") and find_spec("pypdfium2"), "visual extra required")
class VisualToolsTest(unittest.TestCase):
    def test_two_full_pages_and_scope(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            root = parent / "private"
            fx = fixture(root)
            import pypdfium2 as pdfium
            from pypdfium2 import raw
            with pdfium.PdfDocument.new() as pdf:
                for width, height, rgb in [(50, 80, (0, 255, 0)), (80, 50, (255, 0, 0))]:
                    page = pdf.new_page(width, height)
                    shape = raw.FPDFPageObj_CreateNewRect(0, 0, width, height)
                    raw.FPDFPageObj_SetFillColor(shape, *rgb, 255)
                    raw.FPDFPath_SetDrawMode(shape, raw.FPDF_FILLMODE_WINDING, 0)
                    page.insert_obj(pdfium.PdfObject(shape))
                    page.gen_content()
                    page.close()
                pdf.save(fx["original"])
            fx["manifest"]["sources"][0]["sha256"] = sha256(fx["original"])
            write_json(root / "data/sources/manifest.json", fx["manifest"])
            tasks_path = root / "data/tasks/dev.jsonl"
            tasks = [json.loads(line) for line in tasks_path.read_text().splitlines()]
            tasks[0]["track"] = "raw_page_visual"
            write_jsonl(tasks_path, tasks)
            dataset = Dataset.load(root)
            self.assertEqual(export_agent(dataset, parent / "text")["tasks"], 1)
            out = parent / "images"
            self.assertEqual(export_visual(dataset, out)["pages"], 2)
            session = VisualSession(out, tasks[0]["task_id"])
            self.assertNotIn("secret", json.dumps(session.briefing()))
            self.assertFalse((out / "tasks/fixture_second.json").exists())
            self.assertFalse(list(out.rglob("*.jsonl")))
            def call(tool, **args):
                return session.call({"tool": tool, "arguments": args})
            for n, color in [(1, 1), (2, 0)]:
                result = call("view_page", doc_id="report", page=n)
                with Image.open(io.BytesIO(base64.b64decode(result["data"]))) as page:
                    self.assertEqual(max(page.size), 2400)
                    pixel = page.getpixel((5, 5))
                    self.assertEqual(pixel.index(max(pixel)), color)
            self.assertTrue(call("overview", doc_id="report", start_page=1)["ok"])
            self.assertFalse(call("view_page", doc_id="report", page=3)["ok"])
            self.assertFalse(call("view_page", doc_id="another", page=1)["ok"])
            self.assertFalse(call("search_sources", query="revenue")["ok"])
            (out/"images/report/1.png").write_bytes(b"changed")
            self.assertFalse(call("view_page", doc_id="report", page=1)["ok"])
            self.assertTrue(call("calculate", expression="2*3")["ok"])
            self.assertTrue(call("finish", answers=fx["answer"]["answers"])["ok"])
            self.assertFalse(call("calculate", expression="1")["ok"])
