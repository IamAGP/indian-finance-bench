# Development evaluation references

This package is separate from model input. It contains authored numerical anchors, tolerances, accepted evidence page locations, derivations and semantic review rubrics. It contains no source-page quotations or issuer PDF/page payloads. This is an open development collection, not a hidden holdout. Independent AI review is not human finance-expert certification. Rubrics do not constitute a calibrated automatic semantic judge.

Use the compatible published `india_finance_bench` package on `PYTHONPATH`. First run the input package's `prepare_sources.py` to reconstruct a local public source input from lawfully obtained, hash-pinned originals. Then reconstruct the evaluator in a different local directory:

```sh
PYTHONPATH=/path/to/indian-finance-bench/benchmark python /path/to/evaluator/prepare_evaluator.py \
  --packet /path/to/public \
  --references /path/to/evaluator \
  --source-input /path/to/local-agent-input \
  --originals /path/to/lawful-originals \
  --destination /path/to/new-local-private-evaluator
```

For deterministic grading during reconstruction, add `--submission /path/to/submissions.jsonl`; optionally repeat `--task TASK_ID` for an explicit subset. The script writes `numeric_grading.json` inside the new private evaluator directory. These checks cover anchors and citation locations; they do not verify memo/workpaper meaning or source entailment. Submission records must have the core task/answers JSONL format, not whole CLI receipts.

The evaluator verifies its contract hashes, task bytes, public source metadata, original PDF and extracted-page hashes, then restores the core's required evidence quotes locally from those pinned pages. Its final private dataset is validated by the existing core loader before atomic publication. A wrong answer remains wrong; reconstruction does not rewrite submissions or replace expected values.

Original PDFs are hardlinked locally to avoid duplicating large files. Originals and destination must share a filesystem. These links are aliases, not independent backups; never edit linked PDFs. Extracted pages are copied locally. No originals are deleted. No network download, package installation or model/API request occurs in this script.

All outputs require a new destination. Publication uses macOS `renamex_np(RENAME_EXCL)` or Linux `renameat2(RENAME_NOREPLACE)`; missing primitives or unsupported filesystems fail closed. macOS behavior is exercised by the isolated tests; Linux requires platform verification before claiming support on a particular filesystem. Ordinary replacement rename is never a fallback. Use a trusted local parent directory. Failed builds clean only their own staging directory and leave destinations/input files intact; changed staging identity is preserved for investigation. Atomic visibility is not a promise of durability through sudden power loss.

Never mount this evaluator package or reconstructed private dataset in an evaluated agent's workspace. The agent receives only scoped public task/source inputs and provider-independent tool operations. Run grading separately after capturing its submission. Keep source reconstruction outside publishable directories, and bind input, environment and evaluator file hashes in the final release manifest.
