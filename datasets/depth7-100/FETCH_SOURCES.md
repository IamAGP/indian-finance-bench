# Obtain sources separately

The source manifest lists issuer-controlled publication URLs, SHA256 PDF identities and physical page counts. No source bytes are included. Only obtain documents when you have permission under the publisher's terms; public access alone is not redistribution permission.

1. Work in a separate private source/cache directory outside this release package.
2. Open each manifest URL and download the complete original PDF over HTTPS. Do not substitute a search snippet, excerpt, or another period. URLs can move or publishers can replace files.
3. Compare its SHA256 with `sha256` using `shasum -a 256 file.pdf` (macOS) or `sha256sum file.pdf` (Linux). On mismatch, stop for that source and record the mismatch; never silently update the release identity.
4. Check physical page count with a PDF parser and visually inspect cited pages, especially tables. References are 1-based physical PDF page numbers, not printed report folios.
5. Use the matching versioned harness/extraction policy for evaluation. `pages_sha256`, where present, pins the original extraction bytes; matching the PDF alone does not reproduce extraction whitespace or order. This package does not include those third-party extraction bytes or enough machinery to claim a complete evaluator reproduction automatically.
6. Record retrieval failures and authorized replacement provenance separately. Never put credentials, signed URLs, raw agent runs, rendered pages or complete extracted filing text into this public record package.
