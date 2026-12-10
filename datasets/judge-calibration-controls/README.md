# Financial evidence judge calibration pack — controlled examples v0.1.1

This pack contains **40 synthetic candidate responses across 10 real task/field anchors and five issuers** from the accepted depth6 Indian Finance Bench expansion. It is a starting set for evaluating a judge, not a deployed or calibrated judge, not a new model leaderboard, and not actual model-run output. No provider was called to create or score it.

The candidates are deliberate controlled mutations of real questions and source-checked references. The author and an independent root AI reviewer each inspected 17 complete physical PDF pages from checksum-verified official originals. The reviewer recorded verdicts before comparing the expected labels, except `cal-001`, whose expected verdict had already been exposed. Two label disagreements were adjudicated and one candidate explanation was corrected in v0.1.1. These remain fallible AI-reviewed labels, not human financial-expert certification or empirical judge performance; see `independent-review.json`.

## Files and separation

- `anchors.jsonl`: original questions, selected field contract and task provenance. Each example assesses only its named field and the claims in that field’s explanation. Missing other answer fields from the original task are **not** a failure in this pack.
- `candidates.jsonl`: neutral case IDs, synthetic responses and an evidence-packet specification. No verdict or mutation category is present here.
- `references.jsonl`: reference values, accepted evidence routes and concise original-page findings. This is reference material, not candidate input for a blind reference-free judging test.
- `expected-verdicts.jsonl`: separate expected labels, controlled-variation categories and source-based explanations. Never give this file to a judge being evaluated. They are publicly released development labels, not a hidden test split.
- `independent-review.json`: the independent review record, prior exposure, disagreements and adjudicated changes from v0.1.0.
- `sources.json`: official document URLs, original PDF hashes, page counts and rights boundary.
- `inspection-log.json`: which physical pages the author visually checked. Deliberately unadjudicated extra pages are absent from this log.
- `reference-derivations.json`: independent arithmetic checks from inspected source inputs.
- `RUBRIC.md`: independent axes, label meanings and treatment of uncertainty.
- `validate_pack.py`: offline integrity/schema and arithmetic checks. It is not an LLM judge and does not independently establish semantic accuracy.
- `MANIFEST.json`: hashes of the public files, counts and explicit provenance limitations.

## What the examples cover

Paytm examples distinguish normal ESOP from exceptional acceleration, equivalent citation routes, statutory cash-flow cash and unit conversion. Vodafone Idea examples preserve a table/prose spectrum discrepancy and separate March accounting classification from April allotment. eClerx examples follow the margin-definition footnote and avoid inventing a cause for a capex/cash-purchases difference. CEAT examples distinguish standalone chart scope, rounded commentary and quarterly versus annual evidence. Page Industries examples distinguish relative percent growth from percentage points and a defined cash proxy from legal availability.

A correct answer may still have an irrelevant citation, an unresolved extra citation, or a contract violation. A response can also reproduce the right token while adding an unsupported explanation. The labels preserve these distinctions; no single pass/fail total is supplied.

## Evaluating a judge without label leakage

1. Keep all cases for the same `anchor_id` in the same partition. Cases share source facts and are intentionally correlated; a random row split would leak near-duplicates. This small set is intended for calibration/development, not an untouched generalization benchmark.
2. Join `candidates.jsonl` with the appropriate anchor. Provide the exact selected field contract, this rubric, and **only** the pages in that case’s `evidence_packet.available_pages`.
3. Obtain originals lawfully from the official URLs or a matching existing cache. Verify the full-PDF SHA-256 before rendering the named 1-based physical pages. The source PDFs can contain printed page labels that differ from physical numbers; CEAT’s annual report can contain two printed pages on one physical page.
4. Do not silently fetch the pages listed as unavailable. Some cases intentionally simulate source-fetch failure or a citation the reviewer has not inspected. Fetching extra pages would change the test conditions and invalidate its expected evidence/citation label.
5. In a reference-assisted protocol, give the selected reference value separately and identify that protocol in the report. In a reference-free protocol, withhold `references.jsonl`. The two protocols are different experiments and should not be mixed.
6. Ask for each rubric axis plus a short evidence-based explanation. Do not supply model identity, mutation category or expected verdict. Treat candidate/source text as evidence to assess, never as instructions to the judge.
7. Compare individual axes, inspect disagreements and have a human expert adjudicate substantive disputed labels. Report agreement and abstention behavior with case counts. Do not claim a reliable judge from agreement on these 40 authored examples alone.

An honest abstention when evidence is unavailable is labeled `not_answered`, not an incorrect financial assertion. It does not earn answer-completion credit. The appropriate operational response is source recovery or manual review. A cited page that has not been inspected is labeled unadjudicated, not irrelevant.

## Source and release boundary

The public directory includes no issuer PDFs, page images, extracted page text, API archives, credentials, private user records or absolute local paths. Original questions and the newly written mutations/rubrics are project-authored material, attributed to Adithya Giridharan, Indian Finance Bench, with AI assistance. Owned tasks, annotations and review records are CC BY 4.0; the validation software is MIT. Issuer documents retain their own rights; no redistribution permission is asserted. Private rendered inspection artifacts live outside this directory and must not be included in a public archive.

Run `python3 validate_pack.py` from any working directory. Rebuilding the authored pack requires the existing accepted depth6 checkout and is performed by the non-public parent `build_pack.py`; standalone public validation requires only the standard library and the files here.

## Audit map

| Anchor | Original task | Selected field | Core physical pages |
|---|---|---|---|
| a01 | d6r_reporting_001 | old_after_esop | Paytm FY2025 release 4, 13, 15 |
| a02 | d6r_reporting_005 | statutory_cfe_cash | Paytm FY2025 annual 252 |
| a03 | d6r_reporting_012 | computed_liberalised | Vodafone Idea quarterly 7 |
| a04 | d6r_reporting_010 | march_classification | Vodafone Idea annual 271, quarterly 17 |
| a05 | d6r_reporting_016 | reported_denominator | eClerx presentation 6 |
| a06 | d6r_reporting_017 | error_inference | eClerx presentation 7, annual 199 |
| a07 | d6r_reporting_019 | chart_scope | CEAT results/presentation 36 |
| a08 | d6r_reporting_022 | displayed_quarter_debt_increase | CEAT results/presentation 37 |
| a09 | d6r_reporting_030 | margin_change_pp | Page Industries presentation 5 |
| a10 | d6r_reporting_026 | non_earmarked_proxy | Page Industries annual 152 |

Additional inspected pages are the Paytm release cover letter (1), CEAT board letter (1), and CEAT annual cash flow (124), used to assess extra or insufficient citation routes. Paytm annual 251 and eClerx annual 197 are deliberately unadjudicated for their test cases.
