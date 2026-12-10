/** Review labels never promote the model's own assessment to expert verification. */
export type ReviewFilter = 'all' | 'unreviewed' | 'needs_revision' | 'unsupported' | 'evidence_flags';
export const REVIEW_FILTERS: { value: ReviewFilter; label: string }[] = [
  { value: 'unreviewed', label: 'Unreviewed' },
  { value: 'needs_revision', label: 'Needs revision' },
  { value: 'unsupported', label: 'Expert: unsupported' },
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
  claim: QueueClaim; review?: {verdict: string; note: string; updatedAt: string}; updatedAt: string;
}
export function matchesReviewFilter(claim: QueueClaim, review: {verdict: string} | undefined, filter: ReviewFilter): boolean {
  if (filter === 'all') return true;
  if (filter === 'unreviewed') return !review;
  if (filter === 'evidence_flags') return evidenceFlags(claim).length > 0;
  return review?.verdict === filter;
}
