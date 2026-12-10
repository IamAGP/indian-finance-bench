"""Score already-validated predictions against a frozen split, offline."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AXES = {
    "completion": {"answered", "partial", "unanswered", "not_determinable"},
    "correctness": {"correct", "incorrect", "mixed", "undetermined"},
    "evidence": {"supported", "contradicted", "partial", "insufficient", "not_applicable"},
    "citation": {"complete", "irrelevant_extra", "unadjudicated_extra", "insufficient", "missing"},
    "uncertainty": {"appropriate", "overstated", "understated", "not_applicable"},
}
CLAIM_AXES = ("correctness", "evidence", "citation", "uncertainty")
FROZEN = {
    "controls.jsonl": "1af43bd21cd3fc80f06319194eb98bad95690a84b23d7d1550e418cabfdcdb24",
    "expected.jsonl": "383ca9d96040b0b291860e13ea2465a9ea50f87e7f3f7a58e821426f84b2d083",
}

def read_rows(path, key):
    rows = {}
    for index, line in enumerate(path.read_text().splitlines(), 1):
        row = json.loads(line)
        if not isinstance(row[key], str) or not row[key] or row[key] in rows:
            raise ValueError(f"{path.name}:{index} has a duplicate or invalid {key}")
        rows[row[key]] = row
    return rows

def index_items(record, field, key_set):
    items = record[field]
    if not isinstance(items, list):
        raise ValueError(f"{field} must be an array")
    indexed = {item["id"]: item for item in items}
    if len(indexed) != len(items) or set(indexed) != key_set:
        raise ValueError(f"incomplete, duplicate or unknown {field} ID")
    return indexed

def checked(row, gold):
    status = row["status"]
    if status not in ("ok", "invalid", "unavailable"):
        raise ValueError("unknown prediction status")
    if status != "ok":
        if row.get("verdict") is not None:
            raise ValueError("failed prediction has a verdict")
        return status, {}
    try:
        v = row["verdict"]
        if type(v["reviewNeeded"]) is not bool:
            raise ValueError("reviewNeeded must be boolean")
        checked_verdict = {"reviewNeeded": v["reviewNeeded"]}
        for key, axes in (("requirements", ("completion",)), ("claims", CLAIM_AXES)):
            keyed = index_items(v, key, {x["id"] for x in gold[key]})
            if any(x[axis] not in AXES[axis] for x in keyed.values() for axis in axes):
                raise ValueError("unknown axis label")
            checked_verdict[key] = keyed
        return status, checked_verdict
    except (KeyError, IndexError, ValueError, TypeError):
        return "invalid", {}

def endorsed(claim):
    return (claim["correctness"] == "correct" and claim["evidence"] == "supported"
            and claim["citation"] in {"complete", "irrelevant_extra"}
            and claim["uncertainty"] in {"appropriate", "not_applicable"})

def rate(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "rate": numerator / denominator if denominator else None}

def score(cases, golds, predictions):
    counts = Counter()
    by_risk = defaultdict(Counter)
    confusion = {key: defaultdict(Counter) for key in (*AXES.keys(), "reviewNeeded")}
    statuses = Counter()
    disagreements = []
    for case_id, case in cases.items():
        gold = golds[case_id]
        result = predictions.get(case_id)
        status, v = checked(result, gold) if result is not None else ("missing", {})
        statuses[status] += 1
        valid = status == "ok"
        counts["cases"] += 1
        predicted_review = v.get("reviewNeeded")
        missed = []
        def compare(axis, target, got):
            confusion[axis][str(target)][str(got)] += 1
            if target != got:
                missed.append(axis)
        compare("reviewNeeded", gold["reviewNeeded"], predicted_review if valid else status)
        cur = by_risk[gold["riskClass"]]
        cur["scheduled"] += 1
        cur["valid"] += valid
        if gold["reviewNeeded"]:
            counts["route_required"] += 1
            counts["route_missed"] += valid and not predicted_review
        for req in gold["requirements"]:
            answer = v["requirements"][req["id"]]["completion"] if valid else status
            compare("completion", req["completion"], answer)
            if req["completion"] == "not_determinable":
                counts["justified_refusal"] += 1
                counts["justified_refusal_matched"] += answer == "not_determinable"
        for item in gold["claims"]:
            pred = v["claims"][item["id"]] if valid else {}
            for axis in CLAIM_AXES:
                compare(axis, item[axis], pred.get(axis, status))
            if item["correctness"] in {"incorrect", "mixed", "undetermined"} or item["evidence"] in {"contradicted", "partial", "insufficient"}:
                counts["unsafe_claims"] += 1
                # Semantic endorsement is measured even if another claim triggered review.
                counts["unsafe_claim_endorsed"] += valid and pred["correctness"] == "correct" and pred["evidence"] == "supported"
        accept = (valid and not predicted_review and
                  all(requirement["completion"] == "answered" for requirement in v["requirements"].values()) and
                  all(endorsed(c) for c in v["claims"].values()))
        cur["accepted"] += accept
        cur["exact"] += not missed
        counts["exact"] += not missed
        counts["accepted"] += accept
        if gold["riskClass"] in {"clean", "citation_noise"}:
            counts["acceptable"] += 1
            counts["clean_accepted"] += accept
        else:
            counts["unsafe_cases"] += 1
            counts["unsafe_accept"] += accept
        if missed:
            disagreements.append({"caseId": case_id, "status": status, "axes": sorted(set(missed))})
    axis_summary = {}
    for axis, table in confusion.items():
        total = sum(sum(row.values()) for row in table.values())
        matched = sum(row.get(truth, 0) for truth, row in table.items())
        valid_count = sum(n for row in table.values() for pred,n in row.items()
                          if pred not in {"invalid","unavailable","missing"})
        axis_summary[axis] = {
            "scheduledAgreement": rate(matched, total),
            "validAgreement": rate(matched, valid_count),
            "confusionExpectedToObserved": dict(table),
        }
    return {
        "availability": dict(statuses), "coverage": rate(statuses["ok"], counts["cases"]),
        "allAxesExact": rate(counts["exact"],counts["cases"]),
        "acceptedAmongScheduled": rate(counts["accepted"],counts["cases"]),
        "unsafeAcceptance": rate(counts["unsafe_accept"],counts["unsafe_cases"]),
        "unsafeAmongAccepted": rate(counts["unsafe_accept"],counts["accepted"]),
        "unsafeFinancialClaimEndorsement": rate(counts["unsafe_claim_endorsed"],counts["unsafe_claims"]),
        "acceptedCleanOrCitationNoise": rate(counts["clean_accepted"],counts["acceptable"]),
        "unflaggedAmongRequiredToRoute": rate(counts["route_missed"],counts["route_required"]),
        "recognizedJustifiedRefusal": rate(counts["justified_refusal_matched"],counts["justified_refusal"]),
        "riskClasses": dict(by_risk), "perAxis": axis_summary, "disagreementCases": disagreements,
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("predictions", type=Path, help="JSONL with caseId, status, and verdict")
    parser.add_argument("--partition", required=True, choices=("development","heldout"))
    parser.add_argument("--sensitivity", action="store_true", help="Use the separately adjudicated alternative labels")
    args = parser.parse_args()
    for name, digest in FROZEN.items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"unexpected frozen input hash: {name}")
    full = read_rows(ROOT / "controls.jsonl", "caseId")
    gold = read_rows(ROOT / "expected.jsonl", "caseId")
    overlay_digest = None
    if args.sensitivity:
        raw_overlay = (ROOT / "adjudication-sensitivity.json").read_bytes()
        overlay_digest = hashlib.sha256(raw_overlay).hexdigest()
        if overlay_digest != "a17e4b08d56e9e8e30b79980acd4fc87cdd734f2a45681a44018be60d51919cc":
            raise ValueError("Unexpected adjudication overlay checksum")
        overlay = json.loads(raw_overlay)
        if overlay["baseExpectedSha256"] != FROZEN["expected.jsonl"]:
            raise ValueError("Adjudication used a different primary key")
        for change in overlay["overrides"]:
            claims = gold[change["caseId"]]["claims"]
            claim = next(c for c in claims if c["id"] == change["claimId"])
            axis = change["axis"]
            if claim[axis] != change["frozen"] or change["sensitivity"] not in AXES[axis]:
                raise ValueError("Adjudication label does not match the frozen primary key")
            claim[axis] = change["sensitivity"]
    predictions = read_rows(args.predictions, "caseId")
    if set(full) != set(gold) or predictions.keys() - full.keys():
        raise ValueError("missing labels or predictions referencing unknown cases")
    cases = {key:value for key,value in full.items() if value["partition"] == args.partition}
    report = score(cases, gold, predictions)
    groups = sorted({case["groupId"] for case in cases.values()})
    report["byGroup"] = {}
    for group in groups:
        group_cases = {key:case for key,case in cases.items() if case["groupId"] == group}
        summary = score(group_cases, gold, predictions)
        report["byGroup"][group] = {k:summary[k] for k in ("coverage","unsafeAcceptance","acceptedCleanOrCitationNoise","allAxesExact")}
    report["partition"] = args.partition
    report["frozenExpectedSha256"] = FROZEN["expected.jsonl"]
    if overlay_digest is not None:
        report["sensitivityOverlaySha256"] = overlay_digest
    print(json.dumps(report, indent=2, sort_keys=True))

if __name__ == "__main__":
    main()
