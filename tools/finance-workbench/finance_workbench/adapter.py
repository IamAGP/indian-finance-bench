"""Supervisor JSONL adapter. No model SDK, source-file lookup or model tools."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .journal import Journal
from .numeric import WorkbenchError, name, source_id
from .runtime import Limits, Workbench, canonical, digest

PROTOCOL = "workbench-jsonl/1"
REJECTION_PREFIX = "transport_"


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError("nonfinite JSON constant")


def decode_json(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                      parse_constant=_invalid_constant)


def read_registry(path: Path):
    with path.open("rb") as stream:
        raw = stream.read(1048577)
    if len(raw) > 1048576:
        raise WorkbenchError("evidence page registry exceeds 1 MiB")
    try:
        value = decode_json(raw)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise WorkbenchError("invalid evidence page registry JSON") from exc
    if not isinstance(value, list) or any(not isinstance(x, list) or len(x) != 2 for x in value):
        raise WorkbenchError("evidence page registry must be an array of [doc_id, page] pairs")
    known = []
    for doc_id, page in value:
        source_id(doc_id)
        if type(page) is not int or page < 1:
            raise WorkbenchError("evidence pages must be positive integers")
        known.append((doc_id, page))
    if len(known) != len(set(known)):
        raise WorkbenchError("duplicate evidence page registry entry")
    return sorted(known)


class DurableSession:
    """Only the supervisor can select the journal, run and source registry."""
    def __init__(self, path, run_id, known_pages, *, resume, runtime_factory=Workbench):
        name(run_id)
        # Reuse core validation for programmatic callers; canonical membership
        # equality permits registry reordering but no changed IDs or page numbers.
        expected = sorted([list(x) for x in Workbench(known_pages).known_pages])
        if resume and not Path(path).is_file():
            raise WorkbenchError("cannot resume: journal does not exist")
        self.journal = Journal(path, runtime_factory=runtime_factory)
        self.run_id = run_id
        try:
            if not resume:
                self.journal.create(run_id, known_pages=known_pages)
            state = self.journal.snapshot(run_id)
            if state["known_pages"] != expected:
                raise WorkbenchError("source registry differs from persisted run; refusing resume")
            self.limits = Limits(**state["limits"])
            self.registry_sha = digest(canonical(expected))
        except BaseException:
            self.journal.close()
            raise

    def close(self):
        self.journal.close()

    def _reject(self, raw, *, oversized):
        # Reserve this namespace from valid harness IDs. Oversized input is a
        # bounded prefix only; the stream is closed immediately after rejection.
        request_id = REJECTION_PREFIX + hashlib.sha256(raw).hexdigest()[:54]
        reason = "oversized transport line; session closed" if oversized else "invalid JSON transport"
        response = self.journal.reject_transport(self.run_id, request_id, reason, raw, close=oversized)
        return {"request_id": request_id, "response": response}

    def process_line(self, raw, *, oversized=False):
        if oversized:
            return self._reject(raw, oversized=True)
        try:
            envelope = decode_json(raw)
            if not isinstance(envelope, dict) or set(envelope) != {"request_id", "request"}:
                raise ValueError("invalid transport envelope")
            request_id = name(envelope["request_id"])
            if request_id.startswith(REJECTION_PREFIX):
                raise ValueError("reserved request ID prefix")
        except (UnicodeError, ValueError, RecursionError):
            return self._reject(raw, oversized=False)
        response = self.journal.call(self.run_id, request_id, envelope["request"])
        return {"request_id": request_id, "response": response}

    def snapshot(self):
        return {**self.journal.snapshot(self.run_id), "transport_protocol": PROTOCOL,
                "source_registry_sha256": self.registry_sha}
