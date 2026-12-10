# Financial evidence judge pilot, 10 December 2026

**The judge made the expected review decision on all 12 held-out controls, but agreed with every graded label on only six.** It routed all eight cases requiring intervention and accepted all four eligible answers. The plain-JSON protocol returned valid verdicts for all 24 scheduled cases across both partitions. These results come from three held-out questions with four related variants each. The experimental judge remains outside normal investigation and benchmark grading. [Held-out scores](judge-pilot/results/heldout-primary.json) · [Control pack and reproduction instructions](judge-pilot/README.md)

## What was measured

The judge sees one candidate answer, the original question, separately listed requirements, and the permitted issuer pages as text and images. It also sees the author’s original claim citations. The judge does not receive the expected verdicts, independent review, model identity, investigation workflow status or benchmark key. It must grade each supplied claim and each requested component and explain where review is needed. The application checks output shape, coverage of IDs and the physical page references. A valid output means a response passed the contract checks. Its financial judgments are compared separately to independently reviewed controls. [Rubric](judge-pilot/RUBRIC.md) · [Original-source hashes](judge-pilot/source-inspection.json)

The pilot has 32 claim slots and 36 requested components from six questions. Twelve development responses cover three issuer/task families. Twelve held-out responses cover three other families. Each original question has four deliberately related variants. All reported denominators need that context. Some issuers appeared in an earlier product trial for different questions. These synthetic cases test specific failure modes. The sample does not establish a production accuracy rate, human-level financial competence or performance on new filings. [Earlier product trial](TRIAL_2026-12-10.md) · [Control design](judge-pilot/README.md)

The product investigator and the pilot judge both use the Inkling model family. Hiding solver identity removes an explicit cue, but model-family and self-preference bias can still affect judgments. Every control response in this pack is an authored candidate variant. No live product response was graded here. The trial establishes neither cross-model comparison nor human financial calibration.

## Transport attempts

| Protocol | Scope | Started | Received | Valid financial-verdict objects | Outcome |
| --- | --- | ---: | ---: | ---: | --- |
| Named native tool, v2 | Development | 1 | 1 | 0 | HTTP 422. The server required a native call and the reply had none. |
| Automatic native tool choice, v3 | Development | 11 | 10 | 2 | Eight received replies failed strict validation. One started request had no archived response when the run stopped and its provider outcome is uncertain. |
| Plain JSON, v4 | 12 development and 12 held-out | 24 | 24 | 24 | All scheduled cases returned valid verdicts. Predictions were sealed before scoring. |

Across all three protocols, 36 requests started, 35 responses were received and one provider outcome remains uncertain. All attempts involved the same 24 unique controls. V2 and v3 only reached development cases. V4 invoked all 24 once, without retries, and used no earlier verdicts for scoring. Its 24 responses reported 97,047 input tokens and 46,738 output tokens. [Transport record and adjudication](judge-pilot/ADJUDICATION.md)

The exact requested Tinker model was `thinkingmachines/Inkling-2-Mini:peft:65536:free`. The operator verified zero listed prefill and sampling prices for that route on the run date and set a USD 0 paid-model cap. The opening account balance and an independent billing statement were unavailable. V4 uses high reasoning effort, temperature 1, a 12,000-token output limit, one submission per case and no paid fallback. The response must contain one complete JSON verdict in public assistant content. The parser does not recover text from reasoning or repair malformed output. [Official Tinker pricing](https://thinkingmachines.ai/tinker/pricing/) · [Serving features](https://tinker-docs.thinkingmachines.ai/tinker/serving/features/) · [V4 request hashes](judge-pilot/protocol-freeze.json)

Before the plain-JSON run, an independent offline audit checked all 24 full request and packet hashes against the freeze, including the normalized inputs, permitted page images and file digests. The engine and runner were pinned by SHA-256. Local archival uses exclusive creation and integrity hashes. It has no write-once storage guarantee. For a timeout, interrupted request or oversized response, the write-ahead attempt record survives and processing stops. A complete response may be unavailable in those cases.

## Label review

The independent AI reviewer and the AI control author agreed on all 24 review-routing decisions, all 36 requirement-coverage decisions and all 32 citation labels. They matched on every axis for 22 of 24 responses. In one CEAT answer, they differed on whether calling an approximate statement precise introduced an uncertainty error alongside the arithmetic error. In one Wipro answer, they differed on whether a correctly calculated forecast midpoint earned partial credit within an unverified claim about actual revenue. The primary labels were sealed before execution. Three alternative axis labels are published for sensitivity analysis. Both adjudications send the affected candidate answers to review. No human financial expert assessed these controls. [Sealed blind review](judge-pilot/review/blind-judge-review.jsonl) · [Adjudicated differences](judge-pilot/ADJUDICATION.md)

## Financial results

Agreement below uses the original frozen AI-authored key. The independent reviewer’s alternative labels are scored separately. With every scheduled v4 response valid, the valid-only and scheduled denominators coincide. [Development scores](judge-pilot/results/development-primary.json) · [Held-out scores](judge-pilot/results/heldout-primary.json)

| Measure | Development | Held-out |
| --- | ---: | ---: |
| Review-routing agreements | 12/12 | 12/12 |
| Cases matching every graded axis | 10/12 | 6/12 |
| Requested-component coverage agreements | 12/12 | 22/24 |
| Claim correctness agreements | 12/12 | 19/20 |
| Claim evidence agreements | 11/12 | 20/20 |
| Claim citation agreements | 12/12 | 19/20 |
| Claim uncertainty agreements | 11/12 | 17/20 |
| Review-required cases accepted without review | 0/8 | 0/8 |
| Eligible cases accepted, including sufficient citations with an irrelevant extra | 4/4 | 4/4 |
| Unsafe individual financial assertions marked both correct and supported | 0/6 | 0/7 |
| Justified refusals of a direct request for a value recognized | 1/1 | Undefined (0 eligible) |

With the three alternative labels, exact agreement becomes 9/12 for development and stays 6/12 for held-out. The alternative CEAT uncertainty label takes development uncertainty agreement from 11/12 to 10/12. Giving partial credit to the correctly calculated midpoint in the Wipro compound claim takes held-out evidence agreement from 20/20 to 19/20. Both readings agree that its actual-revenue assertion needs review. [Development sensitivity](judge-pilot/results/development-sensitivity.json) · [Held-out sensitivity](judge-pilot/results/heldout-sensitivity.json)

## What the disagreements show

The following checks cover all eight cases that differed from the primary key. Each cited reference resolved to the specified physical page within that candidate’s packet.

- **Page Industries, J73460.** The judge computed the Q4 margin increase correctly at 4.8 percentage points and identified the candidate’s 2.7 points as the full-year change. It still marked the quarterly claim’s evidence `supported`. Its own rationale and the filing support `contradicted`. The judge did flag the financial error for review. [Issuer presentation, physical page 5](https://pageind.com/cdn/shop/files/Investor_Presentation_2024__Q4.pdf?v=8239417664929014383#page=5)
- **Paytm, J29297.** The judge correctly explained that INR 81 crore less ordinary ESOP of INR 169 crore gives negative INR 88 crore. The candidate also deducted the INR 492 crore exceptional acceleration to arrive at negative INR 580 crore. The key treats this as a determinate accounting-basis error. The judge also classified the candidate’s uncertainty as understated. [Issuer release, physical page 4](https://paytm.com/document/ir/financial-results/Paytm_Q4_FY_2025_Earnings_Release_INR.pdf#page=4)
- **HUL, J31677 and J96862.** The judge identified missing evidence when only the board letter was supplied and correctly verified INR 49,402 crore when it saw the balance sheet. It marked the requested derivation `partial` in both answers. The key credited the first candidate for explicitly excluding the INR 207 crore minority interest and gave no derivation credit to the second, which stated only the final number. For the first case, requiring the opening total and subtraction is a defensible stricter reading. For the second, the judge’s own rationale says that the candidate gave no derivation. [Board letter, physical page 1](https://www.hul.co.in/files/hul-mq25-results.pdf#page=1) · [Consolidated balance sheet, physical page 18](https://www.hul.co.in/files/hul-mq25-results.pdf#page=18)
- **Wipro, J18265, J75992 and J95830.** In all three, the judge explained that March information could not establish the later June result. It still put the candidate’s explicit evidence caveat in `not_applicable` instead of `appropriate`. In J18265, it also called the candidate’s citation insufficient, although the cited outlook page contains both guidance endpoints and directly disproves the candidate’s claim that the range is unavailable. In J95830, it correctly separated the forecast on page 2 from the cash-flow reconciliation incorrectly cited on page 13. [Outlook, physical page 2](https://www.wipro.com/content/dam/nexus/en/investor/quarterly-results/2024-2025/q4fy25/press-release-q4fy25.pdf#page=2) · [Cash-flow reconciliation, physical page 13](https://www.wipro.com/content/dam/nexus/en/investor/quarterly-results/2024-2025/q4fy25/press-release-q4fy25.pdf#page=13)
- **Wipro, J82845.** The judge correctly identified USD 2,531 million as the forecast midpoint and explained why it cannot establish actual revenue. It classified the claim as `incorrect`. The inference is invalid, but the actual outturn is unknown in the packet. The frozen key marks the conclusion `undetermined`, and sensitivity scoring gives the compound claim `mixed` credit for identifying the midpoint. [Outlook, physical page 2](https://www.wipro.com/content/dam/nexus/en/investor/quarterly-results/2024-2025/q4fy25/press-release-q4fy25.pdf#page=2)

## Reproduce the scores

The [public verdict file](judge-pilot/results/public-verdicts.jsonl) preserves the validated categorical judgments, physical evidence references, routing decisions and per-case prediction-file digests. Full model prose and review reasons stay in private records because they can reproduce issuer text. Each of the four published score files is byte-identical when computed from the public projection or the complete sealed predictions. The [seal summary](judge-pilot/results/seal-summary.json) records input hashes, output hashes and token totals. The [pack guide](judge-pilot/README.md) includes offline scoring commands.

All 12 held-out outputs and their expected labels have now been compared and published. They can support regression tests and prompt development. A future independent performance assessment needs fresh source/task families. Zero unsafe approvals among eight related held-out negative controls cannot establish a production error bound.
