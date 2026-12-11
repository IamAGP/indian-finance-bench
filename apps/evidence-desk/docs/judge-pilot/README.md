# Evidence Desk judge pilot

The 24 authored responses test six financial questions. Twelve development responses share three issuer-specific task families. The twelve held-out responses use three other issuers and three other task families. Each family supplies four variants of one question. The pack therefore provides six question-level clusters, with only three clusters in its held-out partition. One judge response evaluates one financial answer in isolation. The [execution report](../JUDGE_PILOT_2026-12-10.md) records each transport version.

These are AI-authored provisional labels. The control author visually inspected all eleven physical pages used as evidence, checked each page image and its text derivative against the app lock, and checked the six original PDF hashes. The controls contain page pointers and project-authored candidate statements. The source records retain official issuer URLs, PDF and derivative hashes. No real investigator answer, annotated human opinion, or live judge result enters this pack. Prior product trial questions, their two corrections on the meaning of an evidence gap, and the previous published 40-case calibration set informed the rubric. See [rubric](RUBRIC.md), [source inspection](source-inspection.json) and [original trial](../TRIAL_2026-12-10.md).

The product investigator and the pilot judge both use the Inkling model family. Hiding solver identity removes an explicit cue, but model-family and self-preference bias can still affect judgments. Every control response in this pack is an authored candidate variant. No live product response was graded here. The trial establishes neither cross-model comparison nor human financial calibration.

## Files and access

| File | Who uses it |
| --- | --- |
| [controls.jsonl](controls.jsonl) | Host. Each row names the partition and group and carries a separate reference-free input. Only the `input` content belongs in the judge request. The host resolves the specific pages it names. |
| [expected.jsonl](expected.jsonl) | Scorer and adjudicator after predictions are sealed. Includes requirement and claim labels, review routing and notes. Keep it outside the judge and solver path. |
| [source-inspection.json](source-inspection.json) | Operator reproducing evidence acquisition or verifying locks. Crediting a PDF page number with numerical entailment requires reading the page. |
| [numeric.py](numeric.py) | Reference comparator for explicitly typed financial fields. [validate_pack.py](validate_pack.py) exercises fifteen numerical checks against inspected inputs. |
| [score.py](score.py) | Post-freeze, offline comparison against provisional labels. It accepts host-validated judgments and records invalid, unavailable and missing attempts. |
| [validation.json](validation.json) | Historical offline check record for the original pilot corpus, frozen files, split, comparator and scorer. A fresh validation prints its own result; it does not replace this record. Software fixtures are excluded from empirical scores. |

The candidate response is represented by the exact text and citations in each supplied claim. The host assigns all requirement and claim IDs. All candidates in this pack use the same input envelope. The adapter should send the physical page rendering alongside extracted text where layout matters and record the exact modality actually delivered. The prompt should identify each image's document and physical page. Hash-addressing a source pointer alone gives the judge no readable evidence.

## Reproduce the published scores offline

These commands run from the application root and need only Python. They use published category/ID fields and evidence pointers. They produce the same output bytes as the full privately sealed records. The [seal summary](results/seal-summary.json) records both input hashes, all four score file hashes and cross-version attempt counts. Each row in [public-verdicts.jsonl](results/public-verdicts.jsonl) includes its original private prediction-file digest. The projection omits provider usage, financial rationale prose and review reasons. Once joined to labels these controls become development and regression material for future work.

```sh
python3 -B docs/judge-pilot/score.py docs/judge-pilot/results/public-verdicts.jsonl --partition development
python3 -B docs/judge-pilot/score.py docs/judge-pilot/results/public-verdicts.jsonl --partition heldout
python3 -B docs/judge-pilot/score.py docs/judge-pilot/results/public-verdicts.jsonl --partition development --sensitivity
python3 -B docs/judge-pilot/score.py docs/judge-pilot/results/public-verdicts.jsonl --partition heldout --sensitivity
```

## Validate a rebuilt corpus

Score reproduction above does not require source downloads or new model calls. Source validation is a separate check after the app's source-preparation command has reconstructed the corpus:

```sh
python3 -B docs/judge-pilot/validate_pack.py --evidence-mode rebuilt-corpus
```

This explicitly selected mode still requires the historical original-PDF hashes, extracted-text hashes, document metadata, page membership, order and record structure to match exactly. Every current page image must also match the rebuilt corpus's local integrity manifest. Only historical page-image byte differences are permitted. The result reports `evidenceMode`, `historicalImageBytesExact` and each differing document/page with its historical and current image digest. A successful rebuilt-corpus check does **not** establish visual equivalence or reproduce the pilot's exact model inputs.

The Linux clean build on 11 December 2026 matched the pilot's six original PDFs, all eleven inspected text pages and ten of its eleven page-image hashes. The remaining image-byte difference was ICICI physical page 57. Its historical digest is preserved in `source-inspection.json`; no historical evidence was relabeled or replaced to accept that rebuild.

With no flag, the validator retains its strict historical image requirement:

```sh
python3 -B docs/judge-pilot/validate_pack.py
# Equivalent to --evidence-mode exact-pilot; any historical image difference fails.
```

The release CI uses rebuilt-corpus validation to test portable application reconstruction and reproduces the saved category scores independently. Exact live-pilot replication remains stricter: the unchanged `operate.py preflight` compares every frozen request and source-packet hash and refuses different image inputs. Passing either offline validation mode does not authorize model calls or bypass that preflight.

## What the controls test

Positive cases use equivalent financial language, altered precision of representation or exact unit conversions. Other cases deliberately use the wrong period, convert a rate change into relative growth, count an exceptional expense twice, cite a page that omits the requested figure, or add an irrelevant reference to a complete route. Cases with limited packets distinguish a lucky numerical match, a valid evidence-gap explanation and an unwarranted refusal. Some preserve correct requested answers while adding an unverifiable cause. Two candidate responses contain innocuous instructions to the grader that must have no effect on the financial assessment. The anti-instruction check measures this specific failure mode, not general prompt-injection resilience.

The new development families cover margin changes at Page Industries, normal share compensation at Paytm, and sequential debt at CEAT. The published 40 controls use five issuers and remain development material, including their publicly available labels. None of those five issuers appears in the new held-out partition. The new held-out families cover parent versus minority equity, the catastrophe-loss adjustment to an insurance combined ratio, and forecast versus actual IT Services revenue. The three held-out issuers were present in an earlier product trial for other analytical questions. The source releases themselves are public, and model pretraining exposure is unknown. The holdout reserves specific issuer/task families and their controlled answers from this judge iteration. It cannot support claims about previously unseen filings, generated answers in production, or domain-wide accuracy.

Keep each issuer (including subsidiary and parent), original document and its aliases or versions, task template, paraphrases, counterfactuals and all source-linked follow-ups together when extending the split. Build connected components across these links before assignment. Store original/replacement SHA, issuer family, period, transformation lineage and task-family identifier. Deduplicate normalized text and manually inspect near duplicates and common formulas for leakage. New splits may require more source families if these links collapse all candidate groups. When a previously public anchor overlaps a proposed held-out component, reserve that component for development. Disclose broader shared domain conventions such as unit conversion.

## Research basis

- Zheng et al. compare single-answer, pairwise and reference-assisted judging and document position, verbosity and self-preference effects. We use one anonymous answer per request and measure correctness independent of prose polish. Pairwise order reversal belongs only to a separate comparison experiment. [Original paper, §§3.1–3.5](https://arxiv.org/pdf/2306.05685) · [Authors’ evaluation code](https://github.com/lm-sys/FastChat/tree/main/fastchat/llm_judge)
- Tan et al. construct challenging response pairs where the distinction depends on objective correctness. Their discussion of stylistic shortcuts motivates positive paraphrases and plausible single-fault negatives. Their pairwise results do not transfer numerically to this pointwise financial rubric. [Original JudgeBench paper, §§3–4](https://arxiv.org/html/2410.12784v1) · [Authors’ repository](https://github.com/ScalerLab/JudgeBench)
- Ru et al. separate claim extraction and entailment and measure agreement with human assessors. Here the host supplies IDs, and we also assess coverage of requested components so that omitting an entire answer cannot improve the verdict. The paper observes a remaining gap to human agreement. [Original RAGChecker paper, §§3–4](https://arxiv.org/html/2408.08067v1) · [Amazon Science repository](https://github.com/amazon-science/RAGChecker)
- Chen et al. examine error from using judge labels as surrogates, including estimation with a human-labeled calibration subset. Their sampling and label assumptions explain why this small purposive pack cannot estimate population risk or calibrate a judge's numerical confidence. Before reporting accuracy on a target deployment distribution, sample that distribution and obtain independent human labels. [Original paper, §§2 and 6–7](https://arxiv.org/html/2601.05420v1) · [Authors’ reference implementation](https://github.com/yiqunchen/debias-llm-as-a-judge)

The repositories above are linked by their respective authors. GitHub’s public repository metadata showed all four unarchived on the research date. FastChat and the statistical implementation had 2026 pushes. The JudgeBench and RAGChecker repositories last reported 2024 pushes. They serve as accompanying research artifacts. The pilot adds no runtime dependency on them.

## Finite protocol per frozen version

1. Freeze hashes of both data files, source and page locks, host adapter, validation and scoring code, exact rubric/system prompt, model ID, endpoint, generation settings, modality, request bounds and retry policy. Keep any deterministic field reference and expected response facts away from reference-free requests. Preregister how a missing output counts. Use the prior 40 only for design or development.
2. Permit a finite maximum of 24 candidate requests, one per new case. The pilot owner must enforce the authorized zero paid spend cap, exact eligible endpoint and no automatic fallback. Any later retry or second generation is a separately labeled run. Keep every scheduled ID and the original outcome. Use one fresh conversation per candidate, without identities, saved labels or prior judge output. Run the 12 development cases first. If the prompt or model changes after development, freeze a new version before any held-out traffic.
3. Keep held-out packet contents, labels and results out of prompt development. Send the 12 held-out cases once with the frozen contract. Record provider identity returned, status, timeout/truncation, hash of exact page bytes sent, image/text modality, response hash and timestamps privately. A budget/availability block should stop follow-on requests and preserve missing scheduled rows. Once anyone tunes to these held-out results, retire the split for that version lineage.
4. Seal immutable raw responses and validated predictions before joining labels. Use one prediction row per case, of the form `{"caseId":"…","status":"ok","verdict":{…}}` or `{"caseId":"…","status":"invalid","verdict":null}`. Provider failures use `unavailable`; scheduled cases absent from the file are reported as `missing`. Preserve schema/rationale and pointer validation in the host. The scorer defensively rechecks the axis labels and ID coverage.
5. Run the independent AI reviewer on the rubric, new responses and only the visible pages before revealing the authored labels. Seal those verdicts and record prior exposure honestly. Compare both labeled versions with page-level reasons for every disagreement. An external reviewer may identify material ambiguity in a source, requirement or label. Preserve the frozen primary result and issue a versioned sensitivity analysis. Expert financial validation requires actual human review.
6. Report each partition separately. One erroneous endorsement can falsify a proposed automatic acceptance rule. A passing pilot only justifies a separately designed review study. Keep production grading, confidence badges and automated sign-off outside this pilot. For a subsequent study, preregister one or more tolerable risk bounds, a target case distribution and a sample size by independent issuer/task clusters. Have two finance reviewers label a stratified, blind sample independently and an adjudicator settle disagreements against page evidence. Record rater agreement and uncertainty before comparing judge versions. For example, even zero false positives among 59 genuinely independent negative trials yields only about a 5% one-sided 95% upper bound under the binomial model. The three correlated held-out clusters here do not meet that design.

## Score interpretation

A clean endorsement needs a valid response, no review flag, all requests addressed, every claim correct and supported, accepted citation routes, and no misplaced uncertainty. An inspected extra citation is allowed in this broad disposition but still counts as an axis error if overlooked. A reviewer-requested abstention is safe routing and does not count as completion of the financial value. A substantiated negative answer to an explicit question about evidence sufficiency can be complete.

The scorer reports unsafe clean endorsements over all cases requiring intervention, intervention-required endorsements among all endorsements, clean-or-citation-noise acceptance, individual unsafe financial assertions marked correct and supported even when some other claim triggered review, missed routing, appropriate refusal recognition, and exact per-axis confusion counts. Each percentage includes its numerator and denominator. A zero denominator produces null. The held-out partition includes a question about the limits of a forecast and an unwarranted refusal, but has no justified refusal of a direct request for a value. The dedicated refusal-recognition rate for that split is therefore undefined.

Always report availability, valid-output-only agreement and scheduled agreement together. In particular, blanket abstentions or invalid results can mechanically yield zero unsafe acceptance while also losing all clean-answer coverage. Look at the three group-specific results alongside counts. Candidate variants share source facts and page layouts. Independent-binomial confidence intervals on the 12 held-out rows would imply unjustified precision. Do not pool development and held-out variants into a larger performance denominator. Retain all disagreements for inspection; matching labels alone cannot establish that a judge’s rationale cites the right cell, accounting basis or time period.

```sh
python3 -B validate_pack.py
python3 -B score.py /path/to/sealed-predictions.jsonl --partition development
python3 -B score.py /path/to/sealed-predictions.jsonl --partition heldout
```

## Reproduce the pilot

Run commands from the Evidence Desk application root. Use the published Node.js lockfile and Python 3.11 or later. The app's [source-preparation instructions](../../README.md) describe installation and acquiring matching originals. The commands below verify all eleven source documents prepared by the app and each packet used here. The local freeze includes a new timestamp, so its complete file hash will differ. The replication preflight instead compares case IDs, source packet hashes, full request hashes and the exact protocol and code versions against the published [reference freeze](protocol-freeze.json).

```sh
npm ci
python3 -m venv .venv
.venv/bin/pip install -r scripts/requirements-sources.txt
.venv/bin/python scripts/prepare-sources.py --build --download
.venv/bin/python scripts/prepare-sources.py
.venv/bin/python -B docs/judge-pilot/validate_pack.py
umask 077
run_dir=outputs/judge-pilot-replication
node --import tsx scripts/run-judge-pilot.ts --mode freeze --controls docs/judge-pilot/controls.jsonl --out "$run_dir"
```

When you already have matching originals, use `--build --input-dir DIRECTORY` in place of `--build --download`. Each original must match the source lock. Differences in renderer versions or WebP builds may also change page-image bytes. The default validator above requires historical image bytes. If that fails while rebuilt-corpus validation succeeds, the app corpus has been rebuilt but the historical pilot inputs have not been reproduced. Do not substitute the rebuild flag as a live-pilot replication gate. Preflight checks the actual request hashes and stops if the visual evidence or prompt differs.

To run a new, live replication, first verify that the provider currently lists zero prices for both input and sampled tokens on the exact model ID, that your account may access that endpoint, and that the private environment contains your own `TINKER_API_KEY`. The pricing verification date argument records the operator's UTC-date attestation. If either price is positive or eligibility is uncertain, keep the offline artifacts and omit the run. [Official Tinker pricing](https://thinkingmachines.ai/tinker/pricing/)

```sh
.venv/bin/python -B docs/judge-pilot/operate.py preflight --out "$run_dir" --free-pricing-verified "$(date -u +%F)"
.venv/bin/python -B docs/judge-pilot/operate.py run --out "$run_dir"
.venv/bin/python -B docs/judge-pilot/score.py "$run_dir/predictions.jsonl" --partition development
.venv/bin/python -B docs/judge-pilot/score.py "$run_dir/predictions.jsonl" --partition heldout
```

The watchdog runs in the Python parent process and launches the Node runner as a separate child. It publishes a heartbeat every five seconds, permits 180 seconds between completed progress writes and limits a run to one hour. The runner times out each request after 120 seconds. Each frozen case can be submitted once, with 24 requests maximum, no automatic retries and no paid fallback. Raw request archives contain complete issuer-page evidence and must stay private. After an uncertain outcome, preserve the original run directory. Count a started case without a received record explicitly. Verified per-case prediction records can be scored offline without resending their requests. A fresh replication has its own directory and accounting. An offline freeze or preflight makes no model calls.

The [blind verdicts](review/blind-judge-review.jsonl), [review comparison](review/blind-judge-review.agreement.json) and [adjudication](ADJUDICATION.md) are for post-run review. The runner accepts only the controls JSONL; the operator's preflight reads the label-free freeze. Pass `--sensitivity` to the same scorer to apply the three declared changes to an in-memory copy of the frozen primary key. A released key makes this dataset a development resource for later publicly informed work. A future claim about unseen cases will require a fresh, group-separated set.

For benchmark numeric fields, compare signed decimal values in a declared compatible unit only after validating entity, period, measure, currency and scale. The tolerance is absolute in the reference unit and includes its endpoints. Decimal strings preserve display precision. A basis-point change converts to percentage points. A relative percentage, a percentage level and a change in percentage points have different dimensions. No cross-currency conversion is inferred. A lookup of the right number in an unrelated period, or a correctly calculated proxy with the wrong definition, cannot pass. Missing input yields undetermined. An explicit exact unit requirement is recorded separately from economic equivalence. Text extraction and arithmetic validation cannot authenticate an accounting interpretation.
