"""Synthetic provenance regressions; no issuer text, network or model calls."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

PACK = Path(__file__).resolve().parents[1] / "docs/judge-pilot"
sys.path.insert(0, str(PACK))
try:
    SPEC = importlib.util.spec_from_file_location("pilot_provenance", PACK / "validate_pack.py")
    pilot = importlib.util.module_from_spec(SPEC)
    SPEC.loader.exec_module(pilot)
finally:
    sys.path.pop(0)


def fixture(root):
    (root / "data").mkdir()
    sources, integrity, texts, controls = [], [], [], {}
    for index, partition in enumerate(("development", "heldout")):
        doc_id = f"fixture_{index}"
        folder = root / "public/sources" / doc_id
        folder.mkdir(parents=True)
        pdf, image, text = f"PDF {index}".encode(), f"image {index}".encode(), f"text {index}"
        (folder / "original.pdf").write_bytes(pdf)
        (folder / "page-1.webp").write_bytes(image)
        sources.append({"id": doc_id, "issuer": f"Synthetic {index}",
                        "url": f"https://issuer.example/{doc_id}.pdf", "pageCount": 1,
                        "sha256": pilot.digest(pdf), "pageTextSha256": {"1": pilot.digest(text.encode())}})
        integrity.append({"id": doc_id, "pdfSha256": pilot.digest(pdf),
                          "imageSha256": {"1": pilot.digest(image)}})
        texts.append({"docId": doc_id, "page": 1, "text": text})
        controls[doc_id] = {"caseId": doc_id, "partition": partition, "groupId": doc_id,
                            "input": {"protocol": "product_reference_free", "question": "Synthetic question",
                                      "requirements": [{"id": "r1", "text": "Synthetic request"}],
                                      "claims": [{"id": "c1", "text": "Synthetic claim", "citations": []}],
                                      "evidence": [{"docId": doc_id, "page": 1}]}}
    for name, value in (("source-lock.json", {"sources": sources}),
                        ("source-integrity.json", integrity), ("pages.json", texts)):
        (root / "data" / name).write_text(json.dumps(value))
    return controls


class PilotProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.controls = fixture(self.root)
        self.app = patch.object(pilot, "APP", self.root)
        self.app.start()
        self.addCleanup(self.app.stop)
        self.historical = pilot.check_sources(self.controls)

    def test_default_exact_and_explicit_rebuild_report_matching_bytes(self):
        for mode in ("exact-pilot", "rebuilt-corpus"):
            result = pilot.compare_inspection(self.historical, deepcopy(self.historical), mode)
            self.assertEqual(result, {"evidenceMode": mode, "historicalImageBytesExact": True,
                                      "historicalImageDifferences": []})
        self.assertEqual(pilot.compare_inspection(self.historical, self.historical)["evidenceMode"], "exact-pilot")

    def test_only_explicit_rebuild_accepts_verified_image_difference_and_reports_it(self):
        image = self.root / "public/sources/fixture_0/page-1.webp"
        image.write_bytes(b"new synthetic rendition")
        manifest = self.root / "data/source-integrity.json"
        records = json.loads(manifest.read_text())
        records[0]["imageSha256"]["1"] = pilot.digest(image.read_bytes())
        manifest.write_text(json.dumps(records))
        rebuilt = pilot.check_sources(self.controls)
        before, after = deepcopy(self.historical), deepcopy(rebuilt)
        with self.assertRaisesRegex(ValueError, "inspection records differ"):
            pilot.compare_inspection(self.historical, rebuilt)
        result = pilot.compare_inspection(self.historical, rebuilt, "rebuilt-corpus")
        self.assertFalse(result["historicalImageBytesExact"])
        self.assertEqual(result["historicalImageDifferences"], [{
            "docId": "fixture_0", "physicalPage": 1,
            "expectedSha256": self.historical[0]["inspectedPhysicalPages"][0]["imageSha256"],
            "actualSha256": pilot.digest(image.read_bytes()),
        }])
        self.assertEqual((self.historical, rebuilt), (before, after))

    def test_non_image_changes_fail_in_both_modes(self):
        changes = [
            lambda value: value[0].update(pdfSha256="a" * 64),
            lambda value: value[0].update(issuer="Other issuer"),
            lambda value: value[0].update(url="https://issuer.example/other.pdf"),
            lambda value: value[0]["inspectedPhysicalPages"][0].update(textSha256="b" * 64),
            lambda value: value[0]["inspectedPhysicalPages"][0].update(physicalPage=2),
            lambda value: value.pop(),
            lambda value: value.reverse(),
            lambda value: value[0]["inspectedPhysicalPages"].append(
                value[0]["inspectedPhysicalPages"][0] | {"physicalPage": 2}),
        ]
        for index, change in enumerate(changes):
            for mode in ("exact-pilot", "rebuilt-corpus"):
                with self.subTest(change=index, mode=mode):
                    changed = deepcopy(self.historical)
                    change(changed)
                    with self.assertRaises(ValueError):
                        pilot.compare_inspection(self.historical, changed, mode)

    def test_malformed_metadata_and_digests_fail_even_when_equal(self):
        changes = [
            lambda value: value[0].update(extra="not allowed"),
            lambda value: value[0].update(pdfSha256="invalid"),
            lambda value: value[0].update(issuer=None),
            lambda value: value[0]["inspectedPhysicalPages"][0].update(imageSha256=None),
            lambda value: value[0]["inspectedPhysicalPages"][0].update(textSha256="F" * 64),
            lambda value: value[0]["inspectedPhysicalPages"][0].update(physicalPage=True),
            lambda value: value[0]["inspectedPhysicalPages"][0].update(unrecorded=True),
            lambda value: value.append(deepcopy(value[0])),
            lambda value: value[0]["inspectedPhysicalPages"].append(deepcopy(value[0]["inspectedPhysicalPages"][0])),
            lambda value: value[0]["inspectedPhysicalPages"].clear(),
        ]
        for index, change in enumerate(changes):
            for mode in ("exact-pilot", "rebuilt-corpus"):
                with self.subTest(change=index, mode=mode):
                    bad = deepcopy(self.historical)
                    change(bad)
                    with self.assertRaises(ValueError):
                        pilot.compare_inspection(bad, deepcopy(bad), mode)

    def test_unknown_mode_is_not_an_escape_hatch(self):
        with self.assertRaisesRegex(ValueError, "unknown evidence mode"):
            pilot.compare_inspection(self.historical, self.historical, "ignore")

    def test_changed_local_image_without_matching_integrity_manifest_fails(self):
        (self.root / "public/sources/fixture_0/page-1.webp").write_bytes(b"unrecorded image")
        with self.assertRaisesRegex(ValueError, "image mismatch: fixture_0/1"):
            pilot.check_sources(self.controls)

    def test_changed_local_pdf_fails_before_historical_comparison(self):
        (self.root / "public/sources/fixture_0/original.pdf").write_bytes(b"wrong original")
        with self.assertRaisesRegex(ValueError, "PDF lock mismatch: fixture_0"):
            pilot.check_sources(self.controls)

    def test_changed_local_text_fails_before_historical_comparison(self):
        path = self.root / "data/pages.json"
        records = json.loads(path.read_text())
        records[0]["text"] = "wrong source text"
        path.write_text(json.dumps(records))
        with self.assertRaisesRegex(ValueError, "text mismatch: fixture_0/1"):
            pilot.check_sources(self.controls)


if __name__ == "__main__":
    unittest.main()
