# Contributing

Start with a reproducible issue. Financial-evidence issues need source URL and SHA-256, 1-based physical PDF page, accounting scope, period, units, the disputed claim and your proposed correction. A different valid citation is not automatically a model error.

Software changes should include a focused regression test, pass `npm test` and `npm run typecheck`, and preserve tenant isolation, exact raw archives and explicit paid-provider authorization. Do not add a paid fallback or silently fetch arbitrary URLs.

Source changes require a new lock and independent review. Do not update a hash just to make a failed check pass. Never submit credentials, private investigations, or issuer document bytes without applicable permission. Keep agent assessments and independent reviewer decisions separate.

Test fixtures must be labelled synthetic; they are not evidence of actual model performance. State exactly which tests were mocked, which used a live provider, and which were inspected in a browser.
