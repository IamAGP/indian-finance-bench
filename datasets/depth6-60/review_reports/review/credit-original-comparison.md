# Author-key comparison after blind seal

The original sealed answers, findings and images have not been changed. Comparison was authorized only after the parent acknowledged the seal.

## Counts

- **102 / 104** field values agree within the original author tolerances.
- **28 / 30** tasks match all expected field values numerically/nominally.
- **24 / 30** tasks are provisionally accepted by this independent source review without a requested prompt correction. This is not expert verification.
- **6 / 30** original prompts are held pending clarification/correction: PNB corporate reversal, JSW acquisition cash, JSW minority reconciliation, JSW borrowing gap, Muthoot capital/equity, Muthoot denominator gap.
- **1** author answer is rejected for scope: JSW measurement_gap1689.54 as a total-amortised-cost comparison.
- **1** field is ambiguous rather than numerically wrong: JSW net_assets_reconciliation balance versus residual.
- All six held tasks must be reassessed against a frozen revised public prompt; matching the old key alone does not clear them.

## Source adjudication

JSW annual-report physical p553 labels the whole borrowing note “Measured at amortised cost”. Section I non-current borrowings including current maturities totals47,931.76; section II other current borrowings totals1,689.54. Combined current4,724.45 plus non-current44,896.85 gives49,621.30. Physical p571 finishes the long-term borrowing repayment schedule and repeats its47,931.76 subtotal; it is not all borrowings. Physical p607 confirms all-amortised borrowings49,621.30, equal to the p614 liquidity total. A corrected question may validly ask the total-versus-long-term difference1,689.54 and identify it as other current borrowing. It may alternatively ask the total-to-total difference0. It must not call the first difference interest or an unexplained measurement effect.

JSW minority reconciliation: ARp621 supports17,509.41−15.08=17,494.33 and17,494.33−(16,084.08+1,410.25)=0. Author0 is correct for an explicitly requested residual; the original wording did not specify residual.

The remaining four held task issues are set out in the pre-gold findings.md and remain valid despite numeric agreement. In particular, expensed acquisition costs do not prove contemporaneous cash payment.

## Field matrix

| Task | Field | Blind | Author | Abs tolerance | Result |
|---|---|---:|---:|---:|---|
| d6c_ved_committed_liquidity_boundary | committed_buffer | 27584.0 | 27584.0 | 0.011 | value_match |
| d6c_ved_committed_liquidity_boundary | overstatement | 7706.0 | 7706.0 | 0.011 | value_match |
| d6c_ved_committed_liquidity_boundary | all_lines_cash | not_supported | not_supported | None | value_match |
| d6c_ved_cash_obligation_vs_carrying_debt | total_excess | 16351.0 | 16351.0 | 0.011 | value_match |
| d6c_ved_cash_obligation_vs_carrying_debt | near_term_excess | 4591.0 | 4591.0 | 0.011 | value_match |
| d6c_ved_cash_obligation_vs_carrying_debt | entirely_new_borrowing | not_supported | not_supported | None | value_match |
| d6c_ved_pat_tax_normalization | adjusted_fy24_pat | 13667.0 | 13667.0 | 0.011 | value_match |
| d6c_ved_pat_tax_normalization | adjusted_growth | 50.25 | 50.25 | 0.011 | value_match |
| d6c_ved_pat_tax_normalization | reported_growth | 172.38 | 172.38 | 0.011 | value_match |
| d6c_ved_cashflow_waterfall_rounding | implied_closing | 53250.0 | 53250.0 | 0.011 | value_match |
| d6c_ved_cashflow_waterfall_rounding | rounding_residual | 1.0 | 1.0 | 0.011 | value_match |
| d6c_ved_cashflow_waterfall_rounding | post_capex_generation | 4356.0 | 4356.0 | 0.011 | value_match |
| d6c_ved_entity_cash_offset | net_cash_offset | 1054.0 | 1054.0 | 0.011 | value_match |
| d6c_ved_entity_cash_offset | standalone_share | 69.69 | 69.69 | 0.011 | value_match |
| d6c_ved_parent_versus_listed_perimeter | parent_including_excluded_icl | 5.32 | 5.32 | 0.011 | value_match |
| d6c_ved_parent_versus_listed_perimeter | listed_group_net_debt | 53251.0 | 53251.0 | 0.011 | value_match |
| d6c_ved_parent_versus_listed_perimeter | memo_scope | incorrect | incorrect | None | value_match |
| d6c_pnb_arc_recovery_cash_quality | cash_share | 30.0 | 30.0 | 0.011 | value_match |
| d6c_pnb_arc_recovery_cash_quality | noncash_amount | 123.9 | 123.9 | 0.011 | value_match |
| d6c_pnb_arc_recovery_cash_quality | noncash_to_recoveries | 36.88 | 36.88 | 0.011 | value_match |
| d6c_pnb_segment_operating_bridge | income_gap | 14.0 | 14.0 | 0.011 | value_match |
| d6c_pnb_segment_operating_bridge | expense_gap | 14.0 | 14.0 | 0.011 | value_match |
| d6c_pnb_segment_operating_bridge | profit_gap | 0.0 | 0.0 | 0.011 | value_match |
| d6c_pnb_segment_operating_bridge | specific_cause | not_identified | not_identified | None | value_match |
| d6c_pnb_corporate_profit_recovery_dependence | corporate_operating_share | 4.9 | 4.9 | 0.011 | value_match |
| d6c_pnb_corporate_profit_recovery_dependence | corporate_pbt_share | 15.49 | 15.49 | 0.011 | value_match |
| d6c_pnb_corporate_profit_recovery_dependence | reversal_share | 70.39 | 70.39 | 0.011 | value_match |
| d6c_pnb_corporate_profit_recovery_dependence | reversal_residual | 1.0 | 1.0 | 0.011 | value_match |
| d6c_pnb_iracp_surplus_masks_bucket_deficit | performing_excess | 588.12 | 588.12 | 0.011 | value_match |
| d6c_pnb_iracp_surplus_masks_bucket_deficit | npa_excess | 6.14 | 6.14 | 0.011 | value_match |
| d6c_pnb_iracp_surplus_masks_bucket_deficit | substandard_shortfall | 6.24 | 6.24 | 0.011 | value_match |
| d6c_pnb_iracp_surplus_masks_bucket_deficit | every_bucket_surplus | no | no | None | value_match |
| d6c_pnb_lcr_recall_covenant_distinction | fy25_breach | no_breach_disclosed | no_breach_disclosed | None | value_match |
| d6c_pnb_lcr_recall_covenant_distinction | recall_included | excluded | excluded | None | value_match |
| d6c_pnb_lcr_recall_covenant_distinction | lcr_buffer | 115.67 | 115.67 | 0.011 | value_match |
| d6c_pnb_cash_balance_vs_cashflow | gross_cash | 2160.38 | 2160.38 | 0.011 | value_match |
| d6c_pnb_cash_balance_vs_cashflow | rounding_gap | 0.38 | 0.38 | 0.011 | value_match |
| d6c_pnb_cash_balance_vs_cashflow | overdraft_share | 4.53 | 4.53 | 0.011 | value_match |
| d6c_jswe_proforma_leverage_denominator | reported_ratio | 7.19 | 7.19 | 0.011 | value_match |
| d6c_jswe_proforma_leverage_denominator | proforma_ratio | 4.96 | 4.96 | 0.011 | value_match |
| d6c_jswe_proforma_leverage_denominator | excluding_cwip_ratio | 3.89 | 3.89 | 0.011 | value_match |
| d6c_jswe_ksk_acquisition_cash_bridge | net_cash_consideration | 15595.88 | 15595.88 | 0.011 | value_match |
| d6c_jswe_ksk_acquisition_cash_bridge | deployment_including_cost | 15615.88 | 15615.88 | 0.011 | value_match |
| d6c_jswe_ksk_acquisition_cash_bridge | ownership | 74.0 | 74.0 | 0.011 | value_match |
| d6c_jswe_ksk_acquisition_cash_bridge | proforma_stub_only | no | no | None | value_match |
| d6c_jswe_minority_commitment_not_debt | combined_exposure | 17494.33 | 17494.33 | 0.011 | value_match |
| d6c_jswe_minority_commitment_not_debt | net_assets_reconciliation | 17494.33 | 0.0 | 0.011 | prompt_ambiguity |
| d6c_jswe_minority_commitment_not_debt | commitment_cash_share | 24.92 | 24.92 | 0.011 | value_match |
| d6c_jswe_minority_commitment_not_debt | absent_from_liabilities | no | no | None | value_match |
| d6c_jswe_cashpat_forward_perimeter | incremental_cashpat | 1280.0 | 1280.0 | 0.011 | value_match |
| d6c_jswe_cashpat_forward_perimeter | reported_cash_return | 16.38 | 16.38 | 0.011 | value_match |
| d6c_jswe_cashpat_forward_perimeter | proforma_cash_return | 22.55 | 22.55 | 0.011 | value_match |
| d6c_jswe_ksk_reported_vs_hypothetical_revenue | rounding_difference | 0.42 | 0.42 | 0.011 | value_match |
| d6c_jswe_ksk_reported_vs_hypothetical_revenue | proforma_group_increment | 5532.0 | 5532.0 | 0.011 | value_match |
| d6c_jswe_ksk_reported_vs_hypothetical_revenue | add_full_turnover_valid | no | no | None | value_match |
| d6c_jswe_liquidity_future_interest_boundary | near_term_including_interest | 14972.76 | 14972.76 | 0.011 | value_match |
| d6c_jswe_liquidity_future_interest_boundary | cash_coverage | 37.8 | 37.8 | 0.011 | value_match |
| d6c_jswe_liquidity_future_interest_boundary | measurement_gap | 0.0 | 1689.54 | 0.011 | author_scope_error |
| d6c_shriram_securitisation_recognition | onbook_understatement | 36728.93 | 36728.93 | 0.011 | value_match |
| d6c_shriram_securitisation_recognition | liability_asset_gap | 1333.87 | 1333.87 | 0.011 | value_match |
| d6c_shriram_securitisation_recognition | securitised_asset_status | not_derecognised | not_derecognised | None | value_match |
| d6c_shriram_assignment_retained_interest | retained_percent | 10.0 | 10.0 | 0.011 | value_match |
| d6c_shriram_assignment_retained_interest | nonretained_amount | 2852.08 | 2852.08 | 0.011 | value_match |
| d6c_shriram_assignment_retained_interest | unreconciled_difference | 422.28 | 422.28 | 0.011 | value_match |
| d6c_shriram_assignment_retained_interest | same_basis_proven | no | no | None | value_match |
| d6c_shriram_qualified_borrowing_flow_stock | net_growth | 23205.6 | 23205.6 | 0.011 | value_match |
| d6c_shriram_qualified_borrowing_flow_stock | stock_flow_residual | 38381.81 | 38381.81 | 0.011 | value_match |
| d6c_shriram_qualified_borrowing_flow_stock | issuance_share | 23.91 | 23.91 | 0.011 | value_match |
| d6c_shriram_qualified_borrowing_flow_stock | april_status | bridged | bridged | None | value_match |
| d6c_shriram_fundraising_vs_covenant | fy25_shortfall | yes | yes | None | value_match |
| d6c_shriram_fundraising_vs_covenant | april_bridged | yes | yes | None | value_match |
| d6c_shriram_fundraising_vs_covenant | reported_covenant_breach | no | no | None | value_match |
| d6c_shriram_oneoff_pat_and_split_dividend | adjusted_pat | 8271.61 | 8271.61 | 0.011 | value_match |
| d6c_shriram_oneoff_pat_and_split_dividend | normalized_dividend | 9.9 | 9.9 | 0.011 | value_match |
| d6c_shriram_oneoff_pat_and_split_dividend | gain_share | 15.26 | 15.26 | 0.011 | value_match |
| d6c_shriram_alm_cumulative_vs_bucket | one_year_surplus | 66106.86 | 66106.86 | 0.011 | value_match |
| d6c_shriram_alm_cumulative_vs_bucket | first_negative_bucket | -11045.36 | -11045.36 | 0.011 | value_match |
| d6c_shriram_alm_cumulative_vs_bucket | final_cumulative | -2991.84 | -2991.84 | 0.011 | value_match |
| d6c_shriram_alm_cumulative_vs_bucket | every_later_bucket_positive | no | no | None | value_match |
| d6c_muthoot_aggregate_provisions_bucket_deficit | aggregate_excess | 3123.08 | 3123.08 | 0.011 | value_match |
| d6c_muthoot_aggregate_provisions_bucket_deficit | stage3_shortfall | 1920.7 | 1920.7 | 0.011 | value_match |
| d6c_muthoot_aggregate_provisions_bucket_deficit | performing_surplus | 5027.97 | 5027.97 | 0.011 | value_match |
| d6c_muthoot_aggregate_provisions_bucket_deficit | all_stage3_adequate | no | no | None | value_match |
| d6c_muthoot_lcr_inflow_cap | recognized_inflow_percent | 75.0 | 75.0 | 0.011 | value_match |
| d6c_muthoot_lcr_inflow_cap | unrecognized_inflows | 132064.27 | 132064.27 | 0.011 | value_match |
| d6c_muthoot_lcr_inflow_cap | computed_lcr | 299.57 | 299.57 | 0.011 | value_match |
| d6c_muthoot_lcr_inflow_cap | all_inflows_subtract | no | no | None | value_match |
| d6c_muthoot_regulatory_capital_vs_accounting_equity | accounting_equity | 284376.0 | 284376.0 | 0.011 | value_match |
| d6c_muthoot_regulatory_capital_vs_accounting_equity | equity_cet1_gap | 18651.16 | 18651.16 | 0.011 | value_match |
| d6c_muthoot_regulatory_capital_vs_accounting_equity | equity_total_gap | 9912.88 | 9912.88 | 0.011 | value_match |
| d6c_muthoot_regulatory_capital_vs_accounting_equity | rwa_growth | 41.9 | 41.9 | 0.011 | value_match |
| d6c_muthoot_regulatory_capital_vs_accounting_equity | capital_growth | 10.76 | 10.76 | 0.011 | value_match |
| d6c_muthoot_stage3_denominator_audit | presentation_denominator | 1086479.0 | 1086479.0 | 0.011 | value_match |
| d6c_muthoot_stage3_denominator_audit | annual_gross_loans | 1103878.11 | 1103878.11 | 0.011 | value_match |
| d6c_muthoot_stage3_denominator_audit | denominator_gap | 17399.11 | 17399.11 | 0.011 | value_match |
| d6c_muthoot_stage3_denominator_audit | same_denominator | no | no | None | value_match |
| d6c_muthoot_subsidiary_npa_rank_vs_severity | highest_ratio_subsidiary | Belstar | Belstar | None | value_match |
| d6c_muthoot_subsidiary_npa_rank_vs_severity | belstar_coverage | 91.42 | 91.42 | 0.011 | value_match |
| d6c_muthoot_subsidiary_npa_rank_vs_severity | homefin_coverage | 61.46 | 61.46 | 0.011 | value_match |
| d6c_muthoot_subsidiary_npa_rank_vs_severity | money_coverage | 17.94 | 17.94 | 0.011 | value_match |
| d6c_muthoot_subsidiary_npa_rank_vs_severity | coverage_gap | 73.48 | 73.48 | 0.011 | value_match |
| d6c_muthoot_liquidity_average_vs_snapshot | snapshot_minus_average | 19499.95 | 19499.95 | 0.011 | value_match |
| d6c_muthoot_liquidity_average_vs_snapshot | treps_share | 66.9 | 66.9 | 0.011 | value_match |
| d6c_muthoot_liquidity_average_vs_snapshot | restricted_cash_inference | invalid | invalid | None | value_match |

Full machine-readable matrices retain both sides’ citation sets in gold-comparison.json and .csv. Citation-set differences are not automatically labelled errors: alternative pages can support the same claim.
