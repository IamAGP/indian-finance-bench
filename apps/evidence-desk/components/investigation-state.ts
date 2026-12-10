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
