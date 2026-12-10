"""Command line entry point. Invoke from benchmark/ or install the local package."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import BenchError, Dataset, dumps, strict_json, write_json
from .export import export_agent
from .grading import Grader
from .runtime import Limits, MAX_REQUEST_BYTES, ToolRuntime, replay


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description="Offline Indian Finance Bench development pilot")
    cli.add_argument("--root", type=Path, default=Path.cwd(), help="private benchmark root (default: current directory)")
    sub = cli.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate", help="validate files, schema, source hashes and evidence locations")
    validate.add_argument("--output", type=Path, help="JSON validation report; default ROOT/logs/validation.json")
    sub.add_parser("list", help="list development tasks")
    show = sub.add_parser("show", help="show one public task (never gold)")
    show.add_argument("task_id")
    grade = sub.add_parser("grade", help="grade submission JSONL against local gold")
    grade.add_argument("submission", type=Path)
    grade.add_argument("--output", required=True, type=Path)
    grade.add_argument("--task", action="append", help="explicit task subset; repeat for multiple tasks")
    export = sub.add_parser("export-agent", help="write a new allowlisted local agent export")
    export.add_argument("destination", type=Path)
    visual_export = sub.add_parser("export-visual", help="export complete original filings as page images")
    visual_export.add_argument("destination", type=Path)
    visual_export.add_argument("--task", help="limit the image bundle to one task")
    visual_tools = sub.add_parser("visual-tools", help="serve an image-only research task over JSONL")
    visual_tools.add_argument("--export", required=True, type=Path, dest="export_path")
    visual_tools.add_argument("--task", required=True)
    for name in ("tools", "replay"):
        command = sub.add_parser(name, help="bounded JSONL tools" if name == "tools" else "recorded-call harness test (no model)")
        command.add_argument("--export", required=True, type=Path, dest="export_path")
        command.add_argument("--max-calls", type=int, default=32)
        command.add_argument("--max-response-bytes", type=int, default=100000)
        if name == "tools":
            command.add_argument("--task", required=True)
            command.add_argument("--log", type=Path, default=Path("logs/tool-events.jsonl"))
        else:
            command.add_argument("trace", type=Path)
            command.add_argument("--output", required=True, type=Path)
    return cli


def serve(runtime: ToolRuntime, log_path: Path) -> int:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    # Append preserves earlier sessions; each event carries task_id and a session identifier.
    from uuid import uuid4
    session_id = str(uuid4())
    with log_path.open("a", encoding="utf-8") as log:
        while not runtime.exhausted and not runtime.finished:
            line = sys.stdin.buffer.readline(MAX_REQUEST_BYTES + 1)
            if not line:
                break
            try:
                if len(line) > MAX_REQUEST_BYTES:
                    raise BenchError("request exceeds 64 KiB; session closed")
                request = strict_json(line.decode("utf-8"))
            except (BenchError, UnicodeError) as exc:
                # Invalid JSON consumes one call and produces a durable event too.
                response = runtime.call(None, decode_error=str(exc))
                if len(line) > MAX_REQUEST_BYTES:
                    runtime.exhausted = True
            else:
                response = runtime.call(request)
            log.write(dumps({"session_id": session_id, **runtime.events[-1]}) + "\n")
            log.flush()
            sys.stdout.write(dumps(response) + "\n")
            sys.stdout.flush()
    return 0 if runtime.finished else 2


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "visual-tools":
            from .visual import VisualSession
            session = VisualSession(args.export_path, args.task)
            print(dumps(session.briefing()), flush=True)
            while not session.finished and session.calls < session.max_calls:
                line = sys.stdin.buffer.readline(MAX_REQUEST_BYTES + 1)
                if not line:
                    break
                if len(line) > MAX_REQUEST_BYTES:
                    raise BenchError("request exceeds 64 KiB")
                try:
                    request = strict_json(line.decode("utf-8"))
                except (BenchError, UnicodeError):
                    request = None
                print(dumps(session.call(request)), flush=True)
            return 0 if session.finished else 2
        if args.command == "validate":
            dataset = Dataset.inspect(args.root)
            result = dataset.report.as_dict()
            write_json(args.output or args.root / "logs/validation.json", result)
            print(dumps(result, pretty=True))
            return 0 if result["valid"] else 2
        if args.command in ("tools", "replay"):
            dataset = Dataset.load(args.export_path, public=True)
            limits = Limits(max_calls=args.max_calls, max_response_bytes=args.max_response_bytes,
                            max_single_response_bytes=min(20000, args.max_response_bytes))
            limits.validate()
            if args.command == "tools":
                return serve(ToolRuntime(dataset, args.task, limits=limits), args.log)
            result = replay(dataset, args.trace, args.output, limits=limits)
            print(dumps(result, pretty=True))
            return 0 if result["successful"] else 2
        dataset = Dataset.load(args.root)
        if args.command == "list":
            result = [{"task_id": task["task_id"], "issuer": task["issuer"], "family": task["family"],
                       "status": task["status"]} for task in dataset.tasks.values()]
        elif args.command == "show":
            from .core import PUBLIC_TASK_FIELDS
            if args.task_id not in dataset.tasks:
                raise BenchError(f"unknown task_id: {args.task_id}")
            result = {key: dataset.tasks[args.task_id][key] for key in PUBLIC_TASK_FIELDS}
        elif args.command == "export-visual":
            from .visual import export_visual
            result = export_visual(dataset, args.destination, args.task)
        elif args.command == "export-agent":
            result = export_agent(dataset, args.destination)
        else:
            result = Grader(dataset).grade_file(args.submission, args.task)
            write_json(args.output, result)
        print(dumps(result, pretty=True))
        # A valid but incorrect answer is a successful grading operation.
        return 2 if args.command == "grade" and not result["valid_submission"] else 0
    except (BenchError, OSError) as exc:
        result = {"error": str(exc)}
        if args.command in ("grade", "replay") and getattr(args, "output", None):
            try:
                write_json(args.output, result)
            except OSError:
                pass
        print(dumps(result), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
