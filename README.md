# Indian Finance Bench + Evidence Desk

Financial research should be inspectable. This project connects questions about Indian companies to original filing pages, explicit calculations and reviewable evidence.

Created and maintained by **Adithya Giridharan**. Built with AI assistance; reviewed task annotations are independently AI checked, not certified by financial experts.

- **[Browse the task library](https://india-finance-task-review.helpless-silly98.chatgpt.site/)** for the **2.6.0 collection of 2,826 tasks**. Its 2,306 text tasks and 520 raw-page visual tasks contain 9,363 answer fields.
- **Explore 200 new question previews.** [Finance mandates](https://india-finance-task-review.helpless-silly98.chatgpt.site/?batch=mandates_100) covers credit, transactions, claims and valuation. [Finance assignments](https://india-finance-task-review.helpless-silly98.chatgpt.site/?batch=assignments_100) covers capital markets, workforce finance, procurement and tax reporting. Each case calls for cited numbers, an auditable workpaper and a decision memo. The simulated schedules and keys needed to run and grade the new tasks remain private.
- **[Run Evidence Desk locally](apps/evidence-desk/README.md):** an investigation workspace with original-page evidence, cited findings, calculations, follow-ups, saved investigations and expert review. The maintainer's hosted workspace remains private.
- **Inspect public reference records for 191 tasks and 645 answer checks:** [60 financial-evidence tasks](datasets/depth6-60/), [100 operating-economics and transaction tasks](datasets/depth7-100/) and [31 professional investigations](datasets/professional-31/). These packages include reference answers, source identities and AI-review provenance. The [complete 2,826-question catalog](datasets/catalog/) includes another 2,635 tasks whose answer keys are not published here. Original source files must be obtained separately.
- **[Examine judge-calibration controls](datasets/judge-calibration-controls/):** 40 synthetic candidate responses across 10 real task/field anchors and five issuers. They separate answer meaning, evidence, citations and output-contract compliance. Source-based AI review and its disagreements are documented; these are development controls, not actual model runs or measured judge performance.
- **[Use the professional workflow batch](datasets/professional-31/):** 31 tasks within the unified catalog, with 141 numerical anchors and one categorical check, an auditable calculation workpaper and decision memo. Its [provider-independent workbench](tools/finance-workbench/) is a distinct execution profile; evaluator references remain outside agent input. The model chooses tool names, arguments and order. Consolidation adds no task-specific planner, model score or calibrated semantic judge.
- **[Integrate a model with the workbench](tools/finance-workbench-provider/):** an optional driver accepts model-selected tools and arguments through a supervisor-supplied transport, with durable request and tool receipts. It ships a scripted offline example; no live transport, provider credentials or model evaluation is included.

## Evidence Desk 0.3.6

Reviewers can check a finding against its cited page and calculation, save issue types and a proposed correction, and compare conflicting edits. Unsaved reviews survive workspace navigation within the page, later composer edits survive slow submissions, and recovery verifies archived provider bytes before replaying them. The reviewer guide includes a worked accounting correction and explains how to verify a downloaded API archive. [Reviewer guide](apps/evidence-desk/docs/REVIEWER_GUIDE.md) · [20-minute finance review](apps/evidence-desk/docs/EXPERT_PILOT.md)

New investigations capture source identity and page digests. Saved labels and exports retain that identity, and review-queue citations open their originating investigation. Changed source evidence stops scoped inspection or continuation; older runs without a captured identity remain readable and explicitly unverified.

A separate 24-case semantic-judge pilot returned a valid verdict for every candidate. On 12 held-out variants from three questions, its review decisions matched all 12 provisional AI labels. Agreement across every graded label held for six. The published controls, judgments and scorer support offline reproduction. The production app and benchmark use their existing grading paths. [Judge methods and results](apps/evidence-desk/docs/JUDGE_PILOT_2026-12-10.md)

## Start with a reproducible check

Python 3.11 or newer is sufficient for record verification and text-harness tests. No API key or source download is needed:

```bash
python3 scripts/verify_records.py
python3 scripts/verify_records.py --records datasets/depth7-100
python3 scripts/verify_catalog.py
python3 scripts/build_consolidated_catalog.py --check
python3 -m unittest discover -s tests -v
python3 datasets/judge-calibration-controls/validate_pack.py
cd benchmark
python3 -m unittest discover -s tests -v
```

The first two commands verify package hashes, task/key membership, evidence-page bounds and all 349 authored numeric derivations across the two reviewed subsets. This is an integrity and arithmetic check, not a model score or independent evidence-entailment assessment. The harness suite uses explicitly synthetic fixtures to test tool boundaries, citations, units, duplicate submissions and tampering.

The catalog checks reproduce the unified collection from pinned inputs, preserve the content and order of all 2,626 earlier questions, and verify the 191-task public-reference partition. [Consolidation manifest](datasets/catalog/CONSOLIDATION.json) · [Execution profiles and deliverables](datasets/catalog/EXECUTION_PROFILES.json). Collection 2.6.0 retains Evidence Desk 0.3.6, core 2.0.0rc1+jsonl20261211 and workbench/provider packages 0.1.0.dev0. The release contains no new model scores.

The calibration validator checks file integrity, case/reference structure, evidence-page provenance and six authored reference calculations. It does not run or calibrate an LLM judge. Expected verdicts and independent review records are kept separate from candidate inputs; do not include them in a judge prompt. The public labels remain fallible AI-reviewed development material, with no human financial-expert certification or hidden test split.

To use the interface, follow the [Evidence Desk setup](apps/evidence-desk/README.md). Downloading its official filings is an explicit local step. Model connections and spending controls are separate from installing or testing the software.

## What the tasks probe

The two earlier reference subsets cover liquidity restrictions, debt and covenant boundaries, acquisition accounting, reporting-perimeter changes, cash versus noncash financing, lease adjustments, segment measures, working-capital claims and reconciliations between presentations and audited statements. Across those 160 tasks, 23 use original pages as visual input and 137 are text-track tasks. The 100-task batch adds operating drivers, utilization, business mix and transaction evidence across 19 companies. Every task in that batch uses one report; many are guided questions with explicit formulas. Four transaction cases are explicitly labeled thinner calibration examples, and the operating lane also contains simpler guided tasks. Multiple cited documents alone do not establish multiple reasoning hops, and an image-input track does not prove that OCR would be insufficient.

The integrated professional batch adds credit and treasury decisions, valuation and transaction scenarios, reporting and governance, insurance/bank risk and fund recovery/liquidity. Its structured anchors are graded separately from its workpaper and memo. All 31 remain development tasks with human finance-expert review pending. The other 500 professional cases span investigations, finance practice, operations, mandates and assignments. They use a separate preview profile with private inputs. Review coverage and depth vary across the catalog.

Each task carries a question, output schema and source IDs. References add expected values, tolerances, calculations and sufficient evidence routes. The 60-task subset includes independent solution records; the 100-task subset includes final acceptance records, adjudication notes and available solve-seal hashes, rather than the full sealed solutions. Original PDFs, extracted filing text and page images are deliberately obtained separately and are not licensed by this repository.

## Evaluation boundaries

The deterministic harness checks numeric tolerances, declared units, finite labels/sets and reviewed citation locations. It flags unfamiliar labels or extra unadjudicated pages for review; it does not decide semantic equivalence or whether a citation entails a claim. See [evaluation methodology](docs/EVALUATION.md) and the [release corrections](RELEASE_NOTES.md).

The public records omit copyrighted source quotes and extraction files. They are not a complete private runtime dataset. Re-running the full harness requires authorized source bytes and the matching extraction and evidence-quote artifacts described in [depth6 source reconstruction](datasets/depth6-60/FETCH_SOURCES.md) and [depth7 source reconstruction](datasets/depth7-100/FETCH_SOURCES.md). This release does not pretend that downloading a PDF automatically reconstructs every historical artifact.

Public development questions and answers are visible. There is no hidden test split, claim of contamination resistance or certified model leaderboard. Comparative model evaluation of this expansion is pending.

## Contribute

Useful contributions include reproducible source corrections, independent expert review, new Indian issuers and task mechanisms, stronger semantic-judge calibration, accessibility fixes and product reliability tests. Read [CONTRIBUTING.md](CONTRIBUTING.md), include physical PDF page numbers and distinguish a wrong reference from an alternative valid answer.

## License and citation

Owned software is [MIT](LICENSE). Owned task/annotation content in the public dataset is CC BY 4.0 as declared in its [release record](datasets/depth6-60/PUBLIC_RELEASE.json). Third-party filings, trademarks, source quotes and provider outputs are excluded. See [NOTICE](NOTICE) and [CITATION.cff](CITATION.cff).

## Ten live investigations

Read the [Evidence Desk trial report](apps/evidence-desk/docs/TRIAL_2026-12-10.md) and its frozen questions. The v0.3.2 software update fixes follow-up context, partial-response handling, calculation provenance and keyboard/page navigation. The trial preserves model errors as well as successful tool execution. No benchmark tasks or references changed in this release.
