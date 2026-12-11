import type { Investigation } from './ui-types';

/** Server revisions order concurrent poll/mutation responses even within one millisecond. */
export function preferInvestigation(previous: Investigation | null | undefined, incoming: Investigation): Investigation {
  if (!previous || previous.id !== incoming.id) return incoming;
  if (previous.revision !== undefined && incoming.revision !== undefined) {
    if (previous.revision > incoming.revision) return previous;
    if (previous.revision < incoming.revision) return incoming;
  } else if (previous.updatedAt > incoming.updatedAt) return previous;
  if (!previous.summaryOnly && incoming.summaryOnly) return previous;
  return incoming;
}

/** Bound retries, including busy leases, and leave permanent failures for explicit recovery. */
export function advanceRetryDelay(status: number | undefined, failedAttempts: number): number | null {
  if (status === 503 || (status !== undefined && status >= 400 && status < 500 && ![408,409,425,429].includes(status))) return null;
  if (failedAttempts >= 6) return null;
  return Math.min(30000,5000 * 2 ** Math.max(0,failedAttempts-1));
}

export function detailsReady(investigation: Investigation | null, loading: boolean): boolean {
  return Boolean(investigation && !investigation.summaryOnly && !loading);
}

/** Client affordance only; the server still verifies exact source bytes before any model call. */
export function hasFollowUpSourceIdentity(investigation: Investigation): boolean {
  const snapshot = investigation.sourceSnapshot;
  const ids = investigation.sourceIds;
  return investigation.sourceProvenance?.status === 'captured'
    && snapshot?.version === 1
    && ids.length > 0
    && ids.every(id => typeof id === 'string' && id.length > 0)
    && new Set(ids).size === ids.length
    && snapshot.sources.length === ids.length
    && ids.every(id => snapshot.sources.filter(source => source.id === id).length === 1)
    && snapshot.sources.every(source => typeof source.sha256 === 'string'
      && /^[a-f0-9]{64}$/.test(source.sha256)
      && Number.isSafeInteger(source.pageCount) && source.pageCount > 0);
}
