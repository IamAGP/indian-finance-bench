"""Bounded JSON tools. This is an API boundary, not an operating-system sandbox."""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from decimal import Decimal, DecimalException, localcontext
from pathlib import Path
from typing import Any

from .core import BenchError, Dataset, dumps, identifier, read_json, write_json, write_jsonl
from .grading import answer_errors
from .identity import receipt_identity

MAX_REQUEST_BYTES = 65536


class Calculator:
    """Small AST interpreter; never calls eval, exec, user functions or attributes."""
    MAX_ABS = Decimal("1e100")

    def calculate(self, expression: str) -> dict:
        if not isinstance(expression, str) or not expression.strip() or len(expression) > 256:
            raise BenchError("expression must contain 1..256 characters")
        try:
            tree = ast.parse(expression.strip(), mode="eval")
        except (SyntaxError, ValueError, RecursionError) as exc:
            raise BenchError("invalid arithmetic syntax") from exc
        if sum(1 for _ in ast.walk(tree)) > 64:
            raise BenchError("arithmetic expression exceeds 64 AST nodes")
        self.expression = expression.strip()
        try:
            with localcontext() as context:
                context.prec = 50
                result = self._visit(tree.body, 0)
        except (DecimalException, OverflowError, ZeroDivisionError) as exc:
            raise BenchError("arithmetic result is undefined or out of bounds") from exc
        value = int(result) if result == result.to_integral_value() else float(result)
        return {"value": value, "decimal": str(result), "precision_digits": 50}

    def _bounded(self, number: Decimal) -> Decimal:
        if not number.is_finite() or abs(number) > self.MAX_ABS:
            raise BenchError("arithmetic magnitude must be finite and <= 1e100")
        return number

    def _visit(self, node: ast.AST, depth: int) -> Decimal:
        if depth > 12:
            raise BenchError("arithmetic nesting exceeds 12")
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            literal = ast.get_source_segment(self.expression, node)
            if literal is None or not re.fullmatch(r"(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", literal):
                raise BenchError("only decimal numeric literals are supported")
            return self._bounded(Decimal(literal))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            operand = self._visit(node.operand, depth + 1)
            return operand if isinstance(node.op, ast.UAdd) else -operand
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow)):
            left, right = self._visit(node.left, depth + 1), self._visit(node.right, depth + 1)
            if isinstance(node.op, ast.Add):
                result = left + right
            elif isinstance(node.op, ast.Sub):
                result = left - right
            elif isinstance(node.op, ast.Mult):
                result = left * right
            elif isinstance(node.op, ast.Div):
                result = left / right
            elif isinstance(node.op, ast.Mod):
                result = left % right
            else:
                if right != right.to_integral_value() or abs(right) > 12:
                    raise BenchError("power exponent must be an integer in -12..12")
                result = left ** int(right)
            return self._bounded(result)
        raise BenchError("only numeric literals, parentheses and + - * / % ** are allowed")


@dataclass(frozen=True)
class Limits:
    max_calls: int = 32
    max_response_bytes: int = 100000
    max_single_response_bytes: int = 20000

    def validate(self) -> None:
        if type(self.max_calls) is not int or not 1 <= self.max_calls <= 1000:
            raise BenchError("max_calls must be an integer in 1..1000")
        if type(self.max_response_bytes) is not int or not 1024 <= self.max_response_bytes <= 10000000:
            raise BenchError("max_response_bytes must be an integer in 1024..10000000")
        if type(self.max_single_response_bytes) is not int or not 512 <= self.max_single_response_bytes <= self.max_response_bytes:
            raise BenchError("invalid per-response byte limit")


class ToolRuntime:
    def __init__(self, exported: Dataset, task_id: str, *, limits: Limits | None = None):
        if not exported.public or not exported.report.valid:
            raise BenchError("tools require a validated exported dataset (no private dataset access)")
        if task_id not in exported.tasks:
            raise BenchError(f"unknown task_id: {task_id}")
        self.data = exported
        self.task = exported.tasks[task_id]
        self.limits = limits or Limits()
        self.limits.validate()
        self.calls = 0
        self.response_bytes = 0
        self.finished = False
        self.exhausted = False
        self.submission = None
        self.events: list[dict] = []

    def _arguments(self, arguments: Any, allowed: set[str], required: set[str]) -> dict:
        if not isinstance(arguments, dict) or not required <= set(arguments) or not set(arguments) <= allowed:
            raise BenchError(f"arguments must have required {sorted(required)}, optional {sorted(allowed - required)}")
        return arguments

    def call(self, request: Any, *, decode_error: str | None = None) -> dict:
        if self.exhausted:
            raise BenchError("tool budget exhausted; session closed")
        self.calls += 1
        response: dict[str, Any]
        try:
            if self.calls > self.limits.max_calls or self.exhausted:
                raise BenchError("tool budget exhausted")
            if decode_error is not None:
                raise BenchError(decode_error[:500])
            if self.finished:
                raise BenchError("task is already finished")
            if not isinstance(request, dict) or not {"tool", "arguments"} <= set(request) or not set(request) <= {"id", "tool", "arguments"}:
                raise BenchError("request must contain tool, arguments and optional id")
            if len(dumps(request).encode("utf-8")) > MAX_REQUEST_BYTES:
                raise BenchError("request exceeds 64 KiB")
            if "id" in request and (not isinstance(request["id"], (str, int)) or isinstance(request["id"], bool)):
                raise BenchError("request id must be string or integer")
            if "id" in request and len(str(request["id"])) > 128:
                raise BenchError("request id exceeds 128 characters")
            name, args = request["tool"], request["arguments"]
            if name == "search_sources":
                args = self._arguments(args, {"query", "doc_ids", "limit"}, {"query"})
                result = self.search_sources(**args)
            elif name == "read_document":
                args = self._arguments(args, {"doc_id", "page", "offset", "max_chars"}, {"doc_id", "page"})
                result = self.read_document(**args)
            elif name == "calculate":
                args = self._arguments(args, {"expression"}, {"expression"})
                result = Calculator().calculate(**args)
            elif name == "finish":
                args = self._arguments(args, {"answers"}, {"answers"})
                result = self.finish(**args)
            else:
                raise BenchError("unknown tool")
            response = {"ok": True, "result": result}
        except BenchError as exc:
            response = {"ok": False, "error": str(exc)}
        if isinstance(request, dict) and isinstance(request.get("id"), (str, int)) and not isinstance(request.get("id"), bool) and len(str(request["id"])) <= 128:
            response["id"] = request["id"]
        size = len(dumps(response).encode("utf-8"))
        # Reserve enough space for one terminal budget-error response.
        if size > self.limits.max_single_response_bytes or self.response_bytes + size > self.limits.max_response_bytes - 128:
            self.exhausted = True
            # A finish oversized by identifiers/answers cannot count as accepted.
            self.finished, self.submission = False, None
            response = {"ok": False, "error": "response byte budget exhausted"}
            size = len(dumps(response).encode("utf-8"))
        self.response_bytes += size
        if self.calls >= self.limits.max_calls:
            self.exhausted = True
        event = {"sequence": self.calls, "task_id": self.task["task_id"], "request": request,
                 "response": response, "response_bytes": size, "cumulative_response_bytes": self.response_bytes}
        self.events.append(event)
        return response

    def search_sources(self, query: str, doc_ids: list[str] | None = None, limit: int = 5) -> dict:
        if not isinstance(query, str) or not query.strip() or len(query) > 256:
            raise BenchError("query must contain 1..256 characters")
        if type(limit) is not int or not 1 <= limit <= 10:
            raise BenchError("limit must be an integer in 1..10")
        ids = self.task["source_ids"] if doc_ids is None else doc_ids
        if not isinstance(ids, list) or not ids or len(ids) > 100 or not all(identifier(x) for x in ids) or len(ids) != len(set(ids)):
            raise BenchError("doc_ids must be 1..100 unique document IDs")
        if not set(ids) <= set(self.task["source_ids"]):
            raise BenchError("document outside task source scope")
        tokens = sorted(set(re.findall(r"\w+", query.casefold())))
        if not tokens:
            raise BenchError("query requires at least one word or number")
        hits = []
        for (doc_id, page), item in self.data.pages.items():
            if doc_id not in ids:
                continue
            folded = item["text"].casefold()
            if not all(token in folded for token in tokens):
                continue
            score = sum(folded.count(token) for token in tokens)
            start = max(0, min(folded.index(token) for token in tokens) - 100)
            hits.append({"doc_id": doc_id, "page": page, "score": score,
                         "snippet": item["text"][start:start + 900]})
        hits.sort(key=lambda hit: (-hit["score"], hit["doc_id"], hit["page"]))
        return {"query": query, "total_hits": len(hits), "hits": hits[:limit],
                "method": "case-insensitive AND substring search; occurrence-count ranking"}

    def read_document(self, doc_id: str, page: int, offset: int = 0, max_chars: int = 6000) -> dict:
        if not identifier(doc_id) or doc_id not in self.task["source_ids"]:
            raise BenchError("document outside task source scope")
        if type(page) is not int or page <= 0:
            raise BenchError("page must be a positive integer")
        item = self.data.pages.get((doc_id, page))
        if item is None:
            raise BenchError("physical page not found")
        if type(offset) is not int or not 0 <= offset <= len(item["text"]):
            raise BenchError("offset must be a character position inside the page text")
        if type(max_chars) is not int or not 1 <= max_chars <= 12000:
            raise BenchError("max_chars must be an integer in 1..12000")
        # Bound UTF-8 bytes, not codepoints: Indic text can consume several bytes each.
        encoded = item["text"][offset:offset + max_chars].encode("utf-8")
        text = encoded[:12000].decode("utf-8", errors="ignore")
        next_offset = offset + len(text)
        truncated = next_offset < len(item["text"])
        return {"doc_id": doc_id, "page": page, "text": text,
                "offset": offset, "next_offset": next_offset if truncated else None,
                "truncated": truncated, "full_text_chars": len(item["text"]),
                **({"printed_page": item["printed_page"]} if "printed_page" in item else {})}

    def finish(self, answers: Any) -> dict:
        schemas = {item["field"]: item for item in self.task["answer_schema"]}
        if not isinstance(answers, dict) or set(answers) != set(schemas):
            raise BenchError("finish answers must match all task answer_schema fields exactly")
        for name, schema in schemas.items():
            errors = answer_errors(answers[name], schema, self.data, self.task)
            if errors:
                raise BenchError(f"{name}: " + "; ".join(errors))
        self.submission = {"task_id": self.task["task_id"], "answers": answers}
        self.finished = True
        return {"accepted": True, "submission": self.submission,
                "meaning": "Schema accepted only; correctness is graded separately."}


def replay(exported: Dataset, trace_path: Path, output: Path, *, limits: Limits | None = None) -> dict:
    if trace_path.stat().st_size > 1024 * 1024:
        raise BenchError("replay trace exceeds 1 MiB")
    trace = read_json(trace_path)
    if not isinstance(trace, dict) or set(trace) != {"task_id", "calls"} or not isinstance(trace["calls"], list):
        raise BenchError("trace must contain exactly task_id and calls array")
    if not identifier(trace["task_id"]):
        raise BenchError("invalid trace task_id")
    runtime = ToolRuntime(exported, trace["task_id"], limits=limits)
    if len(trace["calls"]) > runtime.limits.max_calls:
        raise BenchError("trace exceeds tool call budget")
    for request in trace["calls"]:
        if len(dumps(request).encode("utf-8")) > MAX_REQUEST_BYTES:
            raise BenchError("replay request exceeds 64 KiB")
        runtime.call(request)
        if runtime.exhausted:
            break
    event_path = output.with_suffix(".events.jsonl")
    submission_path = output.with_suffix(".submission.jsonl")
    write_jsonl(event_path, runtime.events)
    write_jsonl(submission_path, [runtime.submission] if runtime.submission else [])
    result = {"schema_version": "0.1", "run_kind": "harness_replay", "is_model_evaluation": False,
              **receipt_identity(exported),
              "task_id": trace["task_id"], "completed": runtime.finished,
              "successful": runtime.finished and all(event["response"]["ok"] for event in runtime.events),
              "calls": runtime.calls, "response_bytes": runtime.response_bytes,
              "budget_exhausted": runtime.exhausted, "events_path": str(event_path),
              "submission_path": str(submission_path),
              "warning": "Recorded tool replay tests the harness; it measures no model performance."}
    write_json(output, result)
    return result
