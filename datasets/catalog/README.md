# Unified public task catalog · 2.7.0

The public development collection contains **3,000 tasks** and **10,463 answer fields**. Its 2,480 text tasks and 520 raw-page visual tasks include all 2,826 earlier records in order. Only `catalog_metadata.collection_release` changed in those records.

## [Finance Frontiers · 174](https://india-finance-task-review.helpless-silly98.chatgpt.site/?batch=frontier_174)

The [new batch](snapshots/2.7.0/frontier-174.json) adds 174 unscored text previews with 1,100 numeric fields. In `tasks.jsonl`, select records where `batch_id` is `frontier_174`. All 174 are AI-authored drafts awaiting human expert review.

| Area | Tasks | Numeric fields |
| --- | ---: | ---: |
| Commercial planning | 24 | 143 |
| Treasury | 50 | 318 |
| Assurance | 50 | 321 |
| Transition finance | 50 | 318 |

Each case pairs two historical disclosures with a fictional desk schedule. For example, how much intraday credit does a treasury team need when cash arrives between two payment deadlines? Each submission requires citations for individual fields, a reproducible workpaper and a decision memo. The schedules and answer keys remain private, so these previews cannot be run or scored from the catalog alone.

Public reference records cover **191 tasks with 645 answer checks** across [depth6-60](../depth6-60/), [depth7-100](../depth7-100/) and [professional-31](../professional-31/). The other **2,809 tasks** include questions, output schemas and source links. Their answer keys remain private. Source documents, extracted filing text and page images are excluded.

## Execution and review

`EXECUTION_PROFILES.json` separates the 1,775 core text tasks and 520 visual tasks from 705 professional text tasks. The latter include the original 31 workbench tasks and 674 unscored previews. The model chooses tool names, arguments and order. Only the original professional profile links to the public workbench. The preview profile has no public runtime path.

`catalog_metadata` records exposure, deliverables, review status and reference availability. Review depth varies. Human financial review remains pending. Public questions and references are exposed development material and can share issuers or reports. Use component agent-input exporters for execution. The strict core loader rejects extra catalog fields. Keep evaluator files outside the model’s filesystem and tool scope.

## Offline verification

Run the following from the repository root with Python 3.11 or newer.

```sh
python3 scripts/build_consolidated_catalog.py --check
python3 scripts/verify_catalog.py
python3 -B -m unittest discover -s tests -p test_consolidated_catalog.py -v
```

Without `--check`, the builder rewrites only the three generated catalog files from the pinned baseline snapshot and component inputs. `snapshots/2.1.0rc4/` retains the prior catalog bytes and manifest. `CONSOLIDATION.json` binds input hashes, component versions, execution counts and exact public-reference task membership. `MANIFEST.json` binds the final catalog bytes. Component task/reference/source-lock/rubric data and runtime versions are unchanged. The six pinned preview batches are in `snapshots/2.3.0/` through `snapshots/2.7.0/`.

The professional previews include filing hashes and page counts. Their `pages` lists are empty to avoid revealing reference citations. Baseline source fields retain their original values. A source URL or valid checksum does not by itself establish citation entailment or source redistribution permission.

Catalog annotations are maintainer-owned CC BY 4.0 material. Third-party source rights are excluded. This release includes no new comparative scores. Human expert review and judge calibration remain pending.
