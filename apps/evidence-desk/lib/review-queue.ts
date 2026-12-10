export const REVIEW_ISSUES = {
  citation: 'Citation or page',
  period_or_scope: 'Period or reporting scope',
  units_or_scale: 'Units or scale',
  calculation: 'Calculation',
  interpretation: 'Interpretation',
  missing_context: 'Missing context',
  other: 'Other',
} as const;
export type ReviewIssue = keyof typeof REVIEW_ISSUES;

/** Older saved reviews contain only a verdict and note. */
export type ReviewAnnotation = {
  verdict: string;
  note: string;
  issueTypes?: ReviewIssue[];
  correction?: string;
};

export type ReviewFilter = 'all' | 'unreviewed' | 'needs_revision' | 'unsupported' | 'evidence_flags';
export const REVIEW_FILTERS: { value: ReviewFilter; label: string }[] = [
  { value: 'unreviewed', label: 'Unreviewed' },
  { value: 'needs_revision', label: 'Reviewer marked needs revision' },
  { value: 'unsupported', label: 'Reviewer marked unsupported' },
  { value: 'evidence_flags', label: 'Evidence flags' },
  { value: 'all', label: 'All findings' },
];
export type QueueClaim = { id: string; text: string; status?: string; citations: {docId: string; page: number}[] };
export function evidenceFlags(claim: QueueClaim): string[] {
  const flags: string[] = [];
  if (!claim.citations.length) flags.push('No citation');
  if (claim.status === 'unsupported') flags.push('Agent: unsupported');
  if (claim.status === 'conflicting') flags.push('Agent: conflicting evidence');
  return flags;
}
export interface ReviewQueueItem {
  investigationId: string; investigationTitle: string; turnId: string; question: string;
  investigation: {id: string; title: string; status: string; revision: number; sourceIds: string[]; createdAt: string; updatedAt: string; summaryOnly: true};
  claim: QueueClaim; review?: ReviewAnnotation & {updatedAt: string}; updatedAt: string;
}
export function matchesReviewFilter(claim: QueueClaim, review: {verdict: string} | undefined, filter: ReviewFilter): boolean {
  if (filter === 'all') return true;
  if (filter === 'unreviewed') return !review;
  if (filter === 'evidence_flags') return evidenceFlags(claim).length > 0;
  return review?.verdict === filter;
}
