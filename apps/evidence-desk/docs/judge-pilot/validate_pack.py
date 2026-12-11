"""Check source locks, split and label schemas, comparator and scorer behavior offline."""
from collections import Counter, defaultdict
from decimal import Decimal as D
import argparse
import hashlib
import json
from pathlib import Path
import re
from numeric import compare
from score import AXES, CLAIM_AXES, FROZEN, ROOT, read_rows, score

APP = ROOT.parents[1]

def insist(condition, explanation):
    if not condition:
        raise ValueError(explanation)

def digest(content):
    return hashlib.sha256(content).hexdigest()

def inspection_differences(expected, actual):
    # Only summary metadata and digest fields may enter CI logs, never page content.
    def fields(documents):
        values = {}
        for index, document in enumerate(documents):
            doc = document["docId"]
            values[doc, None, "documentIndex"] = index
            for field in ("issuer", "url", "pdfSha256"):
                if field in document:
                    values[doc, None, field] = document[field]
            for position, page in enumerate(document["inspectedPhysicalPages"]):
                number = page["physicalPage"]
                values[doc, number, "pageIndex"] = position
                for field in ("imageSha256", "textSha256"):
                    if field in page:
                        values[doc, number, field] = page[field]
        return values

    def bounded(value):
        if isinstance(value, str) and len(value) > 240:
            return value[:240] + "…"
        if type(value) in (str, int) or value is None:
            return value
        return "<invalid metadata type>"

    try:
        historical, fetched = fields(expected), fields(actual)
    except (KeyError, TypeError):
        return "malformed inspection metadata; no page content logged"
    differences = []
    count = 0
    for doc, page, field in dict.fromkeys([*historical, *fetched]):
        key = (doc, page, field)
        before, after = historical.get(key, "<absent>"), fetched.get(key, "<absent>")
        if before == after:
            continue
        count += 1
        if len(differences) < 24:
            differences.append({"docId": bounded(doc), "physicalPage": bounded(page), "field": field,
                                "expected": bounded(before), "actual": bounded(after)})
    if not count:
        return "inspection record structure differs outside the logged metadata fields"
    return json.dumps({"fieldDifferences": count, "omitted": count - len(differences),
                       "differences": differences}, ensure_ascii=True)

def compare_inspection(expected, actual, evidence_mode="exact-pilot"):
    """Compare historical evidence with a verified local corpus, without rewriting either."""
    insist(evidence_mode in ("exact-pilot", "rebuilt-corpus"), "unknown evidence mode")

    def without_image_hashes(documents):
        insist(type(documents) is list and 0 < len(documents) <= 100, "invalid inspection documents")
        result, doc_ids = [], set()
        for document in documents:
            insist(type(document) is dict and set(document) == {
                "docId", "issuer", "url", "pdfSha256", "inspectedPhysicalPages"
            }, "invalid inspection document fields")
            doc_id = document["docId"]
            insist(type(doc_id) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,100}", doc_id)
                   and doc_id not in doc_ids, "invalid or duplicate inspection document ID")
            doc_ids.add(doc_id)
            insist(all(type(document[name]) is str and document[name]
                       for name in ("issuer", "url")), "invalid inspection metadata")
            insist(type(document["pdfSha256"]) is str and re.fullmatch(r"[0-9a-f]{64}", document["pdfSha256"]),
                   "invalid inspection PDF digest")
            pages = document["inspectedPhysicalPages"]
            insist(type(pages) is list and 0 < len(pages) <= 1000, "invalid inspection pages")
            normalized_pages, numbers = [], set()
            for page in pages:
                insist(type(page) is dict and set(page) == {"physicalPage", "imageSha256", "textSha256"},
                       "invalid inspection page fields")
                number = page["physicalPage"]
                insist(type(number) is int and number > 0 and number not in numbers,
                       "invalid or duplicate inspection page")
                numbers.add(number)
                insist(all(type(page[name]) is str and re.fullmatch(r"[0-9a-f]{64}", page[name])
                           for name in ("imageSha256", "textSha256")), "invalid inspection page digest")
                normalized_pages.append(page | {"imageSha256": None})
            result.append(document | {"inspectedPhysicalPages": normalized_pages})
        return result

    historical = without_image_hashes(expected)
    rebuilt = without_image_hashes(actual)
    # Only the image digest may vary in rebuilt-corpus mode. Order, membership,
    # structure, original PDFs, text and all metadata still have to match exactly.
    if historical != rebuilt or (evidence_mode == "exact-pilot" and expected != actual):
        detail = inspection_differences(expected, actual)
        raise ValueError(f"inspection records differ from fetched bytes: {detail}")
    differences = []
    for before, after in zip(expected, actual):
        for old_page, new_page in zip(before["inspectedPhysicalPages"], after["inspectedPhysicalPages"]):
            if old_page["imageSha256"] != new_page["imageSha256"]:
                differences.append({"docId": before["docId"], "physicalPage": old_page["physicalPage"],
                                    "expectedSha256": old_page["imageSha256"], "actualSha256": new_page["imageSha256"]})
    return {"evidenceMode": evidence_mode, "historicalImageBytesExact": not differences,
            "historicalImageDifferences": differences}

def check_sources(controls):
    app_sources = {s["id"]:s for s in json.loads((APP / "data/source-lock.json").read_text())["sources"]}
    integrity = {s["id"]:s for s in json.loads((APP / "data/source-integrity.json").read_text())}
    texts = {(p["docId"],p["page"]):p["text"] for p in json.loads((APP / "data/pages.json").read_text())}
    pages = defaultdict(set)
    split_docs = defaultdict(set)
    for row in controls.values():
        payload = row["input"]
        insist(set(row) == {"caseId","partition","groupId","input"}, "unexpected outer packet field")
        insist(set(payload) == {"protocol","question","requirements","claims","evidence"}, "unexpected judge input field")
        insist(payload["protocol"] == "product_reference_free", "wrong protocol")
        for name, fields in (("requirements",{"id","text"}),("claims",{"id","text","citations"})):
            items = payload[name]
            insist(items and len({i["id"] for i in items}) == len(items), "invalid IDs")
            insist(all(set(i) == fields for i in items), "unexpected input item")
        exposed = {(r["docId"],r["page"]) for r in payload["evidence"]}
        insist(len(exposed) == len(payload["evidence"]), "duplicate source page")
        citations = [r for c in payload["claims"] for r in c["citations"]]
        for address in payload["evidence"] + citations:
            insist(set(address) == {"docId","page"} and type(address["page"]) is int, "invalid address")
            doc, page = address["docId"], address["page"]
            insist(doc in app_sources and 1 <= page <= app_sources[doc]["pageCount"], "source out of bounds")
        for doc, page in exposed:
            pages[doc].add(page)
            split_docs[row["partition"]].add(doc)
    insist(split_docs["development"].isdisjoint(split_docs["heldout"]), "source leak")
    manifest = []
    for doc, nums in sorted(pages.items()):
        source = app_sources[doc]
        locked = integrity[doc]
        folder = APP / "public/sources" / doc
        original = digest((folder / "original.pdf").read_bytes())
        insist(original == source["sha256"] == locked["pdfSha256"], f"PDF lock mismatch: {doc}")
        rendered = []
        for num in sorted(nums):
            image = digest((folder / f"page-{num}.webp").read_bytes())
            text = digest(texts[(doc,num)].encode())
            insist(image == locked["imageSha256"][str(num)], f"image mismatch: {doc}/{num}")
            insist(text == source["pageTextSha256"][str(num)], f"text mismatch: {doc}/{num}")
            rendered.append({"physicalPage":num,"imageSha256":image,"textSha256":text})
        manifest.append({"docId":doc,"issuer":source["issuer"],"url":source["url"],
                         "pdfSha256":original,"inspectedPhysicalPages":rendered})
    return manifest

def check_numeric():
    # Source inputs transcribed from the authenticated pages recorded in source-inspection.json.
    ref = dict(entity="Page Industries",period="Q4 FY2024 to Q4 FY2025",measure="displayed EBITDA margin change",
               unit="percentage points",value=str(D("21.4")-D("16.6")),absoluteTolerance="0.005")
    base = {k:v for k,v in ref.items() if k != "absoluteTolerance"}
    fixtures = [
        ({"unit":"basis points","value":"480"},"correct","wrong_unit"),
        ({"unit":"relative percent","value":"4.8"},"incorrect","wrong_unit"),
        ({"period":"FY2024 to FY2025","value":"2.7"},"incorrect","pass"),
        ({"measure":"relative EBITDA amount growth","value":"43.2"},"incorrect","pass"),
        ({"entity":"CEAT","value":"4.8"},"incorrect","pass"),
        ({"value":"4.805"},"correct","pass"),
        ({"value":"4.8050001"},"incorrect","pass"),
        ({"value":"NaN"},"undetermined","invalid_number"),
        ({"value":None},"undetermined","incomplete"),
    ]
    for change, semantic, form in fixtures:
        result = compare(base | change,ref,enforce_output_unit=True)
        insist((result["semantic"],result["representation"]) == (semantic,form), f"comparator fixture: {change}")
    other = [
        ("Paytm","Q4 FY2025","reported EBITDA after ordinary ESOP","INR crore",D(81)-D(169),"INR billion","-0.88"),
        ("CEAT","Q3 to Q4 FY2025","debt increase","INR crore",D(1928)-D(1835),"INR million","930"),
        ("HUL","31 March 2025","parent owners equity","INR crore",D(49609)-D(207),"INR crore",str(D(235)+D(49167))),
        ("ICICI General","FY2025","combined ratio excluding CAT","percent level",D("102.4"),"percent level","102.4"),
        ("Wipro","April outlook for June 2025 quarter","IT services guidance low","USD million",D(2505),"USD billion","2.505"),
        ("Wipro","April outlook for June 2025 quarter","IT services guidance high","USD million",D(2557),"USD billion","2.557"),
    ]
    for entity,period,measure,unit,value,got_unit,got in other:
        ref = dict(entity=entity,period=period,measure=measure,unit=unit,value=str(value),absoluteTolerance="0")
        result = compare(ref | {"unit":got_unit,"value":got},ref)
        insist(result["semantic"] == "correct", f"source-derived comparator fixture: {entity}")
    return len(fixtures) + len(other)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-mode", choices=("exact-pilot", "rebuilt-corpus"), default="exact-pilot",
                        help="Default requires historical image bytes; rebuilt-corpus reports image differences without certifying equivalent pilot inputs.")
    args = parser.parse_args()
    for name, expected in FROZEN.items():
        insist(digest((ROOT / name).read_bytes()) == expected, f"frozen hash mismatch: {name}")
    controls = read_rows(ROOT / "controls.jsonl","caseId")
    golds = read_rows(ROOT / "expected.jsonl","caseId")
    insist(set(controls) == set(golds) and len(controls) == 24, "case IDs mismatch")
    partitions = Counter(c["partition"] for c in controls.values())
    insist(partitions == {"development":12,"heldout":12}, "partition counts")
    groups = defaultdict(set)
    for case_id,c in controls.items():
        groups[c["partition"]].add(c["groupId"])
        g = golds[case_id]
        for name,axes in (("requirements",("completion",)),("claims",CLAIM_AXES)):
            stored = g[name]
            insist([r["id"] for r in c["input"][name]] == [r["id"] for r in stored], "expected ID mismatch")
            insist(all(x[a] in AXES[a] for x in stored for a in axes), "unknown expected label")
        insist(type(g["reviewNeeded"]) is bool, "expected routing label must be boolean")
    insist(groups["development"].isdisjoint(groups["heldout"]), "task-family leak")
    manifest = check_sources(controls)
    stored = json.loads((ROOT / "source-inspection.json").read_text())
    evidence = compare_inspection(stored["documents"], manifest, args.evidence_mode)
    numerical = check_numeric()
    # Oracle and missing predictions exercise scorer denominators; these are software fixtures.
    oracle = {i: {"status":"ok","verdict":g} for i,g in golds.items()}
    perfect = score(controls,golds,oracle)
    empty = score(controls,golds,{})
    insist(perfect["allAxesExact"]["rate"] == 1 and perfect["unsafeAcceptance"]["numerator"] == 0, "scorer oracle")
    insist(empty["coverage"] == {"numerator":0,"denominator":24,"rate":0.0}, "scorer missingness")
    bad = dict(oracle)
    one = next(iter(bad))
    bad[one] = {"status":"ok","verdict":{"reviewNeeded":"false"}}
    insist(score(controls,golds,bad)["availability"]["invalid"] == 1, "malformed verdict accepted")
    print(json.dumps({"scheduledCases":len(controls),"partitions":partitions,"groups":{k:len(v) for k,v in groups.items()},
                      "questions":len({i["input"]["question"] for i in controls.values()}),
                      "claimSlots":sum(len(g["claims"]) for g in golds.values()),
                      "requirementSlots":sum(len(g["requirements"]) for g in golds.values()),
                      "verifiedOriginals":len(manifest),"verifiedImageAndTextPairs":sum(len(m["inspectedPhysicalPages"]) for m in manifest),
                      "numericFixtures":numerical,"scoreContractFixtures":3,"frozenSha256":FROZEN,
                      **evidence,
                      "method":"offline artifact checks, no judge calls or human label verification"},indent=2))
if __name__ == "__main__":
    main()
