# Finance Workbench Provider Integration

An optional, provider-independent Python integration for the Indian Finance Bench professional workbench. A model selects the source/workbench tools and their arguments through a non-streaming Chat Completions envelope. The driver journals requests, returned calls, usage and results around the existing durable tool session.

**Transport is injected by the supervisor.** This package includes no HTTP client, model SDK, credentials, provider endpoint, paid fallback, financial answer planner or semantic judge. The offline example and tests use scripted fixtures; they are not model runs or benchmark scores.

The source adapter currently supports **text-only public source exports**. Visual-only cases need a separately validated visual adapter. Successful `finish` means a structured submission with valid source locations and required artifacts; it does not mean the financial answer is correct.

## Install from this repository

Python 3.11+ and POSIX file locking are required. The reviewed tests ran on Python 3.12.8 and 3.14.6. The exact compatible package versions and journal format are recorded in [COMPATIBILITY.json](COMPATIBILITY.json).

From the repository root, build local wheels with an existing build environment containing `pip`, `setuptools>=68` and `wheel`:

```sh
python3 -m pip wheel --no-index --no-deps --no-build-isolation --wheel-dir ./dist/local-wheels ./benchmark ./tools/finance-workbench ./tools/finance-workbench-provider
python3 -m venv .venv-workbench
.venv-workbench/bin/python -m pip install --no-index --find-links ./dist/local-wheels 'ifb-workbench-provider[source]==0.1.0.dev0'
```

These commands use only local sources/wheels and do not contact a package registry. The `[source]` extra installs the pinned benchmark core used by `SourceBundle.from_public_export`. For a supervisor that constructs a validated `SourceBundle` directly, omit `[source]`; the base package depends only on the matching workbench. There is no console command that activates a provider.

An existing local development environment can instead install all three source directories with `pip install --no-index --no-deps --no-build-isolation ./benchmark ./tools/finance-workbench ./tools/finance-workbench-provider`. It must already contain the build tools above.

## Try the offline fixture

From the repository root, choose a new output directory:

```sh
.venv-workbench/bin/python tools/finance-workbench-provider/examples/offline_fixture.py --output /tmp/ifb-provider-fixture
```

The example refuses to overwrite an existing directory, uses synthetic source text and a scripted transport, saves both journals and receipts, and reopens them to verify completed-run recovery without another transport invocation. It blocks network access. Its purpose is to show protocol and persistence behavior, not an autonomous investigation or financial capability.

## Supply an authorized transport

The Python API below defines integration points. `transport` is an application-supplied callable; this example does not define or invoke any provider. Public source exports may contain multiple public tasks and permitted evidence; the source adapter scopes its tools to the selected task. Keep evaluator references outside model input.

```python
from finance_workbench.adapter import DurableSession
from finance_workbench.sources import SourceBundle, SourceWorkbench
from ifb_provider_driver import ChatDriver, DriverLimits

def investigate(public_export, task_id, tool_journal, driver_journal,
                run_id, model_id, transport, *, resume=False):
    bundle = SourceBundle.from_public_export(public_export, task_id)
    session = DurableSession(
        tool_journal, run_id, bundle.known_pages, resume=resume,
        runtime_factory=lambda known_pages, limits=None:
            SourceWorkbench(known_pages, limits=limits, bundle=bundle),
    )
    try:
        driver = ChatDriver(
            driver_journal, session, bundle,
            model=model_id, resume=resume, limits=DriverLimits(),
        )
        try:
            return driver.run(transport)
        finally:
            driver.close()
    finally:
        session.close()
```

`transport(request_dict)` must return bounded raw JSON response bytes. Its owner must enforce timeouts, download limits, credentials and an applicable billing cap, and disable automatic retries. Model-produced strings cannot select filesystem paths, transports, journals or budgets.

Provider requests expose the exact ten source/workbench tool schemas with `tool_choice: auto`. Returned names, arguments and order drive execution. The protocol follows vLLM's official [tool-calling documentation](https://docs.vllm.ai/en/latest/features/tool_calling/); actual support depends on the selected model, parser and chat template. No specific deployed provider/model combination has been validated by these offline tests.

## Recovery and limits

- Intent is durable before transport; raw response is durable before tools; a tool result commits in the workbench journal before driver acknowledgement.
- A saved response resumes without regeneration. A pending tool is replayed using the same internal request ID, so a committed result is not executed twice.
- An interrupted or failed generation with unknown outcome stops. The driver never silently retries it. Supervisor reconciliation is required; there is no retry override.
- Resume requires the same two journals, source snapshot, task, schemas, model identifier, limits and exact implementation. Keep both journals with their compatible code for archival replay. There is no migration into existing sessions.
- Defaults are 32 provider requests, 100,000 accumulated valid reported tokens, 8,192 requested completion tokens per call, 256 KiB request/response bounds and 16 tool calls per response. The workbench retains its own limits.
- **Reported tokens are not a billing cap.** Prompt tokens are unknown before dispatch, counters are provider-reported, and a provider can overrun requested limits. A future transport must independently enforce the authorized monetary budget. No paid call is authorized by installing this package.

See [CONTRACT.md](CONTRACT.md) for exact failure, batching and compatibility semantics. Checksums protect accidental integrity; they do not defend against an attacker replacing an entire archive. The supervisor owns the one-driver-file/one-tool-session pairing and trusted file paths.

## Test without a model

With the local `[source]` installation above:

```sh
.venv-workbench/bin/python -m unittest discover -s tools/finance-workbench-provider/tests -p 'test_*.py' -v
```

The package retains 26 author methods and 13 independent methods. They use real workbench journals and synthetic response bytes. Independent checks include 16 durable-save crash positions, actual process termination and reopening, SQLite failures, conflicting call IDs, source/schema/runtime binding and restart-preserved limits. Test subprocesses are local Python only. There is no financial evaluator in this package.

The runtime driver source is byte-identical to the independently reviewed freeze. Packaging adjusts only test import setup, adds metadata/documentation and provides a standalone synthetic example. Tests import installed packages instead of reaching into a developer workspace.
