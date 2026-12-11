import type { ReviewAnnotation } from '../lib/review-queue';

export type Source = { id: string; title: string; issuer?: string; period?: string; pageCount: number; description?: string; url: string; sha256?: string; examples?: string[] };
export type Citation = { docId: string; page: number; quote?: string };
export type Claim = { id: string; text: string; status?: string; citations: Citation[]; calculationIds?: string[] };
export type Calculation = { id: string; expression: string; result: unknown; label?: string; citations?: Citation[] };
export type Activity = { id: string; type: string; tool?: string; message?: string; arguments?: unknown; result?: unknown; at?: string; turn?: number };
export type Turn = { id: string; question: string; status: string; summary?: string; claims: Claim[]; calculations: Calculation[]; events: Activity[]; error?: string; startedAt?: string; completedAt?: string; rawResponses?: unknown[]; rawResponseCount?: number };
export type Review = ReviewAnnotation & { claimId: string; updatedAt?: string };
export type Investigation = { id: string; title: string; question: string; sourceIds: string[]; sourceSnapshot?: {version:1;capturedAt:string;sources:Source[]}; sourceProvenance?: {status:'captured'|'legacy_unverified';message:string}; status: string; createdAt: string; updatedAt: string; turns: Turn[]; reviews: Review[]; error?: string; provider?: string; model?: string; summaryOnly?: boolean; revision?: number; turnCount?: number; reviewCount?: number };
export type Capabilities = { canInvestigate: boolean; provider?: string; model?: string; reason?: string; inputMode?: string; maxSources?: number };

const object = (v: unknown): Record<string, any> => v && typeof v === 'object' && !Array.isArray(v) ? v as Record<string, any> : {};
const list = (v: unknown): any[] => Array.isArray(v) ? v : [];
export const isRunning = (status?: string) => ['queued', 'running', 'processing', 'pending'].includes(status || '');
export const human = (s: string) => s.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
export function normalizeSource(raw: unknown): Source {
  const s = object(raw);
  return { id: s.id || s.docId || s.doc_id, title: s.title || s.name || s.id, issuer: s.issuer, period: s.period,
    pageCount: Number(s.pageCount || s.page_count || 1), description: s.description, url: s.url || s.originalUrl || '', sha256: s.sha256, examples: s.examples };
}
/** A captured identity must not inherit catalog display defaults or aliases. */
function normalizeCapturedSource(raw: unknown): Source {
  const s = object(raw);
  return { ...normalizeSource(raw), id:s.id, pageCount:s.pageCount, sha256:s.sha256 };
}
function citation(raw: unknown): Citation {
  const c = object(raw); return { docId: c.docId || c.doc_id || c.sourceId, page: Number(c.page || c.pageNumber), quote: c.quote };
}
export function normalizeInvestigation(raw: unknown): Investigation {
  const outer = object(raw), d = object(outer.investigation || raw);
  const turns = list(d.turns).length ? list(d.turns) : d.claims || d.events || d.summary ? [{ ...d, id: `${d.id}-turn-1` }] : [];
  return { id: d.id, title: d.title || d.question || 'Untitled investigation', question: d.question || turns[0]?.question || '',
    sourceIds: list(d.sourceIds || d.source_ids), sourceSnapshot:d.sourceSnapshot?.version===1?{version:1,capturedAt:d.sourceSnapshot.capturedAt,sources:list(d.sourceSnapshot.sources).map(normalizeCapturedSource)}:undefined, sourceProvenance:d.sourceProvenance, status: d.status || 'completed', createdAt: d.createdAt || d.created_at || '',
    updatedAt: d.updatedAt || d.updated_at || d.createdAt || '', provider: d.provider, model: d.model, error: typeof d.error === 'string' ? d.error : d.error?.message,
    summaryOnly: d.summaryOnly === true, revision: Number.isSafeInteger(d.revision) ? d.revision : undefined, turnCount:d.turnCount, reviewCount:d.reviewCount,
    reviews: Array.isArray(d.reviews) ? d.reviews : Object.entries(object(d.reviews)).map(([claimId, r]) => ({ ...object(r), claimId })) as Review[],
    turns: turns.map((t, ti) => { const result = object(t.result); return { id: t.id || `turn-${ti + 1}`, question: t.question || t.userMessage || '', status: t.status || d.status,
      summary: t.summary || result.summary, error: typeof t.error === 'string' ? t.error : t.error?.message,
      startedAt: t.startedAt || t.createdAt, completedAt: t.completedAt,
      claims: list(t.claims || result.claims).map((c, i) => ({ id: c.id || `${t.id || ti}-claim-${i}`, text: c.text || c.claim || c.statement || '', status: c.status || c.support,
        citations: list(c.citations).map(citation), calculationIds: c.calculationIds })),
      calculations: list(t.calculations || result.calculations).map((c, i) => ({ id: c.id || `calc-${ti}-${i}`, expression: c.expression, result: c.result, label: c.label || c.explanation, citations: list(c.citations).map(citation) })),
      events: list(t.events || result.events).map((e, i) => ({ id: e.id || `event-${ti}-${i}`, type: e.type || 'event', tool: e.tool || e.name, message: e.message || e.description || e.title,
        arguments: e.arguments || e.input, result: e.result ?? e.output, at: e.at || e.timestamp, turn: e.turn })),
      rawResponseCount: t.rawResponseCount, rawResponses: t.rawResponses || result.rawResponses || t.rawApiResponses }; }) };
}
/** Decode JSON strings for reading; retain the original provider payload in export. */
export function readableJSON(value: unknown, depth = 0): unknown {
  if (depth > 12) return value;
  if (typeof value === 'string' && /^[\s]*[\[{]/.test(value)) { try { return readableJSON(JSON.parse(value), depth + 1); } catch { return value; } }
  if (Array.isArray(value)) return value.map(v => readableJSON(v, depth + 1));
  if (value && typeof value === 'object') return Object.fromEntries(Object.entries(value).map(([k,v]) => [k, /^(api[_-]?key|authorization|token|secret|password)$/i.test(k) ? '[redacted]' : readableJSON(v, depth + 1)]));
  return value;
}

/** Presentation formatting only. The raw calculation result is never mutated. */
export function formatCalculation(value: unknown): { text: string; exact: string; rounded: boolean } {
  if (typeof value !== 'number' || !Number.isFinite(value)) {
    const text = typeof value === 'object' ? JSON.stringify(value) : String(value);
    return { text, exact: text, rounded: false };
  }
  return {
    text: new Intl.NumberFormat(undefined, { maximumSignificantDigits: 12 }).format(value),
    exact: String(value),
    rounded: Number(value.toPrecision(12)) !== value,
  };
}
