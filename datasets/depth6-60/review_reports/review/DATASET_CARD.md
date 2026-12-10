# Indian Finance Bench — Financial evidence boundaries

Maintainer: Adithya Giridharan. This is an AI-assisted development collection for researching financial evidence use, with source-based independent AI review. It is not a human-expert-certified dataset or a private test set.

## Purpose

Evaluate whether an assistant can keep financial measurements on compatible bases, identify the right reporting entity and period, calculate from disclosed figures, and state what the supplied evidence does not establish. The companion Evidence Desk lets a reviewer inspect original pages, calculations, source fingerprints and saved investigations.

The tranche covers Vedanta, JSW Energy, PNB Housing Finance, Shriram Finance, Muthoot Finance, One97 Communications/Paytm, Vodafone Idea, eClerx, CEAT and Page Industries. These extend company coverage beyond the previous published catalog. Company novelty and reasoning novelty are different claims.

## Construction and review

Authors worked from complete official issuer documents. Public question packets and source hashes were frozen separately from answer keys. A different AI reviewer solved from the public questions and sources before opening the key, sealed its answers, and then compared results. Revisions and replacement tasks retain separate provenance. Re-solving a correction after seeing an earlier answer is disclosed; it is not called a fresh fully blind experiment.

Checks include physical PDF page identity, scope, signs, unit conversion, arithmetic, rounding, finite answer labels and sufficient evidence sets. Visual inspection supplements extracted text, particularly for charts and grouped tables. Neither review by another AI nor reference self-tests establish expert certification or empirical model performance.

Four original drafts were replaced for repetition or disconnected reasoning. Six credit tasks were corrected or clarified, including a JSW borrowing-scope error. Two Paytm prompts were clarified. Alternative supporting page routes are explicit per answer field. Frozen drafts and independent-answer seals remain unchanged in the private working record.

## Evaluation boundaries

- Numeric answers use recorded units and absolute tolerances; integer requirements are explicit when applicable.
- Classification questions ask for a finite label. Their accompanying explanations have review guidance, but an LLM semantic judge has not been calibrated or executed for this tranche.
- A citation-set match is a reproducible reference check, not an independent semantic proof that any cited page entails the claim. Report value and evidence outcomes separately; investigate valid alternative routes before changing a key.
- Reference submissions exercise the grader and key consistency; they are not model results.
- All released tasks are public development examples. Shared company/event groups should remain together in any future split. There is no contamination-free holdout claim.

## Coverage limitations

These are predominantly guided diagnostic financial questions. Many specify a metric, period, definition or calculation. They should not be presented as measuring unconstrained analyst investigations. Some classification answers are cued by prompt wording; numerical and evidence performance should be reported separately.

Multiple listed documents do not imply multiple indispensable sources. Later comparative disclosures sometimes reproduce earlier values. This tranche does not claim a certified number of logically necessary multi-document tasks. It includes both potentially distinct failure cases and useful extensions of mechanisms already present in the benchmark.

Official sources can themselves contain rounding differences or inconsistent disclosures. Tasks preserve unexplained residuals and distinguish a discrepancy from proof of issuer error. Conclusions are restricted to each frozen question's date, entity and source boundary.

## Reproduction and source rights

The public records package contains authored questions, answers, derivations, review notes, official source URLs and file hashes. It excludes issuer PDFs, extracted filing text, page images, model responses, API keys/credentials and private user annotations. Fetch originals from their publishers under applicable terms and verify SHA-256 before using physical page citations. No source redistribution permission is inferred from public accessibility.

A records-only package is not a complete evaluation runtime: obtain the matching versioned harness and reconstruct authorized exact sources before full evaluation. The package manifest fixes input and output hashes. A changed official file must be investigated rather than silently accepted.

## Attribution and license

Newly authored questions, answer annotations, derivations and original review prose in this tranche are offered under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), with attribution to Adithya Giridharan. This applies only to rights held in those contributions. Issuer documents and their content retain their own rights. Software and dependencies have separate licenses. No historical dataset or third-party artifact is relicensed by this notice.

Suggested citation: Adithya Giridharan. Indian Finance Bench: Financial evidence boundaries, depth6 development tranche. 2026. AI-assisted authoring and independent AI review; human expert review pending.
