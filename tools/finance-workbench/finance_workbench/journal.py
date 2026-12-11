"""Supervisor-owned SQLite journal. Tool arguments cannot choose a database path.

Commits before acknowledging a tool result; resumes state and rejects divergent
retries. Recovery replays bounded requests and binds checkpoints/retry metadata
to a run-specific event chain. Checksums detect accidental corruption, not an
attacker replacing the entire archive. Backups protect against device loss.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from pathlib import Path

from .numeric import WorkbenchError, name
from .runtime import Limits, Workbench, canonical, digest

JOURNAL_FORMAT = "workbench-journal/3"


def implementation_digest():
    root = Path(__file__).parent
    files = ["numeric.py", "model.py", "tables.py", "runtime.py", "catalog.py", "journal.py", "adapter.py", "__main__.py"]
    return digest(canonical({f: digest((root / f).read_text()) for f in files}))


def checkpoint(runtime):
    return {"tables": runtime.tables, "artifacts": runtime.artifacts, "calls": runtime.calls,
            "response_bytes": runtime.response_bytes, "closed": runtime.closed}


def request_json(request):
    """ASCII transport retains invalid Unicode so its rejection can be replayed.

    Non-JSON Python objects are supervisor programming errors, not model calls.
    """
    try:
        return json.dumps(request, ensure_ascii=True, sort_keys=True,
                          separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        raise WorkbenchError("journal request must be finite JSON-compatible data") from exc


class Journal:
    def __init__(self, path, *, runtime_factory=Workbench):
        if not callable(runtime_factory):
            raise WorkbenchError("runtime factory must be supervisor-supplied callable")
        self.runtime_factory = runtime_factory
        self.db = sqlite3.connect(path, isolation_level=None, timeout=5)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=DELETE")
        self.db.execute("PRAGMA synchronous=EXTRA")
        if self.db.execute("PRAGMA synchronous").fetchone()[0] != 3:
            self.db.close()
            raise WorkbenchError("SQLite EXTRA durability setting unavailable")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS runs (
          run_id TEXT PRIMARY KEY, config TEXT NOT NULL, config_sha TEXT NOT NULL,
          sequence INTEGER NOT NULL, head_hash TEXT NOT NULL,
          checkpoint TEXT NOT NULL, checkpoint_sha TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS events (
          run_id TEXT NOT NULL REFERENCES runs(run_id), sequence INTEGER NOT NULL,
          request_id TEXT NOT NULL, request_sha TEXT NOT NULL,
          payload TEXT NOT NULL, chain_hash TEXT NOT NULL,
          PRIMARY KEY(run_id, sequence), UNIQUE(run_id, request_id)
        );
        """)

    def close(self):
        self.db.close()

    def _new_runtime(self, known_pages, limits):
        runtime = self.runtime_factory(known_pages, limits=limits)
        if not isinstance(runtime, Workbench):
            raise WorkbenchError("runtime factory must return a Workbench instance")
        return runtime

    @staticmethod
    def _context_identity(runtime):
        identity_method = getattr(runtime, "context_identity", None)
        if identity_method is not None and not callable(identity_method):
            raise WorkbenchError("runtime context_identity must be callable")
        identity = identity_method() if identity_method is not None else {}
        if not isinstance(identity, dict):
            raise WorkbenchError("runtime context identity must be a JSON object")
        encoded = canonical(identity)
        if len(encoded.encode("utf-8")) > 65536:
            raise WorkbenchError("runtime context identity exceeds 64 KiB")
        return json.loads(encoded)

    @staticmethod
    def _runtime_type(runtime):
        return type(runtime).__module__ + "." + type(runtime).__qualname__

    def create(self, run_id, *, known_pages=(), limits=None):
        name(run_id)
        runtime = self._new_runtime(known_pages, limits)
        config = canonical({"runtime_type": self._runtime_type(runtime),
                            "context_identity": self._context_identity(runtime), "run_id": run_id, "journal_format": JOURNAL_FORMAT,
                            "version": runtime.VERSION, "implementation_sha256": implementation_digest(),
                            "known_pages": sorted([list(x) for x in runtime.known_pages]), "limits": asdict(runtime.limits)})
        state = canonical(checkpoint(runtime))
        try:
            self.db.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,?)", (run_id, config, digest(config), 0, digest(config), state, digest(state)))
        except sqlite3.IntegrityError as exc:
            raise WorkbenchError("run already exists; refusing overwrite") from exc

    def _load(self, run_id):
        try:
            return self._load_validated(run_id)
        except (KeyError, TypeError, ValueError, RecursionError) as exc:
            if isinstance(exc, WorkbenchError):
                raise
            raise WorkbenchError("journal structure invalid; preserved for inspection") from exc

    def _load_validated(self, run_id):
        name(run_id)
        row = self.db.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
        if not row:
            raise WorkbenchError("unknown persisted run")
        if digest(row["config"]) != row["config_sha"] or digest(row["checkpoint"]) != row["checkpoint_sha"]:
            raise WorkbenchError("journal checksum mismatch; preserved for inspection")
        config = json.loads(row["config"])
        if config.get("run_id") != run_id or config.get("journal_format") != JOURNAL_FORMAT:
            raise WorkbenchError("journal identity or format mismatch; preserved for inspection")
        if config["implementation_sha256"] != implementation_digest():
            raise WorkbenchError("tool implementation changed; use the original version to resume")
        runtime = self._new_runtime([tuple(x) for x in config["known_pages"]], Limits(**config["limits"]))
        if config["version"] != runtime.VERSION or config["runtime_type"] != self._runtime_type(runtime):
            raise WorkbenchError("runtime factory or version differs from persisted run")
        if config["context_identity"] != self._context_identity(runtime):
            raise WorkbenchError("runtime source/context identity differs from persisted run")
        records = self.db.execute("SELECT * FROM events WHERE run_id=? ORDER BY sequence", (run_id,)).fetchall()
        if len(records) != row["sequence"] or len(records) > runtime.limits.max_calls:
            raise WorkbenchError("journal sequence mismatch")
        chain = row["config_sha"]
        for index, record in enumerate(records, 1):
            chain = digest(chain + "\n" + record["payload"])
            if record["sequence"] != index or record["chain_hash"] != chain:
                raise WorkbenchError("journal event chain mismatch")
            envelope = json.loads(record["payload"])
            if envelope["run_id"] != run_id or envelope["request_id"] != record["request_id"] or envelope["request_sha"] != record["request_sha"]:
                raise WorkbenchError("journal request identity mismatch")
            name(envelope["request_id"])
            event = envelope["event"]
            if not isinstance(event, dict) or event.get("sequence") != index:
                raise WorkbenchError("journal event sequence mismatch")
            kind = envelope["request_kind"]
            if kind not in {"tool", "transport_rejection"}:
                raise WorkbenchError("invalid journal request kind")
            transport = envelope["request_json"]
            if transport is not None:
                if not isinstance(transport, str) or len(transport) > 6 * runtime.limits.max_request_bytes + 1024 or digest(kind + "\n" + transport) != envelope["request_sha"]:
                    raise WorkbenchError("journal request checksum mismatch")
                original_request = json.loads(transport)
                if request_json(original_request) != transport:
                    raise WorkbenchError("journal request encoding mismatch")
                self._invoke(runtime, kind, original_request)
                if canonical(runtime.events[-1]) != canonical(event):
                    raise WorkbenchError("journal event differs from deterministic replay")
            else:
                # Requests too large to retain are rejected before dispatch. Replay
                # the rejection with a bounded synthetic payload, then restore the
                # original request hash/byte count in the audit event. Its full
                # transport hash remains bound to this event, never to any state.
                if kind != "tool":
                    raise WorkbenchError("transport rejection payload must be retained")
                original = event.get("request")
                if envelope["omitted_request_kind"] == "invalid_unicode" and original is None:
                    runtime.call("\ud800")
                elif envelope["omitted_request_kind"] == "oversized" and isinstance(original, dict) and set(original) == {"rejected_request_sha256", "bytes"} and type(original["bytes"]) is int and original["bytes"] > runtime.limits.max_request_bytes:
                    runtime.call("x" * (runtime.limits.max_request_bytes + 1))
                else:
                    raise WorkbenchError("invalid omitted request rejection")
                replay = dict(runtime.events[-1])
                replay["request"] = original
                if canonical(replay) != canonical(event):
                    raise WorkbenchError("journal oversized rejection differs from replay")
                runtime.events[-1] = event
            if digest(canonical(checkpoint(runtime))) != envelope["checkpoint_sha"]:
                raise WorkbenchError("journal checkpoint differs from event replay")
        if chain != row["head_hash"]:
            raise WorkbenchError("journal head mismatch")
        if canonical(checkpoint(runtime)) != row["checkpoint"]:
            raise WorkbenchError("journal final checkpoint differs from replay")
        return runtime, chain

    @staticmethod
    def _invoke(runtime, kind, request):
        if kind == "tool":
            return runtime.call(request)
        if not isinstance(request, dict) or set(request) != {"reason", "received_hex", "close"}:
            raise WorkbenchError("invalid journal transport rejection")
        encoded = request["received_hex"]
        if not isinstance(encoded, str) or len(encoded) > 2 * (runtime.limits.max_request_bytes + 258):
            raise WorkbenchError("transport rejection prefix exceeds limit")
        try:
            received = bytes.fromhex(encoded)
        except ValueError as exc:
            raise WorkbenchError("invalid transport rejection bytes") from exc
        if received.hex() != encoded:
            raise WorkbenchError("noncanonical transport rejection bytes")
        return runtime.reject_transport(request["reason"], received, close=request["close"])

    def call(self, run_id, request_id, request):
        """Harness request_id is stable across retries; commit precedes response."""
        return self._execute(run_id, request_id, "tool", request)

    def reject_transport(self, run_id, request_id, reason, received, *, close=False):
        """Commit a bounded malformed-input receipt before returning its error."""
        if not isinstance(received, bytes):
            raise WorkbenchError("transport rejection requires bytes")
        return self._execute(run_id, request_id, "transport_rejection",
                             {"reason": reason, "received_hex": received.hex(), "close": close})

    def _execute(self, run_id, request_id, kind, request):
        name(request_id)
        transport = request_json(request)
        request_sha = digest(kind + "\n" + transport)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            runtime, chain = self._load(run_id)
            previous = self.db.execute("SELECT * FROM events WHERE run_id=? AND request_id=?", (run_id, request_id)).fetchone()
            if previous:
                if previous["request_sha"] != request_sha:
                    raise WorkbenchError("request ID reused with different arguments")
                response = json.loads(previous["payload"])["event"]["response"]
                self.db.execute("COMMIT")
                return response
            response = self._invoke(runtime, kind, json.loads(transport))
            state = canonical(checkpoint(runtime))
            retained_transport = transport if len(transport) <= 6 * runtime.limits.max_request_bytes + 1024 else None
            omitted_kind = None if retained_transport is not None else ("invalid_unicode" if runtime.events[-1]["request"] is None else "oversized")
            envelope = {"run_id": run_id, "request_id": request_id, "request_sha": request_sha, "request_kind": kind,
                        "request_json": retained_transport, "omitted_request_kind": omitted_kind,
                        "event": runtime.events[-1], "checkpoint_sha": digest(state)}
            payload = canonical(envelope)
            chain = digest(chain + "\n" + payload)
            self.db.execute("INSERT INTO events VALUES (?,?,?,?,?,?)", (run_id, runtime.calls, request_id, request_sha, payload, chain))
            self.db.execute("UPDATE runs SET sequence=?,head_hash=?,checkpoint=?,checkpoint_sha=? WHERE run_id=?", (runtime.calls, chain, state, digest(state), run_id))
            self.db.execute("COMMIT")
            return response
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise

    def snapshot(self, run_id):
        self.db.execute("BEGIN")
        try:
            runtime, chain = self._load(run_id)
            result = {**runtime.snapshot(), "journal": {"run_id": run_id, "head_hash": chain,
                      "format": JOURNAL_FORMAT, "runtime_type": self._runtime_type(runtime),
                      "context_identity": self._context_identity(runtime), "durability": "SQLite rollback journal, synchronous EXTRA"}}
            self.db.execute("COMMIT")
            return result
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise
