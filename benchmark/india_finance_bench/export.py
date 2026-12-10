"""Allowlisted local agent inputs: never copies private author/grader material."""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from .core import BenchError, Dataset, PUBLIC_SOURCE_FIELDS, PUBLIC_SOURCE_OPTIONAL_FIELDS, PUBLIC_TASK_FIELDS, sha256, write_json, write_jsonl


def export_agent(dataset: Dataset, destination: Path) -> dict:
    if dataset.public or not dataset.report.valid:
        raise BenchError("export requires a validated private dataset")
    text_tasks = [task for task in dataset.tasks.values() if task["track"] == "frozen_corpus"]
    if not text_tasks:
        raise BenchError("use export-visual to export visual tasks")
    destination = destination.absolute()
    if destination.exists():
        raise BenchError("export destination already exists; choose a new empty location")
    if destination.resolve() == dataset.root or dataset.root.is_relative_to(destination.resolve()):
        raise BenchError("export destination cannot contain the dataset root")
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".ifb-export-", dir=destination.parent))
    try:
        sources = []
        text_documents = {doc for task in text_tasks for doc in task["source_ids"]}
        for doc_id, source in dataset.sources.items():
            if len(text_tasks) < len(dataset.tasks) and doc_id not in text_documents:
                continue
            public = {key: source[key] for key in PUBLIC_SOURCE_FIELDS | PUBLIC_SOURCE_OPTIONAL_FIELDS if key in source}
            public["pages_path"] = f"pages/{doc_id}.jsonl"
            pages_path = staging / public["pages_path"]
            # Page schema itself is strict; keep only established page fields.
            pages = [{key: value for key, value in dataset.pages[(doc_id, page)].items()
                      if key in {"doc_id", "page", "text", "printed_page"}}
                     for page in range(1, source["page_count"] + 1)]
            write_jsonl(pages_path, pages)
            public["pages_sha256"] = sha256(pages_path)
            sources.append(public)
        tasks = [{key: task[key] for key in PUBLIC_TASK_FIELDS} for task in text_tasks]
        write_jsonl(staging / "tasks.jsonl", tasks)
        write_json(staging / "manifest.json", {"schema_version": "0.1", "export_kind": "local_agent_input",
                   "snapshot_created_at": dataset.manifest["snapshot_created_at"], "sources": sources})
        Dataset.load(staging, public=True)
        staging.rename(destination)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return {"export_path": str(destination), "tasks": len(tasks), "sources": len(sources),
            "original_pdfs_included": False, "scope": "local_agent_input; no redistribution permission granted"}
