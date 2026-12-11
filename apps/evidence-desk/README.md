# Evidence Desk

A financial investigation workspace maintained by **Adithya Giridharan**, developed with AI assistance. Ask questions over selected Indian issuer filings, inspect original pages, trace calculations, and attach your own assessment to each finding.

This release makes evidence inspectable. It does not guarantee financial correctness or claim that model assessments have been independently certified. The benchmark and product are separate artifacts: no benchmark answer key is provided to the investigation agent.

The current curated workspace contains eleven filings and 321 complete PDF pages across nine issuers, including paired Paytm periods, Vedanta results/presentation, and short eClerx, CEAT and Page Industries disclosures. This is a bounded corpus; it does not search the whole market.

## Start locally

Requirements: Node.js 22.13 or later, Python 3.11 or later, and a modern browser. The lockfile pins JavaScript dependencies. No paid model call is needed to install, validate sources, run tests, or inspect documents.

```sh
npm ci
python3 -m venv .venv
.venv/bin/pip install -r scripts/requirements-sources.txt
.venv/bin/python scripts/prepare-sources.py --build --download
.venv/bin/python scripts/prepare-sources.py
node scripts/setup-local-db.mjs
npm test
.venv/bin/python -m unittest discover -s tests -p 'test_source*.py'
npm run typecheck
npm run dev
```

Open the printed loopback URL and sign in through `/signin-with-chatgpt?return_to=/`. Local sign-in is an emulated local identity, not production authentication. The server binds to loopback. Do not expose the local development server as a public service.

Source acquisition is explicit and bounded to locked issuer URLs. It verifies exact PDF bytes, physical page counts and every page's extracted-text hash, then renders complete pages. If the issuer changes or removes a PDF, the command fails instead of silently accepting different evidence. Supply matching originals with `--input-dir /path/to/pdfs` (files named `<source-id>.pdf`) if you already lawfully have them. No sibling benchmark checkout or private cache is required. Source documents retain their originating rights; the MIT software license does not cover them.

The clean source archive does not contain PDFs, page text, images, private records, hosted project IDs, or credentials. Full tests and the app require source preparation first. Keep generated corpus files out of any public repository unless the relevant rights are established.

## Enable investigation deliberately

Without credentials, source inspection remains available and new agent investigations are disabled. To enable the exact free Tinker adapter in a private local workspace, create ignored `.dev.vars`:

```dotenv
DESK_LIVE_ENABLED=true
TINKER_API_KEY=your-own-key
```

The app accepts only `thinkingmachines/Inkling-2-Mini:peft:65536:free` for this adapter and has no paid fallback. Provider availability and limits can change; check the provider before enabling it. Tests mock provider responses and make no model calls. OpenAI operation is not enabled in the server; the lower-level adapter requires an explicit budget reservation callback.

## Inspect, challenge and retain

- Select up to three filings, ask a question, and keep the tab open while steps run.
- Inspect original pages or search the filing's extracted text. Text search cannot recover image-only chart labels.
- Read agent findings separately from reviewer annotations. A completed run can still contain unsupported or conflicting findings.
- Open saved investigations; full details load on demand. Follow-up questions retain the prior conversation, but evidence must be inspected again by the agent.
- Export an attributed Markdown report, structured JSON or the exact API archive. Raw exports may contain large page-image payloads and sensitive user questions; review before sharing.

Per-question limits: 16 provider responses, 48 tool calls, four unique page images, ten active minutes. Per user: one active investigation, 100 saved investigations. Up to ten questions per investigation. Closing the browser pauses orchestration after the current request. Cancellation preserves captured work; an already-sent provider request can finish.

## Hosting and security

This application uses React/Vinext and Cloudflare Workers with D1/R2 through ChatGPT Sites. The included hosting manifest has no project identity. A new deployment needs its own Site identity and storage bindings; do not reuse someone else's live project. Sites supplies the trusted authenticated-user header. Publicly exposing the Worker without a trusted authentication gateway would invalidate that security boundary.

Owned runs and reviews are isolated by user ID. Original source routes require authentication. API mutations require same-origin requests. Source text is treated as untrusted input; it cannot add tools or change model configuration. Citations prove that a page exists and was inspected, not that it semantically supports a claim.

## Reproduce and contribute

`npm test` covers engine/tool boundaries, arithmetic, raw-archive recovery, owner isolation, reviews, reports and source-search contracts. `npm run typecheck` checks TypeScript. `npm run build` builds the local application. Mocked tests are not target-model evaluation results.

Report a problem with the exact software version, source ID/hash, physical PDF page, expected behavior and observed behavior. For financial disagreements, include the units, period, entity scope and supporting evidence. Do not include API keys, private user records or unnecessary third-party source bytes.

Owned application code is MIT licensed; see `NOTICE` for exclusions and vendored licenses. See `CITATION.cff` for maintainer attribution. AI-authored code and AI cross-review are disclosed; human financial-expert review remains a separate stage.

## Review queue and editorial starters

The owner-scoped review queue covers findings across saved investigations, with pagination and separate filters for unreviewed findings, reviewer verdicts and evidence flags. A flag indicates missing citations or agent-reported unsupported/conflicting evidence, never an independent expert judgment. Citation buttons inspect original pages; “Review this finding” opens the specific saved claim.

Five source-grounded editorial questions help start investigations. “Prepare question” selects the relevant filing and fills the composer without calling a model. These are editorial examples, not completed agent runs or verified answers.

## Dependency maintenance in 0.3.1

React/RSC, Next, Vinext/Vite, Zod and the worker toolchain are pinned to patched versions. Narrow overrides use sharp 0.35.6 under Miniflare and fflate 0.7.5 under Satori. These address published upstream advisories; they do not constitute a security certification. Run `npm audit` on the lockfile when adopting the app because advisories change. The clean install, 60 TypeScript tests, typecheck and production build passed on the release host.

Official references: [React RSC advisory](https://github.com/advisories/GHSA-xqc2-xf4c-x3h3), [Next image-generation advisory](https://github.com/advisories/GHSA-vcvr-r3jv-pc5j), [Zod advisory](https://github.com/advisories/GHSA-mrhx-c7xc-m3w5), [fflate advisory](https://github.com/advisories/GHSA-px8p-9vwx-vf98), [Vinext upstream](https://github.com/cloudflare/vinext).

## Reviewer workflow in 0.3.3

A reviewer can record a verdict, issue categories, a proposed correction and an evidence note without changing the original agent answer. The form keeps drafts while switching between Findings, Activity and Review. Saving checks the revision that was opened; a stale form cannot silently overwrite a newer annotation. Compare the saved version with the draft before choosing what to keep. Reviewer credentials are not verified by this application.

The [reviewer guide](docs/REVIEWER_GUIDE.md) explains evidence inspection, corrections and exports. The [20-minute pilot](docs/EXPERT_PILOT.md) gives a finance reviewer four concrete cases to inspect using saved records, without a new model call.

Exact API exports check every expected exchange and verify SHA-256 where an archive key contains a digest. Missing objects, malformed records and digest mismatches make the export explicitly incomplete. Older archives without a stored digest remain readable with `no_stored_digest`; that status is not integrity verification. Unicode-safe chunking preserves characters when fallback archives are stored in SQLite.

The semantic judge is a separate experimental library and finite CLI pilot. It is not wired into production acceptance, reviewer verdicts or benchmark scores. See [judge methods and results](docs/JUDGE_PILOT_2026-12-10.md). Automated tests, AI cross-review and a small control study do not replace human financial review. Hosted sign-in and visual layout have not been verified through a connected browser for this release.

## Recovery and draft preservation in 0.3.4

Review drafts now survive Review queue navigation and switching saved investigations within the same page. An explicit discard control removes them; full page reload still clears unsaved drafts. A delayed question-submission response preserves text entered after submission.

Recovery verifies the SHA-256 of content-addressed provider archives before using either pending database chunks or object-storage bytes. Corrupt records stay available for diagnosis, are not replayed or re-archived, and do not trigger a replacement provider request. Legacy records without a stored digest retain their explicit unverified status.

These changes were reproduced and tested with local handler/React fixtures. They do not establish hosted sign-in or visual-browser acceptance, which remains unverified.

## Captured source provenance in 0.3.5

New investigations capture the selected filing metadata, PDF digest, prepared page-text digests and image digests. Saved source labels and exports use that captured identity. Opening a review-queue citation first loads its originating investigation and verifies that the finding still cites that page.

Resuming an investigation or inspecting scoped evidence checks the prepared corpus against the captured identity. Changed or unavailable evidence stops execution or inspection with an explicit message. Original image bytes are checked before provider delivery and before serving a scoped page. The snapshot identifies evidence; it does not retain every historical source version or guarantee that an external issuer URL stays unchanged.

Older investigations without a captured identity remain readable, reviewable, exportable and cancellable, with an explicit unverified status. They cannot resume with today's sources; start a new investigation instead. No historical identity is invented or backfilled. This change makes no new model calls and adds no automated semantic judgment.

## Legacy follow-up guidance in 0.3.6

The follow-up composer now stays disabled when a saved investigation lacks a usable captured source identity. It explains how to start a new investigation with current filings instead of suggesting that an unavailable follow-up is grounded in evidence. Form submission and the keyboard shortcut share the same guard. Existing findings, review annotations and exports remain available; server-side source verification remains authoritative.

A fresh browser tab with an existing authenticated session was verified on the deployed 0.3.5 workspace on 11 December 2026 using Safari. The pass checked the eleven-source listing, original-page image and text, filing search, editorial question preparation without a model call, review-queue navigation to the originating investigation, legacy evidence rejection, reading an existing reviewer note and the desktop layout. The older browser-validation statements above describe those releases' checks at the time.

This browser pass did not test signing in from a signed-out session, saving a review, downloading an export, mobile layout or a new model execution. The follow-up change has separate DOM regressions covering keyboard/direct form guards, the transition to a new investigation, review saving and all three export requests. Mocked execution tests do not establish model-answer quality.
