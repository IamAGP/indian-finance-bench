'use client';
import { useEffect, useState } from 'react';
import { ArrowLeft, ArrowRight, BookOpen, LoaderCircle, RotateCcw, ShieldCheck } from 'lucide-react';
import { REVIEW_FILTERS, type ReviewFilter, type ReviewQueueItem } from '../lib/review-queue';
import { human, type Citation, type Source } from './ui-types';
import { ReviewDetails } from './claim-review';

type QueuePage = {items: ReviewQueueItem[]; total: number; limit: number};

export default function ReviewQueue({sources, onReview, onInspect}: {
  sources: Source[];
  onReview: (item: ReviewQueueItem) => void;
  onInspect: (citation: Citation) => void;
}) {
  const [filter, setFilter] = useState<ReviewFilter>('unreviewed');
  const [offset, setOffset] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [result, setResult] = useState<QueuePage | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setResult(null);
    setError('');
    async function load() {
      try {
        const response = await fetch(`/api/review-queue?filter=${filter}&offset=${offset}`, {signal: controller.signal});
        const data = await response.json() as QueuePage & {error?: string};
        if (!response.ok) throw Error(data.error || 'The review queue could not be loaded.');
        if (controller.signal.aborted) return;
        if (offset > 0 && !data.items.length) setOffset(Math.max(0, Math.floor((data.total - 1) / data.limit) * data.limit));
        else setResult(data);
      } catch (failure) {
        if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : 'The review queue could not be loaded.');
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    void load();
    return () => controller.abort();
  }, [filter, offset, refresh]);
  return <section className="review-queue" aria-label="Review queue">
    <div className="section-intro">
      <p>Check each finding against its cited pages. Evidence flags mark missing citations and findings the agent called unsupported or conflicting.</p>
    </div>
    <div className="queue-toolbar"><label>Show findings
      <select aria-label="Review queue filter" value={filter} onChange={event => {
        setFilter(event.target.value as ReviewFilter);
        setOffset(0);
      }}>{REVIEW_FILTERS.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}</select></label>
      <button className="button outline small" disabled={loading} onClick={() => setRefresh(value => value + 1)}><RotateCcw size={14}/>Refresh</button>
    </div>
    {loading && <div className="loading-state" role="status"><LoaderCircle className="spin" size={20}/>Loading review queue…</div>}
    {error && <div role="alert" className="error-banner">{error}<button className="text-button" onClick={() => setRefresh(value => value + 1)}>Retry queue</button></div>}
    {result && <>
      <p className="queue-count" role="status">{result.total === 0 ? 'No matching findings' : `${offset + 1}–${offset + result.items.length} of ${result.total} findings`}</p>
      {result.items.map(item => <article key={`${item.investigationId}-${item.claim.id}`} className="claim-card">
        <div className="queue-context"><strong>{item.investigationTitle}</strong></div>
        {item.question && item.question !== item.investigationTitle && <p className="queue-question">{item.question}</p>}
        <div className="claim-heading"><span className="eyebrow">Agent finding</span>
          {item.claim.status && <span className="claim-assessment">Agent: {human(item.claim.status)}</span>}</div>
        <p>{item.claim.text}</p>
        <div className="citations">{item.claim.citations.map((citation, i) =>
          <button className="citation" key={`${citation.docId}-${citation.page}-${i}`} onClick={() => onInspect(citation)}>
            <BookOpen size={12}/>{sources.find(source => source.id === citation.docId)?.issuer || citation.docId} · p. {citation.page}
          </button>
        )}{!item.claim.citations.length && <span className="muted small-text">No source citation provided</span>}</div>
        <div className="review-mark"><ShieldCheck size={13}/>{item.review ? `Reviewer verdict · ${human(item.review.verdict)}` : 'Unreviewed'}</div>
        {item.review && <ReviewDetails review={item.review} />}
        <button className="button outline small" onClick={() => onReview(item)}>{item.review ? 'Edit review' : 'Review this finding'}</button>
      </article>)}
      {result.total === 0 && <div className="empty-panel"><ShieldCheck size={28}/><h3>No findings in this view.</h3>
        <p>Choose another filter or open an investigation with findings to review.</p></div>}
      {result.total > result.limit && <div className="queue-pagination">
        <button className="button outline small" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - result.limit))}><ArrowLeft size={14}/>Previous</button>
        <button className="button outline small" disabled={offset + result.items.length >= result.total} onClick={() => setOffset(offset + result.limit)}>Next<ArrowRight size={14}/></button>
      </div>}
    </>}
  </section>;
}
