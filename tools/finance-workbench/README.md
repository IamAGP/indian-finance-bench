# Indian Finance Professional Workbench

A local, provider-independent tool environment for financial investigations. Models choose their evidence, assumptions, formulas and conclusions; the workbench executes bounded operations and records their outputs. There are no model SDKs, API keys, hidden model calls or task-specific answer routes in the tools.

This is a **development toolkit for a separate professional benchmark track**, not a hosted product, an operating-system sandbox, a calibrated financial judge or a set of model evaluation results. The existing benchmark environment is unchanged.

## Run locally without installation

Python 3.11 or later is required. Runtime code uses the Python standard library, including SQLite. From this directory:

```sh
python3 -m finance_workbench --catalog
```

This prints the seven base tool schemas and does not call any network or model. No package installation is needed when running from the toolkit directory.

The `pyproject.toml` also supports local packaging. In an environment that already has pip, setuptools 68+ and wheel build support, an offline installation is:

```sh
python3 -m pip install --no-index --no-deps --no-build-isolation .
finance-workbench --catalog
```

The CLI never installs dependencies automatically. Use a dedicated Python environment when installing; the package has no runtime dependencies. Build tools are packaging prerequisites, not tools available to a model.

## Capabilities

| Mode | Available tools | Purpose |
|---|---|---|
| Base workbench | `calculate_model`, `create_table`, `query_table`, `write_artifact`, `export_table_csv`, `read_artifact`, `list_workspace` | Named Decimal formulas, scenario overrides, typed agent-constructed tables, filters/aggregations, and immutable JSON/Markdown/CSV artifacts |
| Public-source workbench | The seven base tools plus `search_sources`, `read_document`, `finish` | Scoped lexical search, extracted-text page reads, and schema-only submission of answers with a workpaper and separate memo |

Formula arithmetic uses an AST allowlist, explicit Decimal contexts, named dependencies, bounded powers and explicit rounding. There is no arbitrary Python, SQL or shell execution. Table values and source citations are supplied by the agent; aggregation preserves amount and row-selection evidence references. CSV exports protect literal cells against formula interpretation and disclose escape prefixes.

`finish` validates answer shape, units, assigned citation locations, existing artifact types and nonempty Markdown. It stores a hashed `final_submission` artifact and closes the run. It does not decide whether the financial answer, cited claim, memo or workpaper is correct.

## Base workbench session

Create a supervisor-owned registry such as `pages.json`:

```json
[["company_annual_2025", 10], ["company_annual_2025", 11]]
```

Then create a durable run:

```sh
python3 -m finance_workbench --journal runs.sqlite --run-id example_run --create --evidence-pages pages.json --receipt session-1.json
```

Send one UTF-8 JSON envelope per line on stdin:

```json
{"request_id":"call_001","request":{"tool":"write_artifact","arguments":{"artifact_id":"memo","format":"markdown","content":"An investigation memo, with citations and assumptions."}}}
```

Each response is printed **after the database transaction commits**. Restart with the same source configuration and `--resume`, using a new receipt filename. Retry the same request using the same `request_id`; its saved response is returned without another call. Reusing an ID with different arguments is rejected.

Without `--journal`, omit `--run-id`, `--create` and `--resume`; input lines are direct `{ "tool": ..., "arguments": ... }` requests and state exists only in that process. See [CLI_PROTOCOL.md](CLI_PROTOCOL.md) for malformed-input handling, reserved IDs, byte limits, exhausted-run retries and exit codes.

## Public-source mode and its optional local dependency

Source mode uses the actual public loader from the compatible `india_finance_bench.core` package. The local `source` extra pins `indian-finance-bench-core==2.0.0rc1+jsonl20261211`; install `../../benchmark` alongside this package without fetching a similarly named external distribution. Verify exact core file hashes with the professional dataset validator before a run. Make the **published benchmark's `benchmark` directory** available locally; it must contain `india_finance_bench/`. The following is an example shell configuration, not a download:

```sh
export PYTHONPATH="/path/to/published-release/benchmark${PYTHONPATH:+:$PYTHONPATH}"
```

The source export must be an allowlisted public export with `manifest.json`, `tasks.jsonl` and the referenced page-text files. Do not pass a private benchmark root. The loader runs with `public=True`, validates extracted-page hashes and containment, and does not read private gold. Missing optional core produces an explicit local-dependency error; nothing is fetched or installed.

Inspect a selected task before running it:

```sh
python3 -m finance_workbench --public-export /path/to/public-export --task-id selected_task --briefing
python3 -m finance_workbench --public-export /path/to/public-export --task-id selected_task --catalog
```

Create a durable source investigation:

```sh
python3 -m finance_workbench --public-export /path/to/public-export --task-id selected_task --journal investigations.sqlite --run-id investigation_001 --create --receipt investigation-1.json
```

`--public-export` and `--task-id` must appear together. They are mutually exclusive with `--evidence-pages`; the adapter derives the page registry from the selected task. Briefing/catalog modes do not open a journal. The durable wire protocol is the same stable-ID envelope used by base mode.

A source bundle owns its immutable assigned pages, question, answer schema and public source metadata. Its content identity participates in every journal resume. Changing selected page content, task/schema, publication metadata, runtime type or pinned implementation rejects resume. Source tools and workbench tools share one call/response budget and one event history.

## Persistence and limits

The local journal uses SQLite transactions with `synchronous=EXTRA`; it commits before returning a result. Recovery verifies run identity, request/retry binding, source context, deterministic response replay and checkpoint hashes. No journal/file path or runtime factory is a model-facing tool argument. Existing run IDs and receipt files are never overwritten.

Default core limits are 128 calls, 64 KiB per canonical request, 32 KiB per tool response, 1 MiB cumulative tool responses and 2 MiB of table/artifact state. Supervisors can configure supported limits through the Python API. Source bundles separately limit each extracted page to 2 MiB and assigned text to 64 MiB. Response-budget overflow closes the run and rolls back that operation's mutation.

Receipt/journal disk usage is not included in the table/artifact state cap. The deployment supervisor remains responsible for retention, backup, access control and process isolation. Local durability is not a device-loss backup. Hashes detect accidental drift; they are not signatures or protection against an attacker replacing the entire archive. Development journal formats/code changes are rejected, not automatically migrated.

## What this does not provide

- No model/provider execution, spend management, hosted service or UI deployment. A model-run harness must separately record model revision, prompts, context/retry policy, usage and costs.
- No original-page image viewing in this text adapter. Original-PDF hashes are public metadata; the text export does not rehash original PDFs.
- No automatic PDF table extraction, original spreadsheet ingestion or Excel recalculation, arbitrary code/SQL, dated market feeds, portfolio execution or trading.
- No verification of declared units, accounting scope, assumptions, source entailment or professional conclusions. A resolving citation does not prove support. Prior page inspection is not required by `finish`.
- No calibrated semantic or artifact grader. Numeric/replay tests do not certify a financial answer or measure model performance. Public-source mode is a separately versioned evaluation environment and should not be compared directly with older tool-environment scores.

## Verify the implementation

No paid services are needed:

```sh
PYTHONPATH=.:../../benchmark python3 -m unittest discover -s tests -v
```

The test fixtures are explicitly synthetic. Source integration tests use the actual local public loader against synthetic files. The portable suite includes the independently reproduced regression cases. They are implementation evidence, not expert certification or model scores.
