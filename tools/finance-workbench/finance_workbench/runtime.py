"""Bounded JSON workbench, with transactional in-memory state and tool receipts.

No filesystem/network/model operations are exposed. This is an API boundary,
not an operating-system sandbox. Callers supply only the assigned public page IDs.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
from copy import deepcopy
from dataclasses import asdict, dataclass

from .model import calculate_model, fields, label
from .numeric import WorkbenchError, name, source_id
from .tables import query_table, validate_table


def canonical(value):
    try:
        encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
        encoded.encode("utf-8")  # Reject escaped lone surrogates before mutation/receipts.
        return encoded
    except UnicodeError as exc:
        raise WorkbenchError("JSON strings must contain valid Unicode scalar values") from exc
    except (TypeError, ValueError, RecursionError) as exc:
        raise WorkbenchError("value must be finite JSON") from exc


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Limits:
    max_calls: int = 128
    max_request_bytes: int = 65536
    max_single_response_bytes: int = 32768
    max_response_bytes: int = 1048576
    max_workspace_bytes: int = 2097152

    def validate(self):
        for key, value in asdict(self).items():
            if type(value) is not int or value < 1:
                raise WorkbenchError(f"{key} must be a positive integer")
        if self.max_calls > 1000 or self.max_request_bytes > 1048576 or self.max_single_response_bytes < 256 or self.max_single_response_bytes > self.max_response_bytes or self.max_workspace_bytes > 16777216 or self.max_response_bytes > 16777216:
            raise WorkbenchError("limits exceed supported bounds")


class Workbench:
    VERSION = "professional-workbench/0.1.0-dev"

    def __init__(self, known_pages=(), *, limits=None):
        self.known_pages = frozenset(known_pages)
        for doc_id, page in self.known_pages:
            source_id(doc_id)
            if type(page) is not int or page < 1:
                raise WorkbenchError("known evidence pages must be positive integers")
        self.limits = limits or Limits()
        self.limits.validate()
        self.tables = {}
        self.artifacts = {}
        self.calls = 0
        self.response_bytes = 0
        self.closed = False
        self.events = []

    def _artifact(self, artifact_id, media_type, content, **metadata):
        name(artifact_id)
        if artifact_id in self.artifacts:
            raise WorkbenchError("artifact ID already exists; artifacts are immutable")
        if not isinstance(content, str) or len(content.encode("utf-8")) > 131072:
            raise WorkbenchError("artifact exceeds 128 KiB")
        item = {"artifact_id": artifact_id, "media_type": media_type, "content": content,
                "sha256": digest(content), "bytes": len(content.encode("utf-8")), **metadata}
        self.artifacts[artifact_id] = item
        return {k: v for k, v in item.items() if k != "content"}

    def _dispatch(self, tool, args):
        if tool == "calculate_model":
            return calculate_model(args, self.known_pages)
        if tool == "create_table":
            table = validate_table(args, self.known_pages)
            if table["table_id"] in self.tables:
                raise WorkbenchError("table ID already exists; tables are immutable")
            self.tables[table["table_id"]] = table
            return {"table_id": table["table_id"], "rows": len(table["rows"]), "sha256": digest(canonical(table)),
                    "provenance_status": "Agent-constructed; source support not verified."}
        if tool == "query_table":
            return query_table(args, self.tables)
        if tool == "write_artifact":
            fields(args, {"artifact_id", "format", "content"})
            if args["format"] == "json":
                content, media_type = canonical(args["content"]), "application/json"
            elif args["format"] == "markdown":
                content, media_type = label(args["content"], 131072), "text/markdown"
            else:
                raise WorkbenchError("artifact format must be json or markdown")
            return self._artifact(args["artifact_id"], media_type, content)
        if tool == "export_table_csv":
            fields(args, {"table_id", "artifact_id"})
            table_id = name(args["table_id"])
            if table_id not in self.tables:
                raise WorkbenchError("unknown table")
            table = self.tables[table_id]
            output, escaped = io.StringIO(newline=""), []
            writer = csv.writer(output, lineterminator="\n")
            writer.writerow(list(table["columns"]))
            for row_no, row in enumerate(table["rows"]):
                cells = []
                for col, cell in row.items():
                    text = cell["value"]
                    # CSV contains literal cells, not formula programs. Even negative
                    # decimals are prefixed to avoid spreadsheet auto-execution.
                    if text.lstrip().startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n")):
                        text = "'" + text
                        escaped.append({"row": row_no, "column": col})
                    cells.append(text)
                writer.writerow(cells)
            return self._artifact(args["artifact_id"], "text/csv", output.getvalue(), source_table_id=table_id,
                                  source_table_sha256=digest(canonical(table)), escaped_cells=escaped,
                                  note="Literal CSV; escape prefixes disclosed. Units and citations remain in the source table and workspace JSON.")
        if tool == "read_artifact":
            fields(args, {"artifact_id"}, {"offset", "max_chars"})
            artifact_id = name(args["artifact_id"])
            if artifact_id not in self.artifacts:
                raise WorkbenchError("unknown artifact")
            item = self.artifacts[artifact_id]
            offset, count = args.get("offset", 0), args.get("max_chars", 6000)
            if type(offset) is not int or not 0 <= offset <= len(item["content"]) or type(count) is not int or not 1 <= count <= 12000:
                raise WorkbenchError("invalid artifact offset or max_chars (1..12000)")
            end = min(offset + count, len(item["content"]))
            return {**{k: v for k, v in item.items() if k != "content"}, "content": item["content"][offset:end],
                    "offset": offset, "next_offset": end if end < len(item["content"]) else None}
        if tool == "list_workspace":
            fields(args, set())
            return {"tables": [{"table_id": k, "rows": len(v["rows"]), "sha256": digest(canonical(v))} for k, v in sorted(self.tables.items())],
                    "artifacts": [{k: v for k, v in item.items() if k != "content"} for _, item in sorted(self.artifacts.items())]}
        raise WorkbenchError("unknown workbench tool")

    def call(self, request):
        return self._call(request)

    def reject_transport(self, reason, received, *, close=False):
        """Supervisor-only transport rejection, recorded within shared budgets."""
        if reason not in {"invalid JSON transport", "oversized transport line; session closed"} or not isinstance(received, bytes) or type(close) is not bool:
            raise WorkbenchError("invalid transport rejection")
        return self._call(None, transport_failure={"reason": reason, "received_bytes": len(received),
                          "received_prefix_sha256": hashlib.sha256(received).hexdigest()}, close=close)

    def _call(self, request, *, transport_failure=None, close=False):
        if self.closed:
            raise WorkbenchError("workbench session closed")
        self.calls += 1
        before_tables, before_artifacts = deepcopy(self.tables), deepcopy(self.artifacts)
        request_record = None
        try:
            if transport_failure is not None:
                request_record = {"transport_failure": transport_failure}
                raise WorkbenchError(transport_failure["reason"])
            raw = canonical(request)
            if len(raw.encode("utf-8")) > self.limits.max_request_bytes:
                request_record = {"rejected_request_sha256": digest(raw), "bytes": len(raw.encode("utf-8"))}
                raise WorkbenchError("request byte limit exceeded")
            # Own all JSON values so callers cannot mutate stored receipts/state.
            request_record = json.loads(raw)
            fields(request_record, {"tool", "arguments"}, {"id"})
            if "id" in request_record and (not isinstance(request_record["id"], str) or len(request_record["id"]) > 128):
                raise WorkbenchError("request ID must be a string of at most 128 characters")
            if not isinstance(request_record["tool"], str) or not isinstance(request_record["arguments"], dict):
                raise WorkbenchError("tool must be a string and arguments an object")
            result = self._dispatch(request_record["tool"], request_record["arguments"])
            if len(canonical({"tables": self.tables, "artifacts": self.artifacts}).encode("utf-8")) > self.limits.max_workspace_bytes:
                raise WorkbenchError("workspace byte limit exceeded")
            response = {"ok": True, "result": result}
        except (WorkbenchError, TypeError, KeyError) as exc:
            self.tables, self.artifacts = before_tables, before_artifacts
            response = {"ok": False, "error": str(exc)[:500] if isinstance(exc, WorkbenchError) else "invalid argument shape or type"}
        if isinstance(request_record, dict) and isinstance(request_record.get("id"), str) and len(request_record["id"]) <= 128:
            response["id"] = request_record["id"]
        size = len(canonical(response).encode("utf-8"))
        if size > self.limits.max_single_response_bytes or self.response_bytes + size > self.limits.max_response_bytes - 128:
            self.tables, self.artifacts = before_tables, before_artifacts
            response = {"ok": False, "error": "response byte budget exhausted; mutation rolled back"}
            size = len(canonical(response).encode("utf-8"))
            self.closed = True
        self.response_bytes += size
        if close or self.calls >= self.limits.max_calls:
            self.closed = True
        event = {"sequence": self.calls, "request": request_record, "response": response,
                 "response_bytes": size, "cumulative_response_bytes": self.response_bytes}
        self.events.append(deepcopy(event))
        return deepcopy(response)

    def snapshot(self):
        """Supervisor-only export; contains no private key and calls no filesystem."""
        state = {"tables": self.tables, "artifacts": self.artifacts}
        return deepcopy({"tool_environment": self.VERSION, "is_model_evaluation": False,
                         "meaning": "Tool execution receipt only; a model-run harness must record model provenance separately.",
                         "limits": asdict(self.limits), "known_pages": sorted([list(x) for x in self.known_pages]),
                         "calls": self.calls, "closed": self.closed, "state": state,
                         "state_sha256": digest(canonical(state)), "events": self.events})
