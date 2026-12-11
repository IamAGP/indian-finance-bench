"""JSON-lines supervisor runner for workbench tools; not a model evaluator."""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

from .adapter import DurableSession, decode_json, read_registry
from .catalog import catalog
from .runtime import Workbench, WorkbenchError, canonical
from .sources import SourceBundle, SourceWorkbench, source_catalog


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inspect = parser.add_mutually_exclusive_group()
    inspect.add_argument("--catalog", action="store_true", help="Print tool schemas without opening a run")
    inspect.add_argument("--briefing", action="store_true", help="Print the selected public task and source context")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--evidence-pages", type=Path, help="Supervisor JSON array of [doc_id, physical_page] pairs")
    source.add_argument("--public-export", type=Path, help="Validated local public benchmark export (optional core dependency)")
    parser.add_argument("--task-id", help="Public task selected by the supervisor")
    parser.add_argument("--receipt", type=Path, help="Supervisor output path; must not exist")
    parser.add_argument("--journal", type=Path, help="Supervisor-owned local SQLite journal path")
    parser.add_argument("--run-id", help="Stable supervisor run identifier for persistent mode")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--create", action="store_true", help="Create a new run; refuse an existing run ID")
    mode.add_argument("--resume", action="store_true", help="Resume an existing compatible run")
    args = parser.parse_args()
    if bool(args.public_export) != bool(args.task_id):
        parser.error("--public-export and --task-id must be supplied together")
    if args.briefing and not args.public_export:
        parser.error("--briefing requires --public-export and --task-id")
    if args.catalog or args.briefing:
        if args.journal or args.run_id or args.create or args.resume or args.receipt:
            parser.error("--catalog/--briefing cannot be combined with run options")
    elif args.journal:
        if not args.run_id or not (args.create or args.resume) or not (args.evidence_pages or args.public_export):
            parser.error("persistent mode requires --run-id, source configuration and exactly one of --create/--resume")
    elif args.run_id or args.create or args.resume:
        parser.error("--run-id/--create/--resume require --journal")
    if args.receipt and (args.receipt.exists() or args.receipt.is_symlink()):
        parser.error("receipt already exists; refusing overwrite")
    bundle = None
    if args.public_export:
        try:
            bundle = SourceBundle.from_public_export(args.public_export, args.task_id)
        except ImportError as exc:
            raise WorkbenchError("source mode requires the compatible local india_finance_bench.core package; add the published benchmark's benchmark directory to PYTHONPATH. No dependency is installed automatically.") from exc
    if args.catalog:
        print(json.dumps(source_catalog() if bundle else catalog(), indent=2))
        return 0
    if args.briefing:
        print(json.dumps(bundle.briefing(), ensure_ascii=True, indent=2))
        return 0
    if bundle:
        known = sorted(bundle.known_pages)
        runtime_factory = lambda known_pages, limits=None: SourceWorkbench(known_pages, limits=limits, bundle=bundle)
    else:
        known = read_registry(args.evidence_pages) if args.evidence_pages else []
        runtime_factory = Workbench
    session = DurableSession(args.journal, args.run_id, known, resume=args.resume,
                             runtime_factory=runtime_factory) if args.journal else None
    runtime = None if session else runtime_factory(known)
    try:
        limits = session.limits if session else runtime.limits
        # Persistent envelopes add a bounded allowance; inner requests retain
        # exactly the original workbench request limit after canonicalization.
        transport_limit = limits.max_request_bytes + (256 if session else 0)
        while session or not runtime.closed:
            raw = sys.stdin.buffer.readline(transport_limit + 2)
            if not raw:
                break
            oversized = len(raw) > transport_limit + 1
            if session:
                response = session.process_line(raw, oversized=oversized)
            elif oversized:
                response = runtime.reject_transport("oversized transport line; session closed", raw, close=True)
            else:
                try:
                    request = decode_json(raw)
                except (UnicodeError, ValueError, RecursionError):
                    response = runtime.reject_transport("invalid JSON transport", raw)
                else:
                    response = runtime.call(request)
            print(canonical(response), flush=True)
            if oversized:
                break
        if args.receipt:
            # Exclusive creation also catches a race after the early check.
            with args.receipt.open("x", encoding="utf-8") as stream:
                snapshot = session.snapshot() if session else runtime.snapshot()
                stream.write(json.dumps(snapshot, ensure_ascii=True, indent=2) + "\n")
        return 0
    finally:
        if session:
            session.close()


def cli():
    """Console-script entry point with the same failure contract as -m mode."""
    try:
        return main()
    except (WorkbenchError, OSError, ValueError, sqlite3.Error) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(cli())
