# Security boundary

The hosted application relies on a trusted Sites gateway to supply authenticated identity. Never deploy the Worker on a public origin that accepts client-supplied `oai-authenticated-user-id` headers without a verified gateway. Local authentication is only for loopback development.

Report security problems privately to the project maintainer before public disclosure. Do not include secrets or another user's data in public issues. Preserve evidence of the problem with minimal redacted requests and affected software versions.

Known limits: no independent penetration test, no external-user load certification, no guarantee that model prose is correct. Source instructions are untrusted data. Original-page inspection and separate reviewer verdicts support auditing; they are not automated semantic certification.
