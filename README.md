# Indian Finance Bench + Evidence Desk

Financial research should be inspectable. This project connects questions about Indian companies to original filing pages, explicit calculations and reviewable evidence.

Created and maintained by **Adithya Giridharan**. Built with AI assistance; reviewed task annotations are independently AI checked, not certified by financial experts.

- **[Browse the task library](https://india-finance-task-review.helpless-silly98.chatgpt.site/):** 2,195 catalog tasks as of release 2.1.0rc3, including 1,694 text and 501 raw-page visual tasks. Catalog size is not the number of tasks evaluated by models.
- **[Run Evidence Desk locally](apps/evidence-desk/README.md):** an investigation workspace with original-page evidence, cited findings, calculations, follow-ups, saved investigations and expert review. The maintainer's hosted workspace remains private.
- **[Inspect the public dataset](datasets/depth6-60/):** 60 newly reviewed development tasks, 226 answer checks and references to 23 complete official filings. The [complete question catalog](datasets/catalog/) is also included; reviewed answer keys in this initial release cover the 60-task subset.
- **[Examine judge-calibration controls](datasets/judge-calibration-controls/):** 40 synthetic candidate responses across 10 real task/field anchors and five issuers. They separate answer meaning, evidence, citations and output-contract compliance. Source-based AI review and its disagreements are documented; these are development controls, not actual model runs or measured judge performance.

## Start with a reproducible check

Python 3.11 or newer is sufficient for record verification and text-harness tests. No API key or source download is needed:

```bash
python3 scripts/verify_records.py
python3 -m unittest discover -s tests -v
python3 datasets/judge-calibration-controls/validate_pack.py
cd benchmark
python3 -m unittest discover -s tests -v
```

The first command verifies package hashes, task/key membership, evidence-page bounds and all 172 authored numeric derivations. This is an integrity and arithmetic check, not a model score or independent evidence-entailment assessment. The harness suite uses explicitly synthetic fixtures to test tool boundaries, citations, units, duplicate submissions and tampering.

The calibration validator checks file integrity, case/reference structure, evidence-page provenance and six authored reference calculations. It does not run or calibrate an LLM judge. Expected verdicts and independent review records are kept separate from candidate inputs; do not include them in a judge prompt. The public labels remain fallible AI-reviewed development material, with no human financial-expert certification or hidden test split.

To use the interface, follow the [Evidence Desk setup](apps/evidence-desk/README.md). Downloading its official filings is an explicit local step. Model connections and spending controls are separate from installing or testing the software.

## What the tasks probe

The released sample covers liquidity restrictions, debt and covenant boundaries, acquisition accounting, reporting-perimeter changes, cash versus noncash financing, lease adjustments, segment measures, working-capital claims and reconciliations between presentations and audited statements. Four tasks use original pages as visual input; the other 56 are text-track tasks. Multiple cited documents alone do not establish that a task requires multiple reasoning hops.

Each task carries a question, output schema and source IDs. References add expected values, tolerances, calculations and sufficient evidence routes. Independent solutions and adjudication notes are included. Original PDFs, extracted filing text and page images are deliberately obtained separately and are not licensed by this repository.

## Evaluation boundaries

The deterministic harness checks numeric tolerances, declared units, finite labels/sets and reviewed citation locations. It flags unfamiliar labels or extra unadjudicated pages for review; it does not decide semantic equivalence or whether a citation entails a claim. See [evaluation methodology](docs/EVALUATION.md).

The public records omit copyrighted source quotes and extraction files. They are not a complete private runtime dataset. Re-running the full harness requires authorized source bytes and the matching extraction and evidence-quote artifacts described in [source reconstruction](datasets/depth6-60/FETCH_SOURCES.md). This release does not pretend that downloading a PDF automatically reconstructs every historical artifact.

Public development questions and answers are visible. There is no hidden test split, claim of contamination resistance or certified model leaderboard. Fresh model evaluation of this expansion is pending.

## Contribute

Useful contributions include reproducible source corrections, independent expert review, new Indian issuers and task mechanisms, stronger semantic-judge calibration, accessibility fixes and product reliability tests. Read [CONTRIBUTING.md](CONTRIBUTING.md), include physical PDF page numbers and distinguish a wrong reference from an alternative valid answer.

## License and citation

Owned software is [MIT](LICENSE). Owned task/annotation content in the public dataset is CC BY 4.0 as declared in its [release record](datasets/depth6-60/PUBLIC_RELEASE.json). Third-party filings, trademarks, source quotes and provider outputs are excluded. See [NOTICE](NOTICE) and [CITATION.cff](CITATION.cff).
