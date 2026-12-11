# Provider driver contract — 0.1.0 candidate

## Boundaries

- Python API, POSIX filesystem locking, Python standard library plus the existing professional toolkit. The optional published `india_finance_bench.core` is needed only to load a public export. Author validation used the current local Python executable; other versions/platforms are not claimed as tested.
- Supervisor supplies the `SourceBundle`, `DurableSession`, model identifier, limits, two journal paths and callable transport. Model output cannot choose a file path, transport, provider, journal, runtime, source bundle or budget.
- `transport(request_dict) -> raw_json_bytes`. No provider client is included. The caller must enforce network timeout, response download size, credentials and billing policy, and disable automatic retries. In-process code is not an OS sandbox and cannot constrain a malicious supervisor transport.
- Requests contain `model`, `messages`, the exact `source_catalog()` schemas mapped to Chat Completions tools, `tool_choice: auto`, `stream: false`, and `max_tokens`. No hidden reasoning or extra model call is requested.
- Initial model context is the public briefing and one generic workflow instruction. There are no issuer-specific planners, expected values, page hints, grading imports or reference answers. The tested public loader refuses gold access, as demonstrated by the offline audit trap.

## Message and dispatch rules

- Require one assistant choice, text/null content, `stop` without calls or `tool_calls` with calls. Refusals, truncation, filtering, legacy/inconsistent envelopes, invalid JSON, duplicate object keys, nonfinite numbers, non-Unicode scalars and malformed calls are terminal protocol failures.
- Each call must have a unique nonempty ID within its response, `type: function`, string function name, and a JSON-object argument string. Validate the entire batch before dispatching any of it. A valid unknown tool or wrong argument type is passed unchanged to the runtime, which returns its own error. No silent argument repair occurs.
- Names, argument values and provider call order are preserved. The original argument string and complete bounded raw response remain in the journal. JSON parsing/canonicalization does not preserve insignificant whitespace in the runtime request.
- Calls execute sequentially in model order, including dependent calls in one response. Stable internal request IDs bind run, turn, call index, provider ID and parsed request. Reused provider IDs across turns get different internal IDs; duplicate IDs within one turn are rejected.
- Tool results return to the next request as `role: tool` with the original provider call ID. Assistant text alone is terminal **unfinished**, even if it looks like the right financial answer.
- A successful `finish` plus the runtime's reserved final artifact is the only completed status. This means shape/location-valid submission, **not a correctness grade**. Later calls from that same response are recorded as unexecuted. Budget-closed runtime sessions stop without a completion claim.
- Optional provider fields are retained as external run data in response bytes. They are not assumed to be validated reasoning, not parsed for tool calls, and not forwarded into later context. Requested model identity is pinned; raw provider-reported model metadata is evidence, not independently verified weights.

## Durability and restart

The driver journal is a separate SQLite database, rollback-journal mode with `synchronous=EXTRA`. A POSIX advisory lock prevents two driver instances from concurrently owning the same driver file. File paths are trusted supervisor inputs. The lock does not provide a sandbox or prevent privileged filesystem manipulation.

1. Persist the exact provider request and `awaiting_provider` status before invoking transport.
2. Persist bounded raw response bytes, their hash, valid reported usage, parsed calls and `received` status before dispatching a tool.
3. Persist `dispatching` with the exact tool envelope before invoking `DurableSession.process_line`.
4. Tool journal commits before responding. Persist its result and resulting head/call count afterwards.

Recovery behavior:

- `awaiting_provider` on restart means the generation outcome is unknown. Stop; **never automatically regenerate**, even if the process might have crashed just before network transmission. A timeout/transport exception also stops. Manual reconciliation belongs to a supervisor; this candidate offers no retry override.
- `received` resumes execution of recorded responses without a provider call.
- `dispatching` replays the identical internal ID/envelope. The core journal returns the previous result without mutation or extra call budget. This also works if `finish` committed before the driver crashed.
- Detect external tool-journal mutation. In the single-call crash window, validate the latest committed request ID and preceding head using the explicitly pinned `workbench-journal/3` read schema. The adapter never edits that journal directly. This is a deliberate compatibility dependency; a new journal format must be reviewed separately.
- Pin source snapshot, runtime type/version/implementation, source adapter hash, exact schemas, briefing, driver code hash, requested model and limits. Changed configuration or accidental journal checksum mismatch fails closed. Checksums are not a defense against an attacker replacing the whole archive.
- The driver file stores whole bounded state on each commit, not a second tool event engine. There is no migration/backfill into existing runs. Keep both journals and frozen code together for archival replay. Existing benchmark/archive data stays untouched.

## Limits and honest accounting

Defaults: 32 provider requests, 100,000 accumulated valid reported tokens, 8,192 maximum completion tokens per request, 262,144 encoded request bytes, 262,144 raw response bytes and 16 calls per response. Upper configuration ceilings bound stored state. The toolkit retains its own unchanged tool/request/response/workspace limits.

Provider request and context-byte limits are checked before transport. The next `max_tokens` is limited by remaining reported-token allowance. Require nonnegative integer `prompt_tokens`, `completion_tokens`, and `total_tokens` with a consistent sum. Valid usage is counted even when the assistant message is malformed. Over-limit reported usage stops before dispatch. Unknown/malformed usage remains unknown in the raw receipt and stops the run; it is not inferred as zero cost.

The token allowance is an observed-use stop threshold, **not a guaranteed billing cap**. Prompt tokens are not known in advance, provider counters are externally reported, and a provider can exceed requested output limits. Request-byte counts are not tokenizer counts. Oversized responses retain hash and size without the entire body; the transport must prevent unbounded download/allocation. Billing authorization, currency limits and enforcement belong to a separately authorized supervisor transport.

## Author verification

26 test methods cover real current-core source loading, exact schema exposure, source reads/calculations/artifacts/nullable-unit finish, plain-text noncompletion, deliberately wrong but shape-valid answers, unknown tools, malformed batches, duplicate IDs and JSON keys, nested Unicode, observed usage on malformed messages, response/request/token limits, runtime closure, stale configuration, source/schema binding, checksum damage, concurrent owners and external journal mutation.

Crash probes cover unknown generation outcome, recorded response before dispatch, tool commit before driver acknowledgement, and successful finish commit before acknowledgement. The preserved offline replay produces identical events and final state through the current source-enabled CLI, with audit hooks denying network, subprocess and private-reference reads. These checks exercise protocol behavior; no actual model quality, provider billing, production network reliability or financial semantic accuracy was tested.
