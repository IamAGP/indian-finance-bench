"""Deterministic identities for data snapshots and the executing harness package."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from . import __version__
from .core import Dataset, dumps


def _canonical_digest(value: Any) -> str:
    return hashlib.sha256(dumps(value).encode("utf-8")).hexdigest()


def data_fingerprint(dataset: Dataset) -> str:
    """Hash validated loaded records; whitespace-only JSON formatting is ignored.

    Source original/page byte digests are included through the manifest. Public
    exports additionally enumerate page artifact digests explicitly. Private
    gold participates in the digest without revealing its content in receipts.
    """
    components = {
        "scheme": "india-finance-bench-data-v1",
        "scope": "exported_agent_data" if dataset.public else "private_grading_data",
        "manifest_sha256": _canonical_digest(dataset.manifest),
        "tasks_sha256": _canonical_digest(list(dataset.tasks.values())),
        "page_artifact_sha256": {doc_id: source["pages_sha256"]
                                 for doc_id, source in sorted(dataset.sources.items())},
    }
    if not dataset.public:
        components["gold_sha256"] = _canonical_digest(list(dataset.gold.values()))
    return _canonical_digest(components)


def harness_source_digest() -> str:
    """Hash every package .py file using a filename/byte-length framed stream."""
    digest = hashlib.sha256()
    package = Path(__file__).resolve().parent
    for path in sorted(package.rglob("*.py")):
        name = path.relative_to(package).as_posix().encode("utf-8")
        content = path.read_bytes()
        digest.update(len(name).to_bytes(8, "big"))
        digest.update(name)
        digest.update(len(content).to_bytes(8, "big"))
        digest.update(content)
    return digest.hexdigest()


def receipt_identity(dataset: Dataset) -> dict[str, str]:
    return {"data_fingerprint": data_fingerprint(dataset),
            "data_fingerprint_scheme": "india-finance-bench-data-v1",
            "harness_version": __version__,
            "harness_source_sha256": harness_source_digest()}
