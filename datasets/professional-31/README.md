# Professional finance investigations — 31 development tasks

This development component contains **31 investigations, 142 structured checks (141 numerical and one categorical), 17 issuer labels and 31 source documents**. Collection **2.2.0 incorporates all 31 into the unified 2,326-task catalog**, while retaining this component's original task/reference/source-lock bytes and 0.1.0 development execution profile. Consolidation establishes no new model score.

The original `PUBLIC_RELEASE.json` assembly record and `agent-input/track.json` retain their historical pre-consolidation baseline fields. Current collection membership and public reference coverage are defined by [the consolidated manifest](../catalog/CONSOLIDATION.json). This README integration notice and its entry in `SHA256SUMS` are the only changes inside this component; previously published archives remain unchanged.

The tasks cover treasury and credit, valuation and transactions, reporting and governance, insurance/bank risk and operational recovery workflows. They require cited answers, a calculation workpaper and a separate memo. AI-authored references were independently blind-solved and reconciled by other AI reviewers; human finance-expert certification and a calibrated semantic judge are absent. All task/reference material is public development data, not a hidden holdout.

## Install and check without source downloads or model calls

From the repository root, with Python 3.11+ and local setuptools/wheel build tools:

```sh
python -m pip install --no-index --no-deps --no-build-isolation ./benchmark ./tools/finance-workbench
python datasets/professional-31/validate_pack.py --installed-core
finance-workbench --catalog
PYTHONPATH=tools/finance-workbench:benchmark python -m unittest discover -s tools/finance-workbench/tests
PYTHONPATH=tools/finance-workbench:benchmark python -m unittest discover -s datasets/professional-31/tests
```

Both packages use only the standard library for text execution and synthetic verification. The toolkit's `source` extra pins the local core distribution version. `core-compatibility.json` additionally pins every reviewed core implementation file, including the corrected literal-Unicode JSONL boundary. The `--installed-core` validator checks both installed distributions, their versions and their implementation-file hashes. It works from an extracted task archive without the source checkout. Without that flag, validation checks the source files in the repository. An old or modified package does not qualify merely because its API imports.

The toolkit is a provider-independent tool environment and durable JSONL supervisor. A model runner must select its tool calls; this package does not run a model or generate answers itself. Tests drive explicitly synthetic tool requests and do not measure agent performance.

## Obtain sources and investigate

Original issuer PDFs and extracted pages are excluded. Obtain the exact official originals lawfully and save each as `DOC_ID.pdf`. Source reproduction additionally requires the exact PyMuPDF version in `agent-input/source-lock.json`; source files that have changed are rejected rather than silently substituted.

```sh
python datasets/professional-31/agent-input/prepare_sources.py \
  --originals /path/to/lawful-originals --destination /path/to/new-agent-input
finance-workbench --public-export /path/to/new-agent-input \
  --task-id pd9r_digit_lob_capital_switch --briefing
finance-workbench --public-export /path/to/new-agent-input \
  --task-id pd9r_digit_lob_capital_switch --catalog
finance-workbench --public-export /path/to/new-agent-input \
  --task-id pd9r_digit_lob_capital_switch --journal /path/to/new-run.sqlite \
  --run-id investigation_001 --create
```

The durable command consumes JSONL envelopes on stdin. Each envelope has a stable `request_id` and a `request` containing `tool` and `arguments`. Resume later with `--resume`; identical IDs replay the committed response and divergent retries are rejected. Source and implementation drift fail closed. See [the exact protocol](../../tools/finance-workbench/CLI_PROTOCOL.md) for examples and budgets. No API key or paid inference is invoked by these commands.

The seven generic workbench operations cover decimal calculations/sensitivity, source-linked tables and CSV/artifacts. Source mode adds task-scoped search, page reading and schema-only submission. The operations contain no task-specific answer branches, gold lookup or automatic semantic evaluation. The local journal is not a cloud backup.

## Evaluate separately

The `agent-input/` directory contains questions, schemas and source metadata only. Never mount `evaluator/` in the evaluated model's filesystem or expose its contents through agent tools. Run evaluation in a separate process after recording the submission:

```sh
python datasets/professional-31/evaluator/prepare_evaluator.py \
  --packet datasets/professional-31/agent-input \
  --references datasets/professional-31/evaluator \
  --source-input /path/to/new-agent-input --originals /path/to/lawful-originals \
  --destination /path/to/new-private-evaluator --submission /path/to/submissions.jsonl
```

Published references contain page locators, numerical anchors, tolerances, authored derivations and semantic rubrics. Required source quotations are reconstructed only from verified local pages. The core grader checks anchors and citation locations; it does not establish evidence entailment or memo quality. Wrong answers remain wrong. Source-linked artifacts and their existence do not make their interpretation correct.

Source preparation supports `--verified-cache PRIOR_LOCAL_INPUT`, validates that prior public packet and reuses identical extraction bytes. Every original PDF is still hash-checked. It makes downloads only when `--fetch` is explicitly selected. Reconstruction creates new directories and never replaces earlier outputs. macOS atomic no-replace publication is tested; Linux behavior is covered by the proposed CI job and needs a successful runner before a platform pass is claimed. Unsupported primitives/filesystems fail closed. Original PDFs are hardlinked in a private evaluator on the same filesystem; these links are not independent backups and must not be edited.

## What remains held

The recent recovery review held Suraksha because its legal-ranking interpretation remains materially ambiguous and held Interdril because the required original image tables need a verified visual adapter. Neither task nor its sources is in this runnable text package. [Held-case summary](held_cases.json) gives reasons without answers. Earlier release generations and original source archives remain unchanged.

Keep correlated issuer/report and mechanism bundles together when designing future splits. Several investigations using the same company or report are not independent issuer samples. Historical rules, reporting dates and authored scenario assumptions are bounded by the individual questions; they are not current market recommendations.

## License and provenance

Maintainer-owned software is MIT under the repository license. Authored task/answer/annotation content follows the repository's CC BY 4.0 policy, attributed to **Adithya Giridharan, Indian Finance Bench**. These grants exclude third-party reports, extraction text, page images, trademarks and provider outputs. Downloadability is not redistribution permission. See [PUBLIC_RELEASE.json](PUBLIC_RELEASE.json), [review provenance](review_provenance.json) and [NOTICE](../../NOTICE).

`SHA256SUMS` binds this dataset package; `core-compatibility.json` binds its core dependency; the toolkit source/wheel identity is recorded in `environment-identity.json`. Integrity and reference-serialization checks are not financial-expert certification or model scores.
