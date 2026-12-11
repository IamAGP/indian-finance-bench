'use client';

import { useId, useState, type Dispatch, type FormEvent, type SetStateAction } from 'react';
import { Check, LoaderCircle } from 'lucide-react';
import { REVIEW_ISSUES, type ReviewAnnotation, type ReviewIssue } from '../lib/review-queue';
import { human, type Review } from './ui-types';

export function ReviewDetails({ review }: { review: ReviewAnnotation }) {
  if (!review.note && !review.issueTypes?.length && !review.correction) return null;
  return <dl className="review-details">
    {!!review.issueTypes?.length && <><dt>Reviewer issues</dt>
      <dd>{review.issueTypes.map(issue => REVIEW_ISSUES[issue]).join(', ')}</dd></>}
    {review.correction && <><dt>Proposed correction</dt><dd>{review.correction}</dd></>}
    {review.note && <><dt>Reviewer note</dt><dd>{review.note}</dd></>}
  </dl>;
}

type Draft = Required<ReviewAnnotation>;
export type ReviewDraft = { draft: Draft; baseTime: string | null };
export type ReviewSubmission = Draft & { claimId: string; expectedUpdatedAt: string | null };

function draftFrom(review?: Review): Draft {
  return { verdict: review?.verdict ?? '', note: review?.note ?? '',
    issueTypes: review?.issueTypes ?? [], correction: review?.correction ?? '' };
}

export default function ClaimReview({ claimId, saved, edits, onSave, onLoadLatest, onDraftChange: setEdits }: {
  claimId: string;
  saved?: Review;
  edits: ReviewDraft | null;
  onSave: (submission: ReviewSubmission) => Promise<Review>;
  onLoadLatest: (claimId: string) => Promise<Review | undefined>;
  onDraftChange: Dispatch<SetStateAction<ReviewDraft | null>>;
}) {
  const issuesId = useId();
  // The workspace owns drafts so navigation cannot discard their version or fields.
  const [confirmed, setConfirmed] = useState<Review>();
  const current = confirmed?.updatedAt && (!saved?.updatedAt || confirmed.updatedAt > saved.updatedAt) ? confirmed : saved;
  const draft = edits?.draft ?? draftFrom(current);
  const dirty = edits !== null;
  const [showIssues, setShowIssues] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [latest, setLatest] = useState<{ review?: Review } | null>(null);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  const expanded = showIssues ?? (draft.verdict === 'needs_revision' || draft.verdict === 'unsupported'
    || draft.issueTypes.length > 0 || Boolean(draft.correction));

  function edit(change: Partial<Draft>) {
    setEdits(previous => ({
      draft: {...(previous?.draft ?? draftFrom(current)), ...change},
      baseTime: previous ? previous.baseTime : current?.updatedAt ?? null,
    }));
    setStatus('');
    if (!conflict) setError('');
  }
  async function save(event: FormEvent) {
    event.preventDefault();
    if (!edits || !draft.verdict || busy || conflict) return;
    const submitted = edits;
    setBusy(true);
    setError('');
    setStatus('');
    try {
      const review = await onSave({...draft, claimId, expectedUpdatedAt: edits.baseTime});
      setConfirmed(review);
      // A reopened editor may have newer edits while this save was in flight.
      setEdits(current => current === submitted ? null : current);
      setStatus('Review saved');
    } catch (failure) {
      const stale = failure instanceof Error && 'status' in failure && failure.status === 409;
      setConflict(stale);
      setError(stale ? 'The saved record changed. Compare the latest review before saving your draft.'
        : failure instanceof Error ? failure.message : 'Could not save the review.');
    } finally { setBusy(false); }
  }
  async function loadLatest() {
    setBusy(true);
    try {
      setLatest({review: await onLoadLatest(claimId)});
      setError('');
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Could not reload the review.');
    } finally { setBusy(false); }
  }
  function resolve(keepDraft: boolean) {
    if (!latest) return;
    setConfirmed(latest.review);
    if (keepDraft) {
      const baseTime = latest.review?.updatedAt ?? null;
      setEdits(previous => previous ? {...previous, baseTime} : null);
    } else {
      setEdits(null);
      setShowIssues(null);
    }
    setLatest(null);
    setConflict(false);
    setError('');
    setStatus(keepDraft ? 'Draft kept. Save review to apply your edits.' : 'Loaded the saved review.');
  }
  function discard() {
    setEdits(null);
    setShowIssues(null);
    setLatest(null);
    setConflict(false);
    setError('');
    setStatus('Draft discarded.');
  }

  return <form className="review-editor" aria-label="Review this finding" onSubmit={save}>
    <label>Reviewer verdict
      <select value={draft.verdict} disabled={busy} onChange={event => {
        edit({verdict: event.target.value});
        setShowIssues(null);
      }}>
        <option value="" disabled>Choose a verdict</option>
        <option value="supported">Supported</option>
        <option value="needs_revision">Needs revision</option>
        <option value="unsupported">Unsupported</option>
      </select>
    </label>
    <button type="button" className="text-button review-issues-toggle" aria-controls={issuesId}
      aria-expanded={expanded} onClick={() => setShowIssues(!expanded)}>
      {expanded ? 'Hide' : 'Show'} issues and proposed correction
    </button>
    <div id={issuesId} hidden={!expanded}>
      <fieldset className="review-issues" disabled={busy}>
        <legend>Issue types (optional)</legend>
        <div>{(Object.keys(REVIEW_ISSUES) as ReviewIssue[]).map(issue =>
          <label key={issue}><input type="checkbox" checked={draft.issueTypes.includes(issue)}
            onChange={event => edit({issueTypes: event.target.checked
              ? [...draft.issueTypes, issue] : draft.issueTypes.filter(value => value !== issue)})} />
            {REVIEW_ISSUES[issue]}</label>
        )}</div>
      </fieldset>
      <label>Proposed correction (optional)
        <textarea rows={2} maxLength={4000} value={draft.correction} disabled={busy}
          onChange={event => edit({correction: event.target.value})} />
      </label>
    </div>
    <label>Reviewer note (optional)
      <textarea rows={2} maxLength={4000} value={draft.note} disabled={busy}
        onChange={event => edit({note: event.target.value})} />
    </label>
    {error && <p className="review-error" role="alert">{error}</p>}
    {conflict && !latest && <button type="button" className="button outline small"
      disabled={busy} onClick={loadLatest}>Compare saved review</button>}
    {latest && <section className="review-conflict" aria-label="Latest saved review">
      <h4>Latest saved review</h4>
      <p>{latest.review ? human(latest.review.verdict) : 'Unreviewed'}</p>
      {latest.review && <ReviewDetails review={latest.review} />}
      <div><button type="button" className="button outline small" onClick={() => resolve(false)}>Use saved review</button>
        <button type="button" className="button outline small" onClick={() => resolve(true)}>Keep my draft</button></div>
    </section>}
    <div className="review-footer">
      <button className="button small" type="submit" disabled={!dirty || !draft.verdict || busy || conflict}>
        {busy ? <LoaderCircle size={14} className="spin" /> : <Check size={14} />}Save review
      </button>
      {dirty && <button type="button" className="text-button" disabled={busy} onClick={discard}>Discard draft</button>}
      <span role="status">{status || (dirty ? 'Unsaved draft · kept in this page until reload' : '')}</span>
    </div>
  </form>;
}
