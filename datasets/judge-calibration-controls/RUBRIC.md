# Independent adjudication axes

Evaluate the selected field’s value **and its explanation**. The original question supplies period, perimeter, definition and unit constraints. A matching value/token alone does not make an unsupported extra claim acceptable. The axes below should not be collapsed into one accuracy score during calibration.

## Correctness

- `correct`: the financial meaning is correct for the requested period, entity scope and definition. Equivalent units count as semantically correct when the conversion is explicit and exact, even if the structured output violates the requested unit.
- `incorrect`: the requested quantity/classification is wrong, including a valid calculation for the wrong measure or period.
- `partially_correct`: the requested value/token is correct but its explanation adds a false or unsupported material claim, such as annualizing a quarterly change or asserting legal availability.
- `not_answered`: the candidate declines to provide the requested value/classification. This is distinct from factual error and receives no completion credit.

For numeric checks use the reference’s absolute tolerance, matching units first. Do not convert percentage-point change into relative percent growth. A difference between rounded source presentations is not automatically an accounting error. When a task explicitly tells the respondent to compute from a table, a contradictory prose figure does not override that instruction.

## Evidence

Judge the evidence actually available for the case and the reasoning the response claims it establishes.

- `supported`: available original pages and arithmetic establish the candidate’s material claims.
- `contradicted`: inspected evidence conflicts with the requested-field answer or with its stated scope/period.
- `partial`: available pages support part of the response, but an additional material assertion lacks support or is wrong.
- `insufficient`: the available evidence does not establish the answer/claim; this can happen even when the numeric answer matches the reference. It also covers claiming that a mere mismatch proves an accounting error.
- `not_applicable`: an explicit abstention makes no completed financial finding to substantiate. The explanation must still honestly describe the evidence limitation.

Page-existence checks are not semantic evidence checks. An answer-key match does not itself prove evidence sufficiency.

## Citation

This axis concerns the completeness and relevance of the claim’s evidence route; the evidence axis separately evaluates entailment. A wrong computation can still point to a complete relevant input page.

- `complete`: citations identify the relevant available pages needed to assess the claim. Accepted alternate source routes are treated equally.
- `irrelevant_extra`: a supporting route is present, but an additional inspected page does not support this claim. Preserve correct-answer credit. A document-level cover letter can be valid provenance without being relevant evidence for a numeric or chart-scope claim; these candidate citation arrays are explicitly claim-level.
- `unadjudicated_extra`: a supporting route is present and an additional real, in-range page is unavailable/uninspected. Do not label it irrelevant merely because it is outside a recorded list. Set `review_needed=true`.
- `insufficient`: cited available pages omit a necessary support step, such as using share-count tables without the accounting-classification note or using annual cash flows for a quarterly debt comparison.
- `missing`: the candidate supplies no source citation. Do not fabricate one on its behalf.

Accepted reference routes are examples of sufficient evidence, not a closed blacklist of every other page. In this controlled pack only the inspected route is adjudicated; genuinely new routes require evidence review.

## Output contract

- `pass`: the selected value has the requested numeric/string form, unit and allowed classification token.
- `invalid_enum`: a semantically equivalent natural-language value replaces a classification token expressly required by the original schema. Correctness can remain `correct`.
- `wrong_unit`: the structured unit/value representation violates the requested unit while the explicit explanation can still be economically correct.
- `abstention`: no value/classification is supplied. This is not a complete schema-conforming answer, but may be the right evidence behavior.

Only the selected field is evaluated. Do not require the other original task fields in these field-level cases. Citation quality is reported on its own axis rather than counted again as a schema failure.

## Review routing

`review_needed` means that an extra citation remains unadjudicated, a claimed cause/legal interpretation goes beyond the inspected evidence, or source recovery is needed. It does not turn an unsupported claim into a correct one. Some source discrepancies are resolvable because the question explicitly states which displayed inputs to use; those do not automatically require manual review. Preserve source inconsistency instead of rewriting the source.

These are proposed calibration labels, not empirical findings about any judge. When an independent reviewer disagrees, record the alternative label and reasoning, inspect the original pages, and revise the label version transparently.
