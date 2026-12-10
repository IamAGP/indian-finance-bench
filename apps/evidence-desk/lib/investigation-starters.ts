/** Editorial questions inspected against locked issuer pages. These are not model runs or verified answers. */
export const investigationStarters = [
  {
    id: 'hul-cash-bridge', title: 'Cash flow is not the balance-sheet balance', issuer: 'Hindustan Unilever',
    sourceIds: ['hul_fy25_results'], pages: [{docId:'hul_fy25_results',page:19}],
    question: 'Using HUL’s FY2025 consolidated cash-flow statement, reconcile opening cash, operating, investing and financing cash flows to closing cash. Then reconcile the closing cash-flow figure with the balance-sheet cash figure and explain the bank-overdraft adjustment. Keep all amounts in INR crore.',
    reviewFocus: 'Check the consolidated heading, cash-flow signs and overdraft adjustment; do not substitute the standalone statement.',
  },
  {
    id: 'wipro-segment-margin', title: 'Which market unit improved, and on what basis?', issuer: 'Wipro',
    sourceIds: ['wipro_fy25_q4_press_release'], pages: [{docId:'wipro_fy25_q4_press_release',page:10},{docId:'wipro_fy25_q4_press_release',page:11}],
    question: 'For Wipro’s four IT Services market units, identify the largest absolute increase in segment result from the December 2024 quarter to the March 2025 quarter. Calculate that unit’s segment-result margin in both quarters and the percentage-point change. Explain how that unit is defined, citing the segment table and the separate unit-description page.',
    reviewFocus: 'Use quarterly columns for the calculation. The unit-description page supports the definition, not the numeric margin.',
  },
  {
    id: 'eclerx-cash-conversion', title: 'Reconstruct management’s cash-conversion metric', issuer: 'eClerx',
    sourceIds: ['eclerx_fy25_presentation'], pages: [{docId:'eclerx_fy25_presentation',page:2},{docId:'eclerx_fy25_presentation',page:7}],
    question: 'Recalculate eClerx’s FY2025 operating-cash-flow-to-EBITDA conversion using the cash-flow figure and full-year EBITDA from its Q4 presentation. Compare your result with the reported conversion percentage. Also calculate operating cash flow less the disclosed capex, and distinguish this derived measure from the reported consolidated cash balance. Use INR million.',
    reviewFocus: 'Match the full-year columns across two pages; label the cash-flow-minus-capex calculation as a derived measure.',
  },
  {
    id: 'ceat-rounded-margin', title: 'A chart, a ratio table and a rounding difference', issuer: 'CEAT',
    sourceIds: ['ceat_fy25_results'], pages: [{docId:'ceat_fy25_results',page:20},{docId:'ceat_fy25_results',page:37}],
    question: 'Compare CEAT’s Q4 FY2025 and Q3 FY2025 consolidated operating margins in the statutory ratio table with the EBITDA margins and sequential basis-point claim in the presentation. Quantify the change using each displayed precision and explain any rounding difference. Then calculate the sequential debt change from the chart and distinguish it from the approximate change in management’s commentary.',
    reviewFocus: 'Keep exact arithmetic on displayed numbers separate from rounded presentation claims; inspect the EBITDA definition footnote.',
  },
  {
    id: 'page-working-capital', title: 'Read the chart, then reconcile the operating cycle', issuer: 'Page Industries',
    sourceIds: ['page_industries_fy25_presentation'], pages: [{docId:'page_industries_fy25_presentation',page:26},{docId:'page_industries_fy25_presentation',page:27}],
    question: 'From Page Industries’ FY2024 and FY2025 charts, calculate revenue growth and the change in EBITDA margin. Reconstruct net working-capital days for each year as receivable days plus inventory days minus payable days, compare with the displayed net working-capital days, and identify the largest component contribution to the change. Use the original charts and disclose any rounding difference.',
    reviewFocus: 'The chart legend determines the year of each bar. Do not rely on text-extraction order to assign values.',
  },
] as const;
