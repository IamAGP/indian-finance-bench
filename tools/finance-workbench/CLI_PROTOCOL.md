# Durable workbench JSONL protocol

This is a local supervisor adapter, not a model provider, a hosted deployment or a benchmark score. It exposes the same seven workbench tools. Journal paths, run IDs and source registries are supervisor configuration; a model cannot select a filesystem path or runtime class through tool arguments.

## Existing in-memory mode

Run from the `toolkit` directory:

```sh
python3 -m finance_workbench --evidence-pages pages.json --receipt local-receipt.json
```

Each UTF-8 input line remains a direct tool request, for example:

```json
{"tool":"write_artifact","arguments":{"artifact_id":"memo","format":"markdown","content":"A cited investigation memo"}}
```

One ordinary workbench response is printed per attempted line. Omitting `--evidence-pages` provides an empty registry. `--catalog` prints the unchanged seven tool schemas without opening a journal. This mode does not survive process termination; the optional receipt is written on normal completion.

## Persistent mode

Creation and restart must be explicit:

```sh
python3 -m finance_workbench --journal runs.sqlite --run-id investigation_001 --create --evidence-pages pages.json --receipt first-session.json
python3 -m finance_workbench --journal runs.sqlite --run-id investigation_001 --resume --evidence-pages pages.json --receipt resumed-session.json
```

Persistent mode requires `--journal`, `--run-id`, source configuration, and exactly one of `--create` or `--resume`. Source configuration is either `--evidence-pages` or the paired `--public-export` and `--task-id` options. Creating an existing run fails; resuming a missing database or run fails. Multiple run IDs can occupy one supervisor-owned database. Existing database/run contents are never replaced.

The registry is a JSON array of distinct `[doc_id, physical_page]` pairs, with positive integer pages. Document IDs use the public source-ID syntax; they are not formula variable names. The registry is capped at 1 MiB. Reordering identical entries is harmless; adding/removing/changing a document/page during resume is rejected. Registry membership alone does **not** prove original PDF/text bytes are unchanged. A composed source runtime must additionally bind content hashes through its context identity.

Persistent input is an exact two-field JSON envelope:

```json
{"request_id":"call_001","request":{"tool":"write_artifact","arguments":{"artifact_id":"memo","format":"markdown","content":"A cited investigation memo"}}}
```

Persistent output wraps the committed workbench response:

```json
{"request_id":"call_001","response":{"ok":true,"result":{"artifact_id":"memo","media_type":"text/markdown","sha256":"45caed56f67476518050f684916f61ae447b6c8b0bbf49ae55f11c6c6db74f6e","bytes":26}}}
```

The result above hashes the exact UTF-8 memo text in the preceding request.

- `request_id` is supplied by the harness, matches `[A-Za-z][A-Za-z0-9_]{0,63}`, and must not start with reserved prefix `transport_`.
- Preserve the same ID for retries of the same request. Same ID plus identical canonical request returns its saved response without another call, mutation or charge against the tool budget. Object-key ordering and JSON whitespace are normalized.
- Same ID plus different arguments fails with exit status 2 and no response acknowledgment for that request. Different IDs are separate calls even when arguments are identical.
- The inner optional `id` field belongs to the ordinary tool request/response. It does not replace the outer stable retry ID.
- A saved retry remains available after the run's call/response budget is exhausted. A new request to a closed run fails without appending a call beyond that budget.
- Output is printed only after the SQLite transaction commits. If a write fails, no response is printed for that request; restart can safely retry its stable ID.

## Malformed transport and budgets

UTF-8 decoding failures, malformed JSON, duplicate object keys, nonfinite JSON constants, missing/extra envelope fields and invalid/reserved request IDs become committed transport rejections. Such errors count as calls. The adapter assigns a reserved ID derived from the received bytes; an exact repeated malformed line replays its saved rejection without another call. This is an intentional retry policy, not a claim that the malformed line supplied a valid harness ID.

The persistent wire envelope permits `max_request_bytes + 256` bytes plus a line terminator. The inner canonical request still obeys the original workbench request limit. An oversized line is read only to a bounded prefix, rejected durably, and the session closes without draining an unbounded stream. Its reserved retry ID hashes that prefix, not unseen trailing bytes. Replaying the same prefix returns the same terminal rejection.

The persisted event includes the rejection reason, received-prefix byte count and hash. The supervisor journal retains the bounded prefix for exact replay, encoded as hexadecimal. It is local run data and may contain user input; it is not a public publication artifact.

Tool response-byte limits cover the workbench response. The small outer transport wrapper is not part of that tool-byte counter. Journal and receipt disk usage are not part of the table/artifact workspace-byte limit. A deployment still needs an explicit retention/storage policy.

## Receipt and failure behavior

`--receipt` is optional and must name a nonexistent path. Existing files, including symlinks, are rejected before run creation/processing; exclusive file creation also prevents overwrite races. An export failure does not erase already committed database calls. Retrying with a new receipt path can export the saved state.

A normal EOF writes the requested snapshot and exits 0. Tool-level errors are ordinary committed JSON responses and do not by themselves make the process exit nonzero. Protocol identity mismatch, changed implementation, changed source registry, divergent retry, new calls after closure, filesystem failures and SQLite failures exit 2 with a diagnostic on stderr. Earlier acknowledged calls remain committed. A receipt is not promised on an abnormal exit; the database remains authoritative.

The database pins the implementation digest, journal format, runtime type, runtime version, evidence registry and declared runtime context. A changed implementation fails closed rather than silently migrating old runs. Use the original code to resume a historical run, or start a new run. SQLite `synchronous=EXTRA` and transaction-before-ack protect local committed writes; they are not a device-loss backup or protection against a malicious replacement of the complete archive.

## Supervisor factory for a separate source track

The Python adapter also accepts a supervisor-owned runtime factory:

```python
journal = Journal(path, runtime_factory=lambda known_pages, limits:
    SourceWorkbench(known_pages, limits=limits, bundle=immutable_public_bundle))
```

`DurableSession(..., runtime_factory=...)` forwards the same factory. The returned instance must subclass `Workbench`. The factory is never a model argument or an import path read from JSON. Default `Workbench` has an empty context identity. A source-aware runtime supplies `context_identity()` returning a JSON object, for example source/task snapshot and source-adapter implementation hashes. The journal binds that identity, the runtime class and its `VERSION`; it compares them before replay and rejects changed context/factories.

The factory must describe every external input influencing execution in that identity and keep the bundle immutable. The journal cannot infer omitted dependencies. The source-aware runtime must keep mutable state in the shared tables/artifacts/counters/closed checkpoint, or separately extend the checkpoint contract. Its own model adapter still needs to record model revision, prompts, retries, context policy, runtime and usage. This CLI makes no model calls.

Source composition is a separate versioned benchmark track. The CLI now supports `--public-export PATH --task-id ID`, mutually exclusive with `--evidence-pages`. It loads the actual optional local public benchmark core, creates an immutable source bundle, derives its page registry and injects the source-workbench factory. Missing core is an explicit error; no installation or network call is attempted.

`--briefing` with the paired source options prints the selected public task and source context without opening a journal. `--catalog` in that source context prints ten tools; ordinary catalog mode still prints seven. Neither inspection option can be mixed with run/journal/receipt options. Source-mode in-memory input remains direct requests, while persistent source mode uses the same stable-ID envelopes described above.

The CLI validates extracted-page hashes and binds source metadata/content to resume. It does not supply original-page images, run a model or grade professional conclusions. This local integration does not assert that a hosted composite product has been deployed.
