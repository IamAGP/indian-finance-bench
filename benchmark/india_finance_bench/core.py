"""Strict data loading, validation and filesystem boundaries (no network access)."""
from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "0.1"
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")
SHA = re.compile(r"[0-9a-f]{64}\Z")
MAX_FILE_BYTES = 128 * 1024 * 1024
MAX_LINE_BYTES = 2 * 1024 * 1024
TASK_FIELDS = {"task_id", "family", "issuer", "question", "split", "track", "source_ids", "answer_schema", "status", "group_id", "notes"}
PUBLIC_TASK_FIELDS = TASK_FIELDS - {"notes", "status"}
SOURCE_FIELDS = {"doc_id", "issuer", "title", "url", "retrieved_at", "sha256", "pages_sha256", "original_path", "pages_path", "page_count", "publication_date", "publication_date_evidence", "period", "document_type", "rights_status", "redistribution_allowed", "terms_url", "notes"}
SOURCE_OPTIONAL_FIELDS = {"discovery_url", "discovery_snapshot_path", "terms_snapshot_path", "extraction", "rights_notes", "event_date", "extraction_policy", "extraction_history"}
PUBLIC_SOURCE_FIELDS = SOURCE_FIELDS - {"original_path", "notes", "publication_date_evidence"}
PUBLIC_SOURCE_OPTIONAL_FIELDS = {"discovery_url", "extraction", "rights_notes", "event_date", "extraction_policy"}
SCHEMA_FIELDS = {"field", "kind", "unit", "description"}
CHECK_FIELDS = {"field", "kind", "expected", "unit", "abs_tol", "weight", "required", "evidence", "evidence_policy"}
CHECK_OPTIONAL_FIELDS = {"evidence_sets", "accepted_strings", "integer_required"}
GOLD_FIELDS = {"task_id", "checks", "derivation", "author", "review_status", "review_notes"}


class BenchError(ValueError):
    """Expected validation or user-input error."""


def _pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in items:
        if key in result:
            raise BenchError(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _constant(value: str) -> None:
    raise BenchError(f"non-finite JSON constant: {value}")


def _float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise BenchError(f"non-finite JSON number: {value}")
    return number


def strict_json(text: str) -> Any:
    try:
        return json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant, parse_float=_float)
    except (json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise BenchError(f"invalid JSON: {exc}") from exc


def dumps(value: Any, *, pretty: bool = False) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      indent=2 if pretty else None)


def finite(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def identifier(value: Any) -> bool:
    return isinstance(value, str) and ID.fullmatch(value) is not None


def safe_path(root: Path, relative: Any) -> Path:
    if not isinstance(relative, str) or not relative or "\\" in relative:
        raise BenchError("path must be a nonempty relative POSIX path")
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts:
        raise BenchError(f"unsafe relative path: {relative!r}")
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise BenchError(f"path escapes dataset root: {relative!r}")
    return resolved


def read_text(path: Path) -> str:
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            raise BenchError(f"file exceeds {MAX_FILE_BYTES} bytes: {path}")
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise BenchError(f"cannot read {path}: {exc}") from exc


def read_json(path: Path) -> Any:
    return strict_json(read_text(path))


def read_jsonl(path: Path) -> list[Any]:
    rows = []
    # JSONL records use physical LF boundaries. Unicode separators such as
    # U+2028/U+2029 are valid string content, not additional record boundaries.
    # read_text already normalizes CRLF through Python's universal-newline IO.
    for number, line in enumerate(read_text(path).split("\n"), 1):
        if not line.strip():
            continue
        if len(line.encode("utf-8")) > MAX_LINE_BYTES:
            raise BenchError(f"{path}:{number}: line too large")
        try:
            rows.append(strict_json(line))
        except BenchError as exc:
            raise BenchError(f"{path}:{number}: {exc}") from exc
    return rows


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise BenchError(f"cannot hash {path}: {exc}") from exc
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dumps(value, pretty=True) + "\n", encoding="utf-8")


def write_jsonl(path: Path, values: list[Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(dumps(value) + "\n" for value in values), encoding="utf-8")


@dataclass
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        return not self.errors

    def as_dict(self) -> dict[str, Any]:
        return {"schema_version": SCHEMA_VERSION, "valid": self.valid,
                "errors": self.errors, "warnings": self.warnings, "counts": self.counts}


class Validator:
    def __init__(self, report: ValidationReport):
        self.report = report

    def require(self, condition: bool, where: str, message: str) -> bool:
        if not condition:
            self.report.errors.append(f"{where}: {message}")
        return condition

    def object(self, value: Any, fields: set[str], where: str, optional: set[str] | None = None) -> bool:
        if not self.require(isinstance(value, dict), where, "expected object"):
            return False
        self.require(not (set(value) - fields), where, f"unexpected fields: {sorted(set(value) - fields)}")
        self.require(not (fields - (optional or set()) - set(value)), where,
                     f"missing fields: {sorted(fields - (optional or set()) - set(value))}")
        return True

    def text(self, value: Any, where: str, *, nullable: bool = False, empty: bool = False) -> None:
        self.require((nullable and value is None) or
                     (isinstance(value, str) and (empty or bool(value.strip()))), where, "expected string")

    def timestamp(self, value: Any, where: str) -> None:
        valid = False
        if isinstance(value, str):
            try:
                stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
                valid = stamp.tzinfo is not None and stamp.utcoffset().total_seconds() == 0
            except ValueError:
                pass
        self.require(valid, where, "expected UTC ISO timestamp")

    def schema(self, entries: Any, where: str) -> dict[str, dict]:
        fields = {}
        if not self.require(isinstance(entries, list) and bool(entries), where, "expected nonempty array"):
            return fields
        for index, item in enumerate(entries):
            loc = f"{where}[{index}]"
            if not self.object(item, SCHEMA_FIELDS, loc):
                continue
            name = item.get("field")
            if not self.require(identifier(name), loc, "invalid field identifier"):
                continue
            self.require(name not in fields, loc, f"duplicate field {name}")
            self.require(item.get("kind") in ("number", "string", "set"), loc, "invalid kind")
            self.text(item.get("unit"), loc + ".unit", nullable=True)
            self.text(item.get("description"), loc + ".description")
            fields[name] = item
        return fields

    def extraction(self, value: Any, count: Any, where: str) -> None:
        required = {"library", "mode", "page_numbering", "empty_pages", "version", "low_text_pages"}
        optional = {"warnings", "policy", "parameters", "glyph_filter", "removed_overlapping_space_glyphs_per_page", "whitespace_policy"}
        if not self.object(value, required | optional, where, optional):
            return
        for key in ("library", "mode", "page_numbering", "version"):
            self.text(value.get(key), where + "." + key)
        for key in ("policy", "glyph_filter", "whitespace_policy"):
            if key in value:
                self.text(value[key], where + "." + key)
        for key in ("empty_pages", "low_text_pages"):
            values = value.get(key)
            self.require(isinstance(values, list) and all(type(x) is int and x > 0 and type(count) is int and x <= count for x in values), where, f"invalid {key}")
        if "warnings" in value:
            self.require(isinstance(value["warnings"], list) and all(isinstance(x, str) for x in value["warnings"]), where, "invalid warnings")
        if "parameters" in value and self.object(value["parameters"], {"x_tolerance", "y_tolerance"}, where + ".parameters"):
            for key in ("x_tolerance", "y_tolerance"):
                number = value["parameters"].get(key)
                self.require(finite(number) and 0 <= number <= 1000, where, f"invalid {key}")
        if "removed_overlapping_space_glyphs_per_page" in value:
            numbers = value["removed_overlapping_space_glyphs_per_page"]
            self.require(isinstance(numbers, list) and type(count) is int and len(numbers) == count
                         and all(type(x) is int and 0 <= x <= 1000000 for x in numbers), where, "invalid per-page removed glyph counts")


def valid_value(value: Any, kind: Any) -> bool:
    if kind == "number":
        return finite(value)
    if kind == "string":
        return isinstance(value, str)
    if kind == "set":
        return isinstance(value, list) and all(isinstance(x, str) for x in value) and len(set(value)) == len(value)
    return False


@dataclass
class Dataset:
    root: Path
    manifest: dict[str, Any]
    sources: dict[str, dict[str, Any]]
    tasks: dict[str, dict[str, Any]]
    gold: dict[str, dict[str, Any]]
    pages: dict[tuple[str, int], dict[str, Any]]
    report: ValidationReport
    public: bool = False

    @classmethod
    def inspect(cls, root: Path, *, public: bool = False) -> "Dataset":
        root = root.resolve()
        report = ValidationReport()
        dataset = cls(root, {}, {}, {}, {}, {}, report, public)
        validator = Validator(report)
        try:
            manifest_path = safe_path(root, "manifest.json" if public else "data/sources/manifest.json")
            manifest = read_json(manifest_path)
            task_rows = read_jsonl(safe_path(root, "tasks.jsonl" if public else "data/tasks/dev.jsonl"))
            gold_rows = [] if public else read_jsonl(safe_path(root, "data/gold/dev.jsonl"))
        except BenchError as exc:
            report.errors.append(str(exc))
            return dataset
        m_optional = set() if public else {"acquisition_scope", "provenance_index_path"}
        m_fields = {"schema_version", "snapshot_created_at", "sources"} | ({"export_kind"} if public else m_optional)
        if not validator.object(manifest, m_fields, "manifest", m_optional):
            return dataset
        dataset.manifest = manifest
        validator.require(manifest.get("schema_version") == SCHEMA_VERSION, "manifest", "unsupported schema_version")
        validator.timestamp(manifest.get("snapshot_created_at"), "manifest.snapshot_created_at")
        if public:
            validator.require(manifest.get("export_kind") == "local_agent_input", "manifest", "invalid export_kind")
        if "acquisition_scope" in manifest:
            validator.text(manifest["acquisition_scope"], "manifest.acquisition_scope")
        if "provenance_index_path" in manifest:
            try:
                validator.require(safe_path(root, manifest["provenance_index_path"]).is_file(), "manifest", "provenance index not found")
            except BenchError as exc:
                report.errors.append(str(exc))
        source_rows = manifest.get("sources")
        if not validator.require(isinstance(source_rows, list) and 0 < len(source_rows) <= 1000, "manifest.sources", "expected array of 1..1000 sources"):
            return dataset
        total_text_bytes = 0
        for index, source in enumerate(source_rows):
            loc = f"source[{index}]"
            optional = PUBLIC_SOURCE_OPTIONAL_FIELDS if public else SOURCE_OPTIONAL_FIELDS
            required = PUBLIC_SOURCE_FIELDS if public else SOURCE_FIELDS
            if not validator.object(source, required | optional, loc, optional):
                continue
            doc_id = source.get("doc_id")
            if not validator.require(identifier(doc_id), loc, "invalid doc_id"):
                continue
            validator.require(doc_id not in dataset.sources, loc, f"duplicate doc_id {doc_id}")
            dataset.sources[doc_id] = source
            for key in ("issuer", "title", "url", "period", "document_type", "rights_status"):
                validator.text(source.get(key), f"{loc}.{key}")
            validator.require(isinstance(source.get("url"), str) and source["url"].startswith("https://"), loc, "source URL must be HTTPS")
            validator.timestamp(source.get("retrieved_at"), loc + ".retrieved_at")
            validator.text(source.get("terms_url"), loc + ".terms_url", nullable=True)
            if not public:
                validator.text(source.get("notes"), loc + ".notes", empty=True)
                validator.text(source.get("publication_date_evidence"), loc + ".publication_date_evidence", nullable=True, empty=True)
            for key in ("discovery_url", "rights_notes", "extraction_policy"):
                if key in source:
                    validator.text(source[key], loc + "." + key)
            for key in ("discovery_snapshot_path", "terms_snapshot_path"):
                if key in source:
                    try:
                        validator.require(safe_path(root, source[key]).is_file(), loc, f"{key} not found")
                    except BenchError as exc:
                        report.errors.append(f"{loc}: {exc}")
            if "event_date" in source:
                try:
                    event = date.fromisoformat(source["event_date"]) if isinstance(source["event_date"], str) else None
                    validator.require(event is not None and event.isoformat() == source["event_date"], loc, "invalid event_date")
                except ValueError:
                    validator.require(False, loc, "invalid event_date")
            pub_date = source.get("publication_date")
            if pub_date is not None:
                try:
                    parsed_date = date.fromisoformat(pub_date) if isinstance(pub_date, str) else None
                    validator.require(parsed_date is not None and parsed_date.isoformat() == pub_date, loc, "invalid publication_date")
                except ValueError:
                    validator.require(False, loc, "invalid publication_date")
            validator.require(type(source.get("redistribution_allowed")) is bool, loc, "redistribution_allowed must be bool")
            count = source.get("page_count")
            validator.require(type(count) is int and 0 < count <= 10000, loc, "page_count must be integer in 1..10000")
            if "extraction" in source:
                validator.extraction(source["extraction"], count, loc + ".extraction")
            if "extraction_history" in source:
                history = source["extraction_history"]
                if validator.require(isinstance(history, list), loc, "extraction_history must be an array"):
                    for history_index, entry in enumerate(history):
                        hloc = f"{loc}.extraction_history[{history_index}]"
                        if not validator.object(entry, {"changed_at", "previous_pages_sha256", "previous_extraction", "previous_pages_path"}, hloc):
                            continue
                        validator.timestamp(entry.get("changed_at"), hloc + ".changed_at")
                        digest = entry.get("previous_pages_sha256")
                        validator.require(isinstance(digest, str) and SHA.fullmatch(digest) is not None, hloc, "invalid previous_pages_sha256")
                        validator.extraction(entry.get("previous_extraction"), count, hloc + ".previous_extraction")
                        try:
                            validator.require(safe_path(root, entry.get("previous_pages_path")).is_file(), hloc, "previous page artifact not found")
                        except BenchError as exc:
                            report.errors.append(f"{hloc}: {exc}")
            for key in ("sha256", "pages_sha256"):
                validator.require(isinstance(source.get(key), str) and SHA.fullmatch(source[key]) is not None, loc, f"invalid {key}")
            try:
                pages_path = safe_path(root, source.get("pages_path"))
                total_text_bytes += pages_path.stat().st_size
                if total_text_bytes > MAX_FILE_BYTES:
                    raise BenchError("combined page-text files exceed 128 MiB")
                validator.require(sha256(pages_path) == source.get("pages_sha256"), loc, "page-text SHA256 drift")
                if not public:
                    original_path = safe_path(root, source.get("original_path"))
                    validator.require(sha256(original_path) == source.get("sha256"), loc, "original SHA256 drift")
                pages = read_jsonl(pages_path)
            except (BenchError, OSError) as exc:
                report.errors.append(f"{loc}: {exc}")
                continue
            validator.require(len(pages) == count, loc, "page_count differs from extracted pages")
            seen_pages = set()
            for page_index, page in enumerate(pages):
                ploc = f"{loc}.pages[{page_index}]"
                if not validator.object(page, {"doc_id", "page", "text", "printed_page"}, ploc, {"printed_page"}):
                    continue
                num = page.get("page")
                if not validator.require(type(num) is int and num > 0, ploc, "invalid physical page"):
                    continue
                validator.require(num not in seen_pages, ploc, "duplicate page")
                seen_pages.add(num)
                validator.require(page.get("doc_id") == doc_id, ploc, "doc_id mismatch")
                validator.text(page.get("text"), ploc + ".text", empty=True)
                validator.require(isinstance(page.get("text"), str) and len(page["text"]) <= 1000000, ploc, "page text exceeds limit")
                if "printed_page" in page:
                    validator.require(page["printed_page"] is None or isinstance(page["printed_page"], (str, int)) and not isinstance(page["printed_page"], bool), ploc, "invalid printed_page")
                dataset.pages[(doc_id, num)] = page
            if type(count) is int and 0 < count <= 10000:
                validator.require(seen_pages == set(range(1, count + 1)), loc, "physical page numbers must be contiguous from 1")
        if not validator.require(len(task_rows) <= 10000 and len(gold_rows) <= 10000, "tasks", "maximum 10000 task/gold rows"):
            return dataset
        for index, task in enumerate(task_rows):
            loc = f"task[{index}]"
            if not validator.object(task, PUBLIC_TASK_FIELDS if public else TASK_FIELDS, loc):
                continue
            task_id = task.get("task_id")
            if not validator.require(identifier(task_id), loc, "invalid task_id"):
                continue
            validator.require(task_id not in dataset.tasks, loc, f"duplicate task_id {task_id}")
            dataset.tasks[task_id] = task
            for key in ("family", "issuer", "question", "group_id"):
                validator.text(task.get(key), f"{loc}.{key}")
            if not public:
                validator.text(task.get("notes"), loc + ".notes", empty=True)
                validator.require(task.get("status") in ("draft", "reviewed"), loc, "invalid status")
            validator.require(task.get("split") == "dev", loc, "pilot tasks must have split=dev")
            valid_tracks = ("frozen_corpus",) if public else ("frozen_corpus", "raw_page_visual")
            validator.require(task.get("track") in valid_tracks, loc, "invalid track")
            ids = task.get("source_ids")
            if validator.require(isinstance(ids, list) and bool(ids) and all(identifier(x) for x in ids), loc, "invalid source_ids"):
                validator.require(len(ids) == len(set(ids)), loc, "duplicate source_ids")
                validator.require(set(ids) <= set(dataset.sources), loc, "unknown source_ids")
                if task.get("track") == "raw_page_visual":
                    validator.require(all(str(dataset.sources.get(doc, {}).get("original_path", "")).lower().endswith(".pdf") for doc in ids), loc, "visual tasks require original PDF sources")
            validator.schema(task.get("answer_schema"), loc + ".answer_schema")
        validator.require(bool(dataset.tasks), "tasks", "at least one task is required")
        for index, gold in enumerate(gold_rows):
            loc = f"gold[{index}]"
            if not validator.object(gold, GOLD_FIELDS, loc):
                continue
            task_id = gold.get("task_id")
            if not validator.require(identifier(task_id), loc, "invalid task_id"):
                continue
            validator.require(task_id not in dataset.gold, loc, f"duplicate task_id {task_id}")
            dataset.gold[task_id] = gold
            for key in ("author", "review_status"):
                validator.text(gold.get(key), loc + "." + key)
            validator.text(gold.get("review_notes"), loc + ".review_notes", empty=True)
            derivation = gold.get("derivation")
            validator.require(isinstance(derivation, (str, dict)) and bool(derivation), loc, "derivation must be nonempty string or object")
            task = dataset.tasks.get(task_id)
            if not validator.require(task is not None, loc, "gold task_id missing from tasks"):
                continue
            fields = validator.schema(task.get("answer_schema"), loc + ".answer_schema")
            checks = gold.get("checks")
            if not validator.require(isinstance(checks, list) and bool(checks), loc, "checks must be nonempty array"):
                continue
            seen_fields = set()
            for check_index, check in enumerate(checks):
                cloc = f"{loc}.checks[{check_index}]"
                if not validator.object(check, CHECK_FIELDS | CHECK_OPTIONAL_FIELDS, cloc, CHECK_OPTIONAL_FIELDS):
                    continue
                name = check.get("field")
                if not validator.require(identifier(name), cloc, "invalid field identifier"):
                    continue
                validator.require(name not in seen_fields, cloc, "duplicate check field")
                seen_fields.add(name)
                schema = fields.get(name)
                validator.require(schema is not None, cloc, "unexpected check field")
                if schema:
                    validator.require(check.get("kind") == schema.get("kind"), cloc, "kind mismatch")
                    validator.require(check.get("unit") == schema.get("unit"), cloc, "unit mismatch")
                kind = check.get("kind")
                validator.require(valid_value(check.get("expected"), kind), cloc, "invalid expected value")
                if "integer_required" in check:
                    integer_required = check["integer_required"]
                    validator.require(type(integer_required) is bool and kind == "number", cloc,
                                      "integer_required must be boolean on a number check")
                    if integer_required is True:
                        expected = check.get("expected")
                        validator.require(finite(expected) and expected == int(expected), cloc,
                                          "integer_required expected value must be integral")
                if "accepted_strings" in check:
                    aliases = check["accepted_strings"]
                    validator.require(kind == "string" and isinstance(aliases, list) and bool(aliases)
                                      and all(isinstance(alias, str) and alias.strip() for alias in aliases),
                                      cloc, "accepted_strings requires nonempty alternative string labels")
                tolerance = check.get("abs_tol")
                validator.require((finite(tolerance) and tolerance >= 0) if kind == "number" else tolerance is None,
                                  cloc, "abs_tol must be finite >=0 for number, null otherwise")
                weight = check.get("weight")
                validator.require(finite(weight) and 0 < weight <= 1e12, cloc, "weight must be finite in (0, 1e12]")
                validator.require(type(check.get("required")) is bool, cloc, "required must be bool")
                validator.require(check.get("evidence_policy") in ("any", "all"), cloc, "invalid evidence_policy")
                evidence = check.get("evidence")
                if not validator.require(isinstance(evidence, list) and bool(evidence), cloc, "evidence must be nonempty array"):
                    continue
                seen_evidence = set()
                evidence_locations = set()
                for evidence_index, item in enumerate(evidence):
                    eloc = f"{cloc}.evidence[{evidence_index}]"
                    if not validator.object(item, {"doc_id", "page", "quote"}, eloc):
                        continue
                    doc, num = item.get("doc_id"), item.get("page")
                    if not validator.require(identifier(doc) and type(num) is int and num > 0, eloc, "invalid evidence location"):
                        continue
                    validator.require((doc, num) in dataset.pages, eloc, "evidence page not found")
                    evidence_locations.add((doc, num))
                    validator.require(isinstance(task.get("source_ids"), list) and doc in task["source_ids"], eloc, "evidence outside task sources")
                    validator.text(item.get("quote"), eloc + ".quote")
                    quote = item.get("quote")
                    # A visual locator can describe a plotted series, path, or cell without a text-layer equivalent.
                    if task.get("track") != "raw_page_visual" and isinstance(quote, str) and (doc, num) in dataset.pages:
                        page_text = dataset.pages[(doc, num)].get("text")
                        if isinstance(page_text, str):
                            validator.require(" ".join(quote.split()) in " ".join(page_text.split()), eloc,
                                              "quote not found on cited page after whitespace normalization")
                    key = (doc, num, quote) if isinstance(quote, str) else (doc, num, None)
                    validator.require(key not in seen_evidence, eloc, "duplicate evidence")
                    seen_evidence.add(key)
                if "evidence_sets" in check:
                    groups = check["evidence_sets"]
                    if validator.require(isinstance(groups, list) and bool(groups), cloc, "evidence_sets must be nonempty array"):
                        seen_groups = set()
                        for group_index, group in enumerate(groups):
                            gloc = f"{cloc}.evidence_sets[{group_index}]"
                            if not validator.require(isinstance(group, list) and bool(group), gloc, "sufficient evidence set must be nonempty array"):
                                continue
                            group_locations = set()
                            for location in group:
                                if not validator.object(location, {"doc_id", "page"}, gloc):
                                    continue
                                doc, page = location.get("doc_id"), location.get("page")
                                if not validator.require(identifier(doc) and type(page) is int and page > 0, gloc, "invalid sufficient evidence location"):
                                    continue
                                pair = (doc, page)
                                validator.require(pair in evidence_locations, gloc, "sufficient evidence location missing from flat evidence")
                                validator.require(pair not in group_locations, gloc, "duplicate location within sufficient evidence set")
                                group_locations.add(pair)
                            frozen = frozenset(group_locations)
                            validator.require(frozen not in seen_groups, gloc, "duplicate sufficient evidence set")
                            seen_groups.add(frozen)
            validator.require(seen_fields == set(fields), loc, "check fields must match answer_schema")
            validator.require(any(isinstance(c, dict) and c.get("required") is True for c in checks), loc, "at least one required check is needed")
            if task.get("status") != "reviewed" or gold.get("review_status") != "reviewed":
                report.warnings.append(f"{task_id}: task/gold not independently reviewed")
        if not public:
            validator.require(set(dataset.tasks) == set(dataset.gold), "gold", "task/gold IDs must match exactly")
        report.counts = {"sources": len(dataset.sources), "pages": len(dataset.pages), "tasks": len(dataset.tasks),
                         "gold": len(dataset.gold), "reviewed_tasks": sum(t.get("status") == "reviewed" and dataset.gold.get(k, {}).get("review_status") == "reviewed" for k, t in dataset.tasks.items())}
        return dataset

    @classmethod
    def load(cls, root: Path, *, public: bool = False) -> "Dataset":
        dataset = cls.inspect(root, public=public)
        if not dataset.report.valid:
            raise BenchError("dataset validation failed: " + "; ".join(dataset.report.errors[:20]))
        return dataset
