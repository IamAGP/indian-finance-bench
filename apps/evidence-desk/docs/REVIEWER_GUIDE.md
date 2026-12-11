# Review a saved finding

Start in **Saved** and open a **Completed** investigation in your signed-in workspace. Inspecting its evidence, saving a review and exporting it require no model call. Opening a running investigation can resume model work. Saved records belong to the account that created them. If your list is empty, an existing readable report and its original filing can also be reviewed using the [offline pilot worksheet](EXPERT_PILOT.md).

Evidence Desk contains 11 fixed issuer PDFs with 321 physical pages. Each investigation uses its own selection from that library. The workspace searches those filings and has no arbitrary document upload or live market browser. [Source inventory](../data/sources.json)

## Check one claim

1. In **Findings**, read the question for the relevant turn. For a follow-up, also read the earlier question that defines the comparison. Pick **Review finding** or **Edit review** under the claim. To find claims across investigations, use **Review queue** and its **Show findings** filter. **Evidence flags** selects claims with no citation or with an unsupported or conflicting agent assessment.
2. Open the citation and inspect **Original**. On wide screens the first cited page opens alongside the review. On narrow screens select the citation, then dismiss the viewer to return to your draft. Record the physical PDF page, table or chart label, entity, period and unit. **Text** and **Find within this filing** can locate a row. Check its headings, signs and footnotes on the original page. **Document fingerprint** identifies the PDF revision.
3. Expand **Linked calculations** when present. Match each input to the cited row or chart. Independently recompute the result and check whether the denominator, subtotal and reporting basis answer the question. **Activity** shows the recorded tool steps. You can switch between Findings, Activity and Review, open the Review queue, or visit another saved investigation and return to your draft.
4. Set **Reviewer verdict** using the table below. Open **Show issues and proposed correction** if the fields are collapsed. Select each applicable issue type. Put the replacement wording or corrected equation in **Proposed correction**. In **Reviewer note**, identify exactly what the source establishes and what remains uncertain. Select **Save review** and look for **Review saved**. Saving can move a finding outside the current filter. **All findings** includes it again.

| Reviewer verdict | When to use it |
| --- | --- |
| Supported | The pages and any recalculation support the full claim, including its qualifications. A bounded statement that evidence is insufficient can be supported when it accurately describes what the inspected sources permit. |
| Needs revision | A specific correction preserves the main conclusion. Identify the error and give the corrected statement, basis or page. |
| Unsupported | The central proposition conflicts with the evidence or the available pages cannot establish it. Say which applies. Describe any additional evidence needed. |

**Agent** is the assessment produced during the investigation. **Reviewer verdict** records the judgment entered for that claim. The application does not verify professional credentials. The experimental semantic judge runs separately from production review. Neither the pilot nor a save changes the original claim.

<details>
<summary>Worked correction from the HUL trial (read after an independent review)</summary>

**Reviewer note** — On physical page 16, consolidated profit before exceptional items and tax is ₹3,500 crore for March 2025 and ₹3,341 crore for March 2024. That subtotal already includes the equity-accounted investee. The proposed bridge deducts the investee loss twice.

**Proposed correction** — The bridge from the post-investee subtotal is ₹159 crore − ₹216 crore − ₹29 crore = −₹86 crore. Consolidated profit for the quarter fell from ₹2,561 crore to ₹2,475 crore. In **Sources**, open the HUL filing with **Inspect filing** and select page 16 to reproduce the check. [HUL original results, physical page 16](https://www.hul.co.in/files/hul-mq25-results.pdf#page=16)

</details>

## If another tab saves first

Choose **Compare saved review**. The latest saved annotation appears alongside your draft. **Use saved review** replaces your local edits. **Keep my draft** retains them, lets you reconcile any differences and requires another **Save review**. An edited row stays visible while a change in its verdict moves it outside your filter. A clean editor shows refreshed annotations from the saved investigation. An **Unsaved draft** stays in page memory, keyed to its investigation and finding, and keeps the version you began editing. **Discard draft** explicitly removes it. Save before reloading the entire page, closing the tab or signing out; unsaved drafts are not stored on the server or disk.

## Keep a reproducible record

Open **Export** in the investigation. **Readable report (.md)** contains the question, claim ID, original assessment, reviewer annotation, source links, physical pages and PDF hashes. **Investigation record (.json)** contains structured findings, reviews, calculations and activity. Reopen **Saved** and check the claim or annotation timestamp if a save was interrupted.

**Exact API archive (.ndjson)** contains recorded provider exchanges and may contain original page-image bytes. Check its last line for `"type":"export_complete"` and `"complete":true`. If the final line is missing, the download cannot establish completeness. For `"complete":false`, inspect `failedArchives`, `requestOnlyArchives` and affected turn and provider-step IDs. A request-only record has no captured response. On individual exchanges, `contentIntegrity` is `sha256_verified` when the stored digest matches, or `no_stored_digest` for an older record without one. A digest mismatch produces an archive error and an incomplete export. Retain the partial file and retry **Exact API archive** from the same saved investigation. Re-exporting reads saved work. Persistent gaps belong in the review record. Archive completeness describes capture of the recorded model exchanges, independently of the financial verdict.
