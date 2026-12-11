# Release 0.3.5 — source provenance and Unicode records

Evidence Desk captures source metadata and text/image digests when a new investigation is created. Scoped inspection and continued execution reject changed evidence. Review-queue citations load the originating run, and saved source labels/exports use captured metadata. Legacy records remain accessible and explicitly unverified; start a new run instead of continuing them against current sources. No historical versions are invented.

The Python harness now splits JSONL records on newline instead of treating valid Unicode string characters as record delimiters. Strict duplicate-key, finite-number and size validation remains unchanged.

Validation: 115 application tests, type checking and production build passed locally. Harness: 54 passed with one existing optional visual dependency skip. These tests do not establish model quality, financial correctness or semantic judge calibration. The baseline catalog and its scores are unchanged.

# Public software release 0.3.4 · 11 December 2026

Review drafts now survive Review queue navigation and switching between saved investigations within the same page. They remain isolated by investigation and finding, retain their concurrency revision, and are removed only by a confirmed save or explicit discard. Full page reload still clears unsaved drafts. A delayed submission response no longer erases composer text entered after the request began.

Recovery now verifies content-addressed provider bytes before replaying either database chunks or object-storage records. A corrupt record returns an explicit error, preserves its bytes for diagnosis, and cannot trigger a replacement provider request. The same integrity implementation protects raw exports and re-archiving. Legacy records without a recorded digest remain explicitly unverified.

Validation: the original failing React/handler reproductions were confirmed before patching; all 99 application tests, TypeScript and the production build pass locally. The hosted owner-private deployment succeeded. Hosted sign-in and visual browser acceptance remain unverified. Current CI status is attached to the release commit. No new model calls or benchmark/source/archive mutations were needed for these software fixes.

---

# Public software release 0.3.3 · 11 December 2026

Reviewers can now record issue categories, proposed corrections and notes while keeping the original agent answer intact. Revision checks prevent stale saves from silently replacing newer annotations, and unsaved drafts survive navigation within an investigation. [Reviewer guide](apps/evidence-desk/docs/REVIEWER_GUIDE.md) · [Finance review pilot](apps/evidence-desk/docs/EXPERT_PILOT.md)

Raw API exports report missing expected exchanges and verify content-addressed objects against SHA-256. Unicode-safe fallback storage preserves characters across SQLite chunks. All 90 retained provider objects passed independent digest checks; legacy objects without digests are explicitly labeled.

A separate 24-case semantic-judge study completed. All responses passed the structured contract. On the twelve held-out candidates, review routing matched all twelve provisional AI labels, but complete multi-axis agreement was six of twelve. The study uses only three held-out question families. It does not calibrate production financial accuracy, and the judge does not automatically approve findings or alter benchmark scores. [Pilot methods and results](apps/evidence-desk/docs/JUDGE_PILOT_2026-12-10.md) · [Offline scorer and published controls](apps/evidence-desk/docs/judge-pilot/README.md)

Validation: 90 application tests, 14 source/provenance tests, TypeScript, a production build, independent source reconstruction, clean-package installation and build, and reproducible code-only archives. Hosted sign-in and visual layout remain unverified because the browser access host was unavailable.

The hosted app remains owner-private. The open-source code is available for local use and self-hosting. No benchmark tasks, gold references, original source files or S3 archives changed in this software release.

Source download failures identify the filing and HTTP status without printing remote response text. The URL, redirect restrictions and checksum requirements remain unchanged.

Cross-environment verification found one different WebP digest on ICICI physical page 57 while the original PDFs, extracted text, source metadata and the other ten inspected page images matched the study record. CI now explicitly validates the rebuilt corpus and reproduces the saved scores. The default pilot validator and live-replication preflight still demand the exact historical image/request bytes. Rebuilt-corpus validation reports every image mismatch; it does not establish visual equivalence or reproduce the historical model inputs.

---

# Public software release 0.3.2 · 10 December 2026

Evidence Desk follow-ups now retain bounded findings, calculations, citations and reviewer notes. Provider-declared incomplete responses cannot execute tools or publish findings. Supported/conflicting findings cannot use uncited calculations as supporting provenance. Source inspection and keyboard navigation fixes keep the physical-page field, dialog focus and investigation tabs consistent.

The [ten-question live product trial](apps/evidence-desk/docs/TRIAL_2026-12-10.md) completed 90 actual free-model exchanges through the local HTTP application. Seven questions were fully answered; three were partly correct. Four cases had no remaining issue across the full review rubric. The report records errors, original-page image checks and a review-rubric adjudication. It is AI review of a small purposive sample, not human certification or general model accuracy.

Validation: 71 application tests, TypeScript, dependency audit (zero reported vulnerabilities), local persistence/review/export roundtrips and verified complete provider archives. Hosted browser access was unavailable. Fresh GitHub CI status is reported on the commit; issuer downloads can fail independently of local tests. No benchmark tasks, gold references, original source files or S3 archives were changed.

---

# Public software release 0.3.1 · 10 December 2026

Created and maintained by Adithya Giridharan. The software version is separate from the task-library catalog version, 2.1.0rc4.

## Benchmark records

- Complete public question catalog: 2,295 tasks, including 1,775 text and 520 raw-page visual tasks. Historical review status is mixed; this release does not claim a fresh independent re-audit of all historical keys.
- Reviewed public reference subsets: 160 tasks, 503 answer fields and 349 explicit numeric derivations. Source originals and extraction artifacts are obtained separately.
- Latest batch: 100 tasks, 277 fields, 19 companies and 19 complete reports. Independent AI reviewers solved the original prompts before key access, then separately re-solved revised prompts before reading revised keys. Exact final acceptance hashes and review limits accompany the records.
- Judge development controls: 40 synthetic candidate responses anchored to real source material, with separate expected labels and independent AI review. They are not actual model responses or measured judge agreement.

## Corrections found during review

An APL Apollo contribution claim was initially marked indeterminate. The current segment contribution places an upper bound on its possible increase; that bound is too small to explain half of the reported overall increase. The revised verdict records that constraint.

An Ipca transaction task initially conflated a directly reported carrying value with a mechanically reconstructed amount. The two source disclosures do not reconcile. The corrected task asks for both amounts and their discrepancy, and distinguishes a pending sale from a completed disposal.

Operating EBITDA and revenue questions now specify the intended denominator or reporting measure where multiple plausible measures appeared in the source. Field-specific alternative citation routes were added when the source supported them. A schema description that exposed the dates needed for a transaction calculation was rewritten.

## Evidence Desk

The application includes an owner-scoped review queue, separate finding/evidence review states, five editorial starter investigations, and an authenticated source workspace covering 11 filings and 321 pages. Reviewers can inspect cited original pages, findings, calculations and saved runs. Starters do not make a model call until an investigation is explicitly submitted to a configured provider.

Dependency updates address published upstream advisories. Clean Linux CI installs dependencies, fetches the pinned official sources, verifies source identities, runs application and harness tests, type-checks and builds the application. Local HTTP checks cover authentication, origin rejection, source hashes and disabled-provider behavior. These checks do not constitute a security certification or a fresh manual browser walkthrough.

## Interpretation limits

The new 100 tasks each use one report. Many provide formulas, and four transaction cases are intentionally thinner calibration examples. Raw-page input labels describe access, not proven visual indispensability. All review in this release is AI-assisted; human financial-expert certification, new solving-model evaluation and empirical semantic-judge calibration remain pending. Public references are development material with no hidden-test or contamination-resistance claim.

The hosted investigation workspace remains maintainer-private. The application source is available for self-hosting; the public task library is independently accessible. Original filings, extracted text, page images, credentials and private user investigations are excluded from this repository's redistribution grant.
