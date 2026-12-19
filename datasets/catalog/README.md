# Unified public task catalog — 2.3.0

This unified collection contains **2,426 public development tasks, 7,074 answer-schema fields, 1,906 text tasks and 520 raw-page visual tasks**. It combines the previous 2,326 questions with 100 investigation previews. Original task IDs, questions, schemas, modalities and source selections are preserved; consolidation changes membership and browsing metadata, not answers or task difficulty.

The 100 new investigations are **unscored development previews**. Their questions, answer schemas and filing links are public. Simulated desk schedules and answer keys are withheld, so these cases cannot be run or scored from this catalog alone. AI review is provisional; adjudication and human finance-expert review are pending.

Public reference records cover **191 tasks / 645 answer checks**: [depth6-60](../depth6-60/), [depth7-100](../depth7-100/) and [professional-31](../professional-31/). The remaining **2,235 tasks are question/schema/source-link catalog entries; their answer keys are not included here**. These counts describe public availability, not an evaluation score. Original reports, extracted filing text and page images are excluded.

`catalog_metadata` distinguishes historical mixed AI review, the two independently AI-reviewed reference subsets, and the professional batch's independent AI blind review. Human finance-expert review remains pending. Review labels do not establish uniform correctness, equal reasoning depth or independent issuer/report samples. All questions and published references are exposed development material, not a hidden holdout.

`EXECUTION_PROFILES.json` defines display-level deliverables and runtime routes. Text/visual modalities remain in `track`; the professional batch retains text modality while requiring a separate workpaper and memo through the generic finance workbench. The evaluated model chooses tool names, arguments and order. These metadata neither implement a planner nor supply a solution. Extra catalog fields are **not** accepted by the strict core task loader: use the component agent-input exporters and keep evaluator files outside the model's filesystem and tool scope.

Reproduce or verify locally without network, source downloads or model calls:

```sh
python3 scripts/build_consolidated_catalog.py --check
python3 scripts/verify_catalog.py
python3 -B -m unittest discover -s tests -p test_consolidated_catalog.py -v
```

Run these commands from the repository root. Without `--check`, the builder rewrites only the three generated catalog files from the pinned baseline snapshot and component inputs. `snapshots/2.1.0rc4/` retains the prior catalog bytes and manifest. `CONSOLIDATION.json` binds input hashes, component versions, execution counts and exact public-reference task membership. `MANIFEST.json` binds the final catalog bytes. Component task/reference/source-lock/rubric data and runtime versions are unchanged. `snapshots/2.3.0/` contains the pinned public preview input.

New professional sources have empty `pages` hints; no answer-key evidence locations are injected into the browsing catalog. Hashes and page counts come from the public source lock. Baseline source fields retain their original values. A source URL or valid checksum does not by itself establish citation entailment or source redistribution permission.

Catalog annotations are maintainer-owned CC BY 4.0 material. Third-party source rights are excluded. Model evaluation of the added professional batch remains unperformed, and no calibrated semantic judge or financial-expert certification is claimed.
