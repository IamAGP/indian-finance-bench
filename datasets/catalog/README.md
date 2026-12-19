# Unified public task catalog — 2.4.0

This unified collection contains **2,526 public development tasks, 7,571 answer-schema fields, 2,006 text tasks and 520 raw-page visual tasks**. It combines the previous 2,426 questions with 100 practice previews. Original task IDs, questions, schemas, modalities and source selections are preserved; consolidation changes membership and browsing metadata, not answers or task difficulty.

The 100 new cases are **unscored development previews**. Browse questions, filing links and required fields for treasury, procurement, workforce governance and revenue assurance. Each case calls for a cited calculation, an auditable workpaper and a decision memo. The fictional schedules and answer keys remain private. Human financial review is pending.

Public reference records cover **191 tasks / 645 answer checks**: [depth6-60](../depth6-60/), [depth7-100](../depth7-100/) and [professional-31](../professional-31/). The remaining **2,335 tasks are question/schema/source-link catalog entries; their answer keys are not included here**. These counts describe public availability, not an evaluation score. Original reports, extracted filing text and page images are excluded.

`catalog_metadata` distinguishes historical mixed AI review, the two independently AI-reviewed reference subsets, and the professional batch's independent AI blind review. Human finance-expert review remains pending. Review labels do not establish uniform correctness, equal reasoning depth or independent issuer/report samples. All questions and published references are exposed development material, not a hidden holdout.

`EXECUTION_PROFILES.json` defines display-level deliverables and runtime routes. Text/visual modalities remain in `track`; the professional batch retains text modality while requiring a separate workpaper and memo through the generic finance workbench. The evaluated model chooses tool names, arguments and order. These metadata neither implement a planner nor supply a solution. Extra catalog fields are **not** accepted by the strict core task loader: use the component agent-input exporters and keep evaluator files outside the model's filesystem and tool scope.

Reproduce or verify locally without network, source downloads or model calls:

```sh
python3 scripts/build_consolidated_catalog.py --check
python3 scripts/verify_catalog.py
python3 -B -m unittest discover -s tests -p test_consolidated_catalog.py -v
```

Run these commands from the repository root. Without `--check`, the builder rewrites only the three generated catalog files from the pinned baseline snapshot and component inputs. `snapshots/2.1.0rc4/` retains the prior catalog bytes and manifest. `CONSOLIDATION.json` binds input hashes, component versions, execution counts and exact public-reference task membership. `MANIFEST.json` binds the final catalog bytes. Component task/reference/source-lock/rubric data and runtime versions are unchanged. `snapshots/2.3.0/` and `snapshots/2.4.0/` contain the two pinned preview batches.

New professional sources have empty `pages` hints; no answer-key evidence locations are injected into the browsing catalog. Hashes and page counts come from the public source lock. Baseline source fields retain their original values. A source URL or valid checksum does not by itself establish citation entailment or source redistribution permission.

Catalog annotations are maintainer-owned CC BY 4.0 material. Third-party source rights are excluded. This release includes no new comparative scores. Human expert review and judge calibration remain pending.
