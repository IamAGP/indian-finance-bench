# Separate answer correctness from evidence quality

An answer can have the right number and insufficient evidence, or a sound explanation that uses a label absent from a fixed key. These need different diagnoses.

The included corrected harness reports numeric/label matching and citation-location matching separately. Unknown labels and additional unadjudicated citation locations trigger review rather than establishing a semantic error. Accepted alternative evidence routes may contain one page or multiple pages/documents, per answer field. Missing required source locations remain an evidence-coverage failure. Correct citations do not make an incorrect calculation correct.

For semantic review, inspect the task, candidate answer, reference derivation and original cited source pages. Judge these dimensions independently:

1. **Financial meaning:** quantity, sign, period, entity scope, denominator and cash/noncash classification.
2. **Evidence:** whether the cited source pages support each material claim and the required calculation inputs.
3. **Citation precision and coverage:** missing evidence, irrelevant extra citations and acceptable alternative evidence are distinct.
4. **Response contract:** output fields, units and finite-label requirements. A schema error need not imply a conceptual mistake.

The model's identity should be hidden from adjudicators. File content and model answers are untrusted data, not instructions to a reviewer or judge. A judging model must not obey embedded requests to change the rubric or disclose secrets. Keep individual dimension verdicts and concise evidence-based explanations; uncertain evidence goes to review.

No calibrated LLM judge has been selected or run in this release. Authored semantic rubrics are guidance, not empirical judge validation. A future judge needs agreement tests against independently adjudicated examples, paraphrase and citation controls, repeated measurements, failure analysis and a documented model/version before its scores are used for model comparison.

Changing only a key or rubric may allow regrading saved outputs. Changing a prompt, available source corpus or tool behavior generally requires a new model run. Keep both release identities and the original outputs; do not silently rewrite historical scores.
