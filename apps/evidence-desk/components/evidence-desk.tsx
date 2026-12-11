'use client';

import { useCallback, useEffect, useRef, useState, useSyncExternalStore, type ReactNode, type SetStateAction } from 'react';
import { Dialog, Tabs, VisuallyHidden } from 'radix-ui';
import { Search, Plus, FileText, BookOpen, X, Download, Check, CircleAlert, LoaderCircle, Square, PanelLeft, ExternalLink, ZoomIn, ZoomOut, MessageSquare, Activity as ActivityIcon, ShieldCheck, Layers, RotateCcw, Send, ChevronDown } from 'lucide-react';
import { Capabilities, Citation, Claim, Investigation, Source, human, isRunning, formatCalculation, normalizeInvestigation, normalizeSource, readableJSON } from './ui-types';
import ReviewQueue from './review-queue';
import ClaimReview, { type ReviewDraft, type ReviewSubmission } from './claim-review';
import { investigationStarters } from '../lib/investigation-starters';
import { matchesReviewFilter, REVIEW_FILTERS, type ReviewFilter, type ReviewQueueItem } from '../lib/review-queue';
import { advanceRetryDelay, detailsReady, hasFollowUpSourceIdentity, preferInvestigation } from './investigation-state';

class ApiFailure extends Error { constructor(message: string, public status: number) { super(message); } }
async function api(path: string, options?: RequestInit) {
  const response = await fetch(path, { ...options, headers: { 'Content-Type': 'application/json', ...options?.headers } });
  const body: any = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiFailure(body.error?.message || body.error || (response.status === 401 ? 'Please sign in to open your workspace.' : `Request failed (${response.status}). Please try again.`), response.status);
  return body;
}
function date(value: string) { return value ? new Date(value).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) : ''; }
function Status({ value }: { value: string }) { return <span className={`status status-${value}`}>{isRunning(value) ? <LoaderCircle size={12} className="spin" /> : value === 'completed' ? <Check size={12} /> : ['failed','error'].includes(value) ? <CircleAlert size={12} /> : <span className="status-dot" />}{human(value)}</span>; }
function CalculationResult({ value }: { value: unknown }) { const formatted = formatCalculation(value); return <span className="calculation-result" title={formatted.rounded ? `Rounded for display. Original result: ${formatted.exact}` : `Original result: ${formatted.exact}`} aria-label={`${formatted.rounded ? 'Approximately' : 'Equals'} ${formatted.text}${formatted.rounded ? '; rounded for display' : ''}`}>{formatted.rounded ? '≈' : '='} {formatted.text}</span>; }
function Json({ value }: { value: unknown }) { return <pre className="json-view">{JSON.stringify(readableJSON(value), null, 2)}</pre>; }

function useMediaQuery(query: string) {
  const subscribe = useCallback((notify: () => void) => {
    const media = window.matchMedia(query);
    media.addEventListener('change', notify);
    return () => media.removeEventListener('change', notify);
  }, [query]);
  return useSyncExternalStore(subscribe, () => window.matchMedia(query).matches, () => true);
}

function restorePanelFocus(opener: HTMLElement | null, fallback: HTMLElement | null) {
  // A drawer can open the inspector as it closes. The new dialog owns focus.
  if (document.querySelector('[data-desk-dialog][data-state="open"]')) return;
  if (opener?.isConnected && opener !== document.body) {
    opener.focus();
    if (document.activeElement === opener) return;
  }
  fallback?.focus();
}

type PanelProps = {
  id: string; label: string; className: string; backdrop: string; modal: boolean; open: boolean;
  onDismiss: () => void; onReturnFocus: () => void; children: ReactNode;
};
function ResponsivePanel({id, label, className, backdrop, modal, open, onDismiss, onReturnFocus, children}: PanelProps) {
  if (!modal) return <aside id={id} aria-label={label} className={className}>{children}</aside>;
  return (
    <Dialog.Root open={open} onOpenChange={next => { if (!next) onDismiss(); }}>
      <Dialog.Portal>
        <Dialog.Overlay className={backdrop} />
        <Dialog.Content id={id} className={className} aria-describedby={undefined}
          aria-modal="true" data-desk-dialog=""
          onCloseAutoFocus={event => { event.preventDefault(); onReturnFocus(); }}>
          <VisuallyHidden.Root asChild><Dialog.Title>{label}</Dialog.Title></VisuallyHidden.Root>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function PhysicalPageInput({page, max, onPage}: {page: number; max: number; onPage: (page: number) => void}) {
  const [draft, setDraft] = useState(String(page));
  useEffect(() => setDraft(String(page)), [page]);
  const commit = () => {
    const value = Number(draft);
    const next = draft.trim() && Number.isFinite(value) ? Math.max(1, Math.min(max, Math.trunc(value))) : page;
    setDraft(String(next));
    if (next !== page) onPage(next);
  };
  return <input aria-label="Physical PDF page" type="number" min={1} max={max}
    value={draft} onChange={event => setDraft(event.currentTarget.value)} onBlur={commit}
    onKeyDown={event => { if (event.key === 'Enter') { event.preventDefault(); commit(); } }} />;
}

function useSourceSearch(docId?: string, investigationId?: string) {
  const [query,setQuery]=useState('');
  const [result,setResult]=useState<{query:string;matches:{page:number;snippet:string;matchCount:number}[];totalMatches:number}|null>(null);
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  const request=useRef<AbortController|null>(null);
  useEffect(() => {
    setQuery(''); setResult(null); setBusy(false); setError('');
    return () => request.current?.abort();
  }, [docId, investigationId]);
  const search=async()=>{
    if(!docId || query.trim().length<2)return;
    request.current?.abort();const controller=new AbortController();request.current=controller;
    setBusy(true);setError('');setResult(null);
    try{const value=await api(`/api/sources/${encodeURIComponent(docId)}/search?q=${encodeURIComponent(query.trim())}${investigationId?'&investigationId='+encodeURIComponent(investigationId):''}`,{signal:controller.signal});if(!controller.signal.aborted)setResult(value);}
    catch(e){if(!controller.signal.aborted)setError((e as Error).message);}
    finally{if(!controller.signal.aborted)setBusy(false);}
  };
  return {query, setQuery, result, setResult, busy, error, search};
}

function SourceSearch({docId, state, onOpen}: {docId: string; state: ReturnType<typeof useSourceSearch>; onOpen: (citation: Citation) => void}) {
  const {query, setQuery, result, setResult, busy, error, search} = state;
  return <div className="source-search"><form onSubmit={event=>{event.preventDefault();void search();}}><label htmlFor={`source-search-${docId}`}>Find within this filing</label><div><input id={`source-search-${docId}`} value={query} maxLength={200} placeholder="Cash flow, lease, segment…" onChange={event=>setQuery(event.target.value)} /><button type="submit" className="button small" disabled={busy||query.trim().length<2} aria-label="Search within filing">{busy?<LoaderCircle className="spin" size={14}/>:<Search size={14}/>}</button></div></form>{error&&<p className="source-search-error" role="alert">{error}</p>}{result&&<div className="source-search-results"><div className="search-result-heading" role="status">{result.totalMatches?`${result.matches.length} of ${result.totalMatches} matching pages`:'No matching extracted text'} for “{result.query}”<button type="button" className="icon-button" aria-label="Clear search results" onClick={()=>setResult(null)}><X size={13}/></button></div>{result.matches.length>0?<div className="search-result-list">{result.matches.map(match=><button type="button" key={match.page} onClick={()=>{onOpen({docId,page:match.page});setResult(null);}}><strong>Page {match.page}<small>{match.matchCount} match{match.matchCount===1?'':'es'}</small></strong><span>{match.snippet}</span></button>)}</div>:<p>Search checks extracted text, which can miss charts and scans. Inspect original pages too.</p>}</div>}</div>;
}

export default function EvidenceDesk() {
  const [sources, setSources] = useState<Source[]>([]);
  const [investigations, setInvestigations] = useState<Investigation[]>([]);
  const [capabilities, setCapabilities] = useState<Capabilities>({ canInvestigate: false });
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [active, setActive] = useState<Investigation | null>(null);
  const activeId = useRef<string | null>(null);
  const [question, setQuestionState] = useState('');
  const questionRevision = useRef(0);
  const setQuestion = useCallback((value: string) => {
    questionRevision.current++;
    setQuestionState(value);
  }, []);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [navTab, setNavTab] = useState<'sources' | 'saved'>('sources');
  const [queueOpen,setQueueOpen]=useState(false);
  const [reviewFilter,setReviewFilter]=useState<ReviewFilter>('all');
  // Page-memory only: retain work through navigation without storing user notes on disk.
  const [reviewDrafts, setReviewDrafts] = useState<Map<string, Map<string, ReviewDraft>>>(() => new Map());
  const draftIds = new Set(active ? reviewDrafts.get(active.id)?.keys() : []);
  const [savedOutsideFilter, setSavedOutsideFilter] = useState<ReviewFilter | null>(null);
  const changeReviewDraft = useCallback((investigationId: string, claimId: string, change: SetStateAction<ReviewDraft | null>) => {
    setReviewDrafts(previous => {
      const drafts = new Map(previous.get(investigationId));
      const current = drafts.get(claimId) ?? null;
      const draft = typeof change === 'function' ? change(current) : change;
      if (draft === current) return previous;
      if (draft) drafts.set(claimId, draft); else drafts.delete(claimId);
      const next = new Map(previous);
      if (drafts.size) next.set(investigationId, drafts); else next.delete(investigationId);
      return next;
    });
  }, []);
  const [reviewFocus,setReviewFocus]=useState<string|null>(null);
  const [tab, setTab] = useState<'findings' | 'activity' | 'review'>('findings');
  const [sidebar, setSidebar] = useState(false);
  const [inspector, setInspector] = useState(false);
  const [evidence, setEvidence] = useState<Citation | null>(null);
  const sourceSearch = useSourceSearch(evidence?.docId, active?.id);
  const [pageText, setPageText] = useState('');
  const [pageError, setPageError] = useState('');
  const [imageError, setImageError] = useState(false);
  const [evidenceMode, setEvidenceMode] = useState<'image' | 'text'>('image');
  const [zoom, setZoom] = useState(100);
  const [exporting, setExporting] = useState(false);
  const [connectionPaused, setConnectionPaused] = useState(false);
  const [resumeKey, setResumeKey] = useState(0);
  const [cancelling, setCancelling] = useState(false);
  const [detailLoading,setDetailLoading]=useState(false);
  const [detailError,setDetailError]=useState('');
  const navigation=useRef(0);
  const detailRequest=useRef<AbortController|null>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const mobileNavigation = useMediaQuery('(max-width: 760px)');
  const modalInspector = useMediaQuery('(max-width: 1499px)');
  const navOpener = useRef<HTMLElement | null>(null);
  const inspectorOpener = useRef<HTMLElement | null>(null);
  const workspaceHeading = useRef<HTMLHeadingElement>(null);
  const inspectorToggle = useRef<HTMLButtonElement>(null);
  const focusNewInspector = useRef(false);
  const focusInlineHeading = useCallback((node: HTMLHeadingElement | null) => {
    if (node && focusNewInspector.current) { node.focus(); focusNewInspector.current = false; }
  }, []);
  const openNavigation = (trigger: HTMLElement) => {
    if (mobileNavigation) {
      navOpener.current = trigger;
      setSidebar(true);
    } else document.getElementById('filing-list-search')?.focus();
  };
  const returnInspectorFocus = () => restorePanelFocus(inspectorOpener.current,
    inspectorToggle.current ?? workspaceHeading.current);
  const closeEvidence = () => {
    setInspector(false);
    setEvidence(null);
    if (!modalInspector) returnInspectorFocus();
  };
  const update = useCallback((raw: unknown) => {
    const inv = normalizeInvestigation(raw);
    if (!inv.id) return;
    if (activeId.current === inv.id) setActive(previous => preferInvestigation(previous,inv));
    setInvestigations(previous => { const existing = previous.find(item => item.id === inv.id); return [preferInvestigation(existing,inv), ...previous.filter(item => item.id !== inv.id)]; });
    return inv;
  }, []);
  const boot = useCallback(async () => {
    setLoading(true); setError('');
    try { const data = await api('/api/bootstrap'); setSources((data.sources || []).map(normalizeSource)); setInvestigations((data.investigations || []).map(normalizeInvestigation)); setCapabilities(data.capabilities || { canInvestigate: false }); }
    catch(e) { setError((e as Error).message); } finally { setLoading(false); }
  }, []);
  useEffect(() => { void boot(); }, [boot]);
  const ready=detailsReady(active,detailLoading||!!detailError);
  const followUpBlocked = Boolean(active && !hasFollowUpSourceIdentity(active));
  const composerBlocked = Boolean(active && (!ready || followUpBlocked));
  const status = ready && isRunning(active?.status);
  const id = active?.id;
  useEffect(() => {
    if (!id || !status) return;
    const controller = new AbortController();
    setConnectionPaused(false);
    let pollingInFlight = false;
    let failedAttempts=0;
    let timer: ReturnType<typeof setTimeout>;
    const run = async () => {
      if (controller.signal.aborted) return;
      try {
        const result = await api(`/api/investigations/${id}/advance`, { method: 'POST', signal: controller.signal });
        if (controller.signal.aborted) return;
        const inv = update(result);
        failedAttempts=0;
        setError(previous => previous.startsWith('The connection was interrupted.') ? '' : previous);
        if (inv && isRunning(inv.status)) timer = setTimeout(run, 1000);
      } catch(e) { if (!controller.signal.aborted) { const issue = e as ApiFailure,delay=advanceRetryDelay(issue.status,++failedAttempts); if(delay===null){setConnectionPaused(true);setError(`${issue.message} Progress is paused; review the issue, then retry or stop.`);return;} if (!issue.message.includes('already running')) setError(`The connection was interrupted. Your investigation is saved. ${issue.message}`); timer = setTimeout(run, delay); } }
    };
    timer = setTimeout(run, 200);
    const polling = setInterval(async () => { if (pollingInFlight) return; pollingInFlight = true; try { const data = await api(`/api/investigations/${id}`, { signal: controller.signal }); if (!controller.signal.aborted) update(data); } catch {} finally { pollingInFlight = false; } }, 2500);
    return () => { controller.abort(); clearTimeout(timer); clearInterval(polling); };
  }, [id, status, update, resumeKey]);
  useEffect(()=>()=>detailRequest.current?.abort(),[]);
  useEffect(() => {
    if (!evidence) return;
    const controller = new AbortController(); setPageText(''); setPageError(''); setImageError(false);
    api(`/api/sources/${encodeURIComponent(evidence.docId)}/pages/${evidence.page}${active?.id?'?investigationId='+encodeURIComponent(active.id):''}`, { signal: controller.signal }).then(data => { if (!controller.signal.aborted) setPageText(data.text || 'No extracted text is available for this page.'); }).catch(e => { if (!controller.signal.aborted) setPageError(e.message); });
    return () => controller.abort();
  }, [evidence?.docId, evidence?.page, active?.id]);
  const openEvidence = (citation: Citation, trigger?: HTMLElement) => {
    const opener = trigger ?? document.activeElement;
    if (opener instanceof HTMLElement && !opener.closest('#source-inspector')) {
      inspectorOpener.current = mobileNavigation && opener.closest('#workspace-navigation') ? navOpener.current : opener;
      if (!modalInspector) {
        const heading = document.getElementById('source-inspector-heading');
        if (heading) heading.focus();
        else focusNewInspector.current = true;
      }
    }
    setSidebar(false); setEvidence(citation); setInspector(true); setZoom(100);
  };
  // A saved run's labels must not silently adopt a later catalog's metadata.
  const selectedSources: Source[] = active
    ? active.sourceIds.map(id => active.sourceSnapshot?.sources.find(source => source.id === id) ?? {id,title:id,pageCount:0,url:''})
    : sources.filter(source => selectedIds.includes(source.id));
  const listingSources = active ? selectedSources : sources;
  const source = (active ? active.sourceSnapshot?.sources || [] : sources).find(s => s.id === evidence?.docId);
  const running = ready && isRunning(active?.status);
  const resumable = investigations.find(inv => isRunning(inv.status));
  const allClaims = active?.turns.flatMap(turn => turn.claims) || [];
  const eventCount = active?.turns.reduce((count, turn) => count + turn.events.length, 0) || 0;
  const startNew = () => { setQueueOpen(false);setReviewFocus(null);navigation.current++;detailRequest.current?.abort();setDetailLoading(false);setDetailError('');activeId.current = null; setActive(null); setQuestion(''); setError(''); setSearch(''); setTab('findings'); setNavTab('sources'); setSidebar(false);setInspector(false);setEvidence(null);setConnectionPaused(false); inputRef.current?.focus(); };
  const loadInvestigation = async (inv: Investigation) => {
    setSavedOutsideFilter(null);
    setQueueOpen(false);setReviewFocus(null);
    const generation=++navigation.current;detailRequest.current?.abort();const controller=new AbortController();detailRequest.current=controller;
    if(activeId.current !== inv.id){setInspector(false);setEvidence(null);setEvidenceMode('image');setZoom(100);}
    setError('');setDetailError('');setDetailLoading(true);setConnectionPaused(false); activeId.current = inv.id; setActive(inv); setTab('findings'); setSidebar(false); setQuestion('');
    try { const data=await api(`/api/investigations/${inv.id}`,{signal:controller.signal});if(!controller.signal.aborted&&navigation.current===generation){update(data);return normalizeInvestigation(data);} }
    catch(e) { if(!controller.signal.aborted&&navigation.current===generation)setDetailError((e as Error).message); }
    finally{if(!controller.signal.aborted&&navigation.current===generation)setDetailLoading(false);}
  };
  const showReview = (claim: Claim) => {
    setSavedOutsideFilter(null);
    setTab('review');
    setReviewFilter('all');
    setReviewFocus(claim.id);
    // At desktop widths the claim and its page fit alongside one another.
    const page = claim.citations[0];
    setEvidence(!modalInspector && page ? page : null);
    setInspector(Boolean(!modalInspector && page));
    setEvidenceMode('image');
    setZoom(100);
  };
  const openQueuedFinding = async (item: ReviewQueueItem) => {
    const entry = investigations.find(inv => inv.id === item.investigationId) ?? normalizeInvestigation(item.investigation);
    const loaded = await loadInvestigation(entry);
    if (!loaded) return;
    const claim = loaded.turns.flatMap(turn => turn.claims).find(finding => finding.id === item.claim.id);
    if (claim) showReview(claim);
  };
  const openQueuedEvidence = async (item: ReviewQueueItem, citation: Citation) => {
    const entry = investigations.find(inv => inv.id === item.investigationId) ?? normalizeInvestigation(item.investigation);
    const loaded = await loadInvestigation(entry);
    // loadInvestigation returns nothing after failure or a superseding navigation.
    if (!loaded) return;
    const claim = loaded.turns.flatMap(turn => turn.claims).find(finding => finding.id === item.claim.id);
    const currentCitation = claim?.citations.find(page => page.docId === citation.docId && page.page === citation.page);
    if (!claim || !currentCitation || !loaded.sourceIds.includes(currentCitation.docId)) {
      setError('This finding or citation has changed. Review the loaded investigation before inspecting its evidence.');
      return;
    }
    showReview(claim);
    setEvidenceMode('image');
    openEvidence(currentCitation);
  };
  const focusReview = useCallback((target: HTMLElement | null) => {
    if (!target) return;
    inspectorOpener.current = target;
    target.focus({preventScroll: true});
    target.scrollIntoView({block: 'center'});
  }, []);
  const submit = async () => {
    if (question.trim().length < 8 || busy || running || composerBlocked || !capabilities.canInvestigate || (!active && !selectedIds.length)) return;
    const generation=navigation.current;
    const submittedQuestionRevision=questionRevision.current;
    setBusy(true); setError('');
    try { const data = await api(active ? `/api/investigations/${active.id}/turns` : '/api/investigations', { method: 'POST', body: JSON.stringify(active ? { question: question.trim() } : { question: question.trim(), sourceIds: selectedIds }) });
      const inv = normalizeInvestigation(data); if(navigation.current===generation){activeId.current = inv.id;if(questionRevision.current===submittedQuestionRevision)setQuestion(''); setTab('findings'); setNavTab('saved');}update(data);
    } catch(e) { if(navigation.current===generation)setError((e as Error).message); } finally { setBusy(false); }
  };
  const saveReview = async (submission: ReviewSubmission) => {
    if (!active || !ready) throw new Error('Load the saved investigation before reviewing.');
    const result = update(await api(`/api/investigations/${active.id}/reviews`, {
      method: 'PUT', body: JSON.stringify(submission),
    }));
    const saved = result?.reviews.find(review => review.claimId === submission.claimId);
    if (!saved) throw new Error('Could not confirm the saved review. Reload the investigation.');
    const claim = active.turns.flatMap(turn => turn.claims).find(item => item.id === submission.claimId);
    if (activeId.current === active.id && claim && !matchesReviewFilter(claim, saved, reviewFilter)) setSavedOutsideFilter(reviewFilter);
    return saved;
  };
  const loadLatestReview = async (claimId: string) => {
    if (!active || !ready) throw new Error('Load the saved investigation before reviewing.');
    const result = update(await api(`/api/investigations/${active.id}`));
    return result?.reviews.find(review => review.claimId === claimId);
  };
  const download = async (format: string) => { if (!active||!ready) return;const generation=navigation.current; setExporting(true); try { const response = await fetch(`/api/investigations/${active.id}/export?format=${format}`); if (!response.ok) throw new Error('Export failed. Please retry.'); const blob = await response.blob(); const link = document.createElement('a'); link.href = URL.createObjectURL(blob); link.download = `evidence-desk-${active.id}${format === 'raw' ? '-api-archive' : ''}.${format === 'markdown' ? 'md' : format === 'raw' ? 'ndjson' : 'json'}`; link.click(); setTimeout(() => URL.revokeObjectURL(link.href), 1000); } catch(e) { if(navigation.current===generation)setError((e as Error).message); } finally { setExporting(false); } };
  const cite = (c: Citation, i: number) => <button className="citation" key={`${c.docId}-${c.page}-${i}`} onClick={event => openEvidence(c, event.currentTarget)} title={selectedSources.find(s => s.id === c.docId)?.title || c.docId}><FileText size={12} />{selectedSources.find(s => s.id === c.docId)?.issuer || c.docId} · p. {c.page}</button>;
  const renderClaim = (claim: Claim, review = false) => {
    const saved = active?.reviews.find(annotation => annotation.claimId === claim.id);
    const turn = review && claim.calculationIds?.length ? active?.turns.find(item => item.claims.includes(claim)) : undefined;
    const calculations = turn?.calculations.filter(calc => claim.calculationIds?.includes(calc.id)) ?? [];
    return <article ref={review && reviewFocus === claim.id ? focusReview : undefined} id={review ? `review-${claim.id}` : undefined} tabIndex={review ? -1 : undefined}
      aria-labelledby={review ? `review-text-${claim.id}` : undefined} className={`claim-card ${review && reviewFocus === claim.id ? 'review-focused' : ''}`} key={claim.id}>
      <div className="claim-heading"><span className="eyebrow">Agent finding</span>
        {claim.status && <span className="claim-assessment">Agent: {human(claim.status)}</span>}</div>
      <p id={review ? `review-text-${claim.id}` : undefined}>{claim.text}</p>
      <div className="citations">{claim.citations.map(cite)}
        {!claim.citations.length && <span className="muted small-text">No source citation provided</span>}</div>
      {calculations.length > 0 && <details className="review-calculations"><summary>Linked calculations ({calculations.length})</summary>
        {calculations.map(calc => <div className="calculation" key={calc.id}>{calc.label && <strong>{calc.label}</strong>}
          <code>{calc.expression}</code><CalculationResult value={calc.result} /><div className="citations">{calc.citations?.map(cite)}</div></div>)}</details>}
      {review ? <ClaimReview claimId={claim.id} saved={saved} edits={reviewDrafts.get(active!.id)?.get(claim.id) ?? null}
        onSave={saveReview} onLoadLatest={loadLatestReview} onDraftChange={change => changeReviewDraft(active!.id, claim.id, change)} />
        : <div className="claim-review-action">{saved && <span className="review-mark"><ShieldCheck size={13} />Reviewer verdict · {human(saved.verdict)}</span>}
          <button type="button" className="text-button" onClick={() => showReview(claim)}>{saved ? 'Edit review' : 'Review finding'}</button></div>}
    </article>;
  };
  const reviewItems = allClaims.map(claim => ({
    claim, matches: matchesReviewFilter(claim, active?.reviews.find(review => review.claimId === claim.id), reviewFilter),
  })).filter(item => item.matches || draftIds.has(item.claim.id));
  const matchingCount = reviewItems.filter(item => item.matches).length;
  const draftsOutsideFilter = reviewItems.length - matchingCount;

  return <div className="desk-shell">
    <header className="topbar"><button className="icon-button mobile-menu" aria-label="Open navigation" aria-haspopup="dialog" aria-expanded={sidebar} aria-controls={sidebar ? "workspace-navigation" : undefined} onClick={event => openNavigation(event.currentTarget)}><PanelLeft size={20} /></button><a className="brand" href="/" aria-label="Evidence Desk home"><span className="brand-symbol">ed<span>·</span></span><span><strong>Evidence Desk</strong><small>INDIAN FINANCE BENCH</small></span></a><div className="topbar-center"><span className="tiny-dot" />Financial investigation workspace</div><div className="topbar-actions"><a className="quiet-link benchmark-link" href="https://india-finance-task-review.helpless-silly98.chatgpt.site/" target="_blank" rel="noreferrer">Task library<ExternalLink size={13} /></a><button className="button outline small" onClick={startNew}><Plus size={16} /><span>New investigation</span></button></div></header>
    <ResponsivePanel id="workspace-navigation" label="Workspace navigation" className={`sidebar ${sidebar ? 'is-open' : ''}`}
      backdrop="drawer-backdrop" modal={mobileNavigation} open={sidebar}
      onDismiss={() => setSidebar(false)} onReturnFocus={() => restorePanelFocus(navOpener.current, workspaceHeading.current)}>
      <div className="sidebar-intro"><span className="eyebrow">YOUR WORKSPACE</span><button className="icon-button sidebar-close" onClick={() => setSidebar(false)} aria-label="Close navigation"><X size={17} /></button><h2>Start with the source.</h2><p>Choose filings. Ask a question.<br />Follow every claim to its evidence.</p></div><div className="segmented"><button className={navTab === 'sources' ? 'selected' : ''} onClick={() => setNavTab('sources')}><BookOpen size={14} />Sources <span>{listingSources.length}</span></button><button className={navTab === 'saved' ? 'selected' : ''} onClick={() => setNavTab('saved')}><Layers size={14} />Saved <span>{investigations.length}</span></button></div><button className={`review-queue-link ${queueOpen?'selected':''}`} onClick={()=>{navigation.current++;detailRequest.current?.abort();setQueueOpen(true);setSidebar(false);setInspector(false);setEvidence(null);setError('');}}><ShieldCheck size={15}/>Review queue</button><div className="sidebar-search"><Search size={16} /><input id="filing-list-search" aria-label={`Search ${navTab}`} value={search} onChange={e => setSearch(e.target.value)} placeholder={navTab === 'sources' ? 'Search company or filing' : 'Find an investigation'} /></div>
      <div className="sidebar-list">{loading ? <div className="loading-state"><LoaderCircle className="spin" size={20} />Loading your workspace…</div> : navTab === 'sources' ? <><div className="list-label">{active ? `${selectedSources.length} sources in this investigation` : `${selectedIds.length} selected · up to ${capabilities.maxSources || 4}`}{active && <button className="text-button" onClick={startNew}>Start new to change sources</button>}<span>{active ? 'SAVED SOURCE REFERENCES' : 'ORIGINAL FILINGS'}</span></div>{listingSources.filter(s => `${s.title} ${s.issuer} ${s.period}`.toLowerCase().includes(search.toLowerCase())).map(s => { const selected = (active?.sourceIds || selectedIds).includes(s.id); return <div key={s.id} className={`source-card ${selected ? 'selected' : ''}`}><label className="source-select"><input type="checkbox" checked={selected} disabled={!!active || (!selected && selectedIds.length >= (capabilities.maxSources || 4))} onChange={() => setSelectedIds(ids => selected ? ids.filter(id => id !== s.id) : [...ids, s.id])} /><span><span className="issuer-label">{s.issuer || 'Financial filing'}</span><strong>{s.title}</strong><small>{[s.period, s.pageCount ? `${s.pageCount} pages` : 'Historical identity not captured'].filter(Boolean).join(' · ')}</small></span></label><button className="source-preview" onClick={event => openEvidence({docId:s.id,page:1}, event.currentTarget)}><BookOpen size={13} />Inspect filing</button></div>; })}{listingSources.length > 0 && !listingSources.some(s => `${s.title} ${s.issuer} ${s.period}`.toLowerCase().includes(search.toLowerCase())) && <p className="sidebar-empty">No filings match this search.</p>}{!listingSources.length && <p className="sidebar-empty">No source documents are available yet. Refresh to check again.</p>}</> : <>{investigations.filter(inv => inv.title.toLowerCase().includes(search.toLowerCase())).map(inv => <button key={inv.id} className={`saved-card ${active?.id === inv.id ? 'selected' : ''}`} onClick={() => void loadInvestigation(inv)}><span className="saved-date">{date(inv.updatedAt || inv.createdAt)}</span><strong>{inv.title}</strong><Status value={inv.status} /></button>)}{investigations.length > 0 && !investigations.some(inv => inv.title.toLowerCase().includes(search.toLowerCase())) && <p className="sidebar-empty">No investigations match this search.</p>}{!investigations.length && <div className="sidebar-empty"><Layers size={24} /><p>Your investigations will appear here, with their evidence and reviews.</p></div>}</>}</div><div className="sidebar-foot"><ShieldCheck size={17} /><div>Evidence you can inspect.<small>Original pages. Visible tool activity. Saved reviews.</small></div></div>
    </ResponsivePanel>
    <main className={`main-workspace ${evidence ? 'has-evidence' : ''}`}>
      <div className="workspace-heading"><div><div className="eyebrow">{queueOpen?'YOUR SAVED INVESTIGATIONS':active ? 'INVESTIGATION' : 'RESEARCH, WITH A PAPER TRAIL'}</div><h1 ref={workspaceHeading} tabIndex={-1}>{queueOpen?'Review queue':active ? 'Follow the evidence.' : 'A better question starts here.'}</h1></div>{!queueOpen && active && ready && <details className="export-menu"><summary className="button outline small"><Download size={15} />Export<ChevronDown size={12} /></summary><div><button disabled={exporting} onClick={() => void download('markdown')}>Readable report (.md)</button><button disabled={exporting} onClick={() => void download('json')}>Investigation record (.json)</button><button disabled={exporting} onClick={() => void download('raw')}>Exact API archive (.ndjson)<small>May be large; contains original page images.</small></button></div></details>}</div>
      {error && <div role="alert" className="error-banner"><CircleAlert size={18} /><div>{error}{!sources.length && <button className="text-button" onClick={() => void boot()}>Retry connection</button>}{/sign in/i.test(error) && <a href="/signin-with-chatgpt?return_to=/" target="_top">Sign in with ChatGPT</a>}</div><button className="icon-button" aria-label="Dismiss error" onClick={() => setError('')}><X size={16} /></button></div>}
      {!active && resumable && <div className="resume-banner"><ActivityIcon size={18} /><div><strong>You have an investigation in progress.</strong><p>{resumable.title}</p><span>Open the saved investigation to continue following its progress.</span></div><button className="button outline small" onClick={() => void loadInvestigation(resumable)}>Resume investigation</button></div>}
      {active && ready && followUpBlocked && <div className="capability-banner" role="status"><CircleAlert size={17}/><div><strong>Source identity unavailable</strong><p>Historical source identity is missing or invalid. Start a new investigation to use current filings. Saved findings, reviews and exports remain available.</p><button className="text-button" onClick={startNew}>Start new investigation</button></div></div>}
      {!loading && !capabilities.canInvestigate && <div className="capability-banner"><CircleAlert size={17} /><div><strong>Live investigations are not available yet.</strong><p>{capabilities.reason || 'The model connection needs to be configured. You can still inspect sources and review saved work.'}</p></div></div>}
      {queueOpen?<ReviewQueue onReview={item=>void openQueuedFinding(item)} onInspect={(item,citation)=>void openQueuedEvidence(item,citation)}/>:active && !ready ? <div className="detail-loading" role="status">{detailLoading ? <LoaderCircle size={25} className="spin" /> : <CircleAlert size={25} />}<h2>{detailLoading ? 'Opening saved investigation…' : 'Investigation details unavailable'}</h2><p>{active.title}</p><p>{detailLoading ? 'Loading findings, source activity and expert reviews before continuing.' : detailError || 'The saved record has not loaded yet.'}</p>{!detailLoading && <button className="button outline small" onClick={()=>void loadInvestigation(active)}>Retry loading investigation</button>}</div> : active ? <><div className="investigation-context"><div className="context-top"><Status value={active.status} /><span>{selectedSources.length} source{selectedSources.length !== 1 ? 's' : ''}</span>{active.model && <span>{active.model}</span>}</div><p>{active.title}</p><div className="source-chips">{selectedSources.map(s => <button key={s.id} onClick={event => openEvidence({docId:s.id,page:1}, event.currentTarget)}><FileText size={12} />{s.issuer || s.title}</button>)}</div></div><Tabs.Root value={tab} onValueChange={value => setTab(value as typeof tab)}>
        <Tabs.List className="workspace-tabs" aria-label="Investigation views">
          <Tabs.Trigger value="findings" className={tab === 'findings' ? 'active' : ''}><MessageSquare size={16} />Findings{allClaims.length > 0 && <span>{allClaims.length}</span>}</Tabs.Trigger>
          <Tabs.Trigger value="activity" className={tab === 'activity' ? 'active' : ''}><ActivityIcon size={16} />Activity{eventCount > 0 && <span>{eventCount}</span>}</Tabs.Trigger>
          <Tabs.Trigger value="review" className={tab === 'review' ? 'active' : ''}><ShieldCheck size={16} />Review<span>{active.reviews.length}</span></Tabs.Trigger>
        </Tabs.List>
        <Tabs.Content value="findings" className="investigation-content">
        {tab === 'findings' && active.turns.map((turn, i) => <section className="turn-section" key={turn.id}><div className="question-block"><span className="eyebrow">{i === 0 ? 'YOUR QUESTION' : `FOLLOW-UP ${i}`}</span><p>{turn.question}</p></div>{turn.summary && <div className="answer-summary"><span className="eyebrow">INVESTIGATION SUMMARY</span><p>{turn.summary}</p></div>}{turn.claims.map(claim => renderClaim(claim))}{turn.calculations.length > 0 && <div className="calculation-section"><h3>Calculations</h3>{turn.calculations.map(c => <div className="calculation" key={c.id}>{c.label && <strong>{c.label}</strong>}<code>{c.expression}</code><CalculationResult value={c.result} /><div className="citations">{c.citations?.map(cite)}</div></div>)}</div>}{turn.error && <div className="error-banner"><CircleAlert size={18} /><div>{turn.error}<p>{followUpBlocked ? 'Start a new investigation with current sources to ask another question.' : 'Try a narrower follow-up or start a new investigation with different sources.'}</p>{!running && !followUpBlocked && <button className="text-button" onClick={() => { setQuestion(turn.question); inputRef.current?.focus(); }}>Reuse this question in a new follow-up</button>}</div></div>}{isRunning(turn.status) && <div className="working-state" role="status"><LoaderCircle className="spin" size={21} /><div><strong>{connectionPaused ? 'Investigation paused' : 'Investigating your sources'}</strong><p>{connectionPaused ? 'Resolve the connection message, then retry or stop. Your current findings are saved.' : turn.events.at(-1)?.message || 'The agent is working. Open Activity to follow its source reads and calculations.'}</p></div></div>}{turn.status === 'cancelled' && <p className="muted small-text">Investigation stopped. Any findings above are retained.</p>}</section>)}
        </Tabs.Content>
        <Tabs.Content value="activity" className="investigation-content">
        {tab === 'activity' && <div className="activity-content"><div className="section-intro"><h3>The investigation, step by step.</h3><p>Source navigation, calculations and returned results. These are tool records, not private model reasoning.</p></div>{active.turns.map((turn, ti) => <section key={turn.id}><div className="activity-turn">{ti === 0 ? 'Initial investigation' : `Follow-up ${ti}`}<Status value={turn.status} /></div>{turn.events.map((event, ei) => <article className="activity-event" key={event.id}><span className="event-number">{String(ei + 1).padStart(2,'0')}</span><div><div className="event-header"><strong>{human(event.tool || event.type)}</strong>{event.at && <time>{new Date(event.at).toLocaleTimeString(undefined,{hour:'2-digit',minute:'2-digit'})}</time>}</div>{event.message && <p>{event.message}</p>}{(event.arguments !== undefined || event.result !== undefined) && <details><summary>Inspect tool input and result</summary>{event.arguments !== undefined && <><span className="json-label">INPUT</span><Json value={event.arguments} /></>}{event.result !== undefined && <><span className="json-label">RESULT</span><Json value={event.result} /></>}</details>}</div></article>)}{!turn.events.length && <p className="muted small-text">{isRunning(turn.status) ? 'Waiting for the first tool event…' : 'No tool events were recorded.'}</p>}{!!turn.rawResponseCount && !turn.rawResponses?.length && <p className="archive-note"><ShieldCheck size={13} />{turn.rawResponseCount} provider responses archived. Use Export → Exact API archive to download original exchanges and page images.</p>}{!!turn.rawResponses?.length && <details className="raw-responses"><summary>Provider responses · {turn.rawResponses.length}</summary><p className="small-text muted">Recorded response fields. Sensitive credential fields are redacted.</p><Json value={turn.rawResponses} /></details>}</section>)}</div>}
        </Tabs.Content>
        <Tabs.Content value="review" className="investigation-content" forceMount={draftIds.size ? true : undefined}
          hidden={tab !== 'review'} inert={tab !== 'review'}>
        {(tab === 'review' || draftIds.size > 0) && <><div className="section-intro"><h3>Review findings</h3><p>Open a cited page, check the claim and any linked calculation, then record your verdict. Your correction and notes stay with the original finding.</p></div><div className="queue-toolbar"><label>Show findings<select aria-label="Investigation review filter" value={reviewFilter} onChange={e=>{setReviewFilter(e.target.value as ReviewFilter);setReviewFocus(null);setSavedOutsideFilter(null);}}>{REVIEW_FILTERS.map(item=><option key={item.value} value={item.value}>{item.label}</option>)}</select></label><span>{matchingCount} matching {matchingCount === 1 ? 'finding' : 'findings'}{draftsOutsideFilter > 0 && ` · ${draftsOutsideFilter} unsaved ${draftsOutsideFilter === 1 ? 'draft' : 'drafts'} outside this filter`}</span></div>{savedOutsideFilter === reviewFilter && <p role="status">Review saved. This finding is outside the selected filter.</p>}{reviewItems.map(({claim}) => renderClaim(claim,true))}{!!allClaims.length && !reviewItems.length && <p className="empty-panel" role="status">No findings match this filter.</p>}{!allClaims.length && <div className="empty-panel"><ShieldCheck size={28} /><h3>No findings to review yet.</h3><p>Claim-level reviews become available when the agent returns findings.</p></div>}</>}
        </Tabs.Content>
      </Tabs.Root></> : <div className="welcome"><div className="welcome-graphic"><span className="paper paper-back" /><span className="paper paper-front"><span /><span /><span /><span className="paper-highlight" /><span /><i><Check size={18} /></i></span><span className="graphic-note">Every finding has a trail.</span></div><div className="eyebrow">FROM QUESTION TO VERIFIABLE ANSWER</div><h2>Read between the lines.<br /><em>Then check the source.</em></h2><p className="welcome-description">Investigate financial filings with an agent that shows its work. Inspect original pages, trace calculations and bring your own judgment.</p><div className="welcome-steps"><div><span>01</span><strong>Select sources</strong><p>Choose the filings that frame your question.</p></div><div><span>02</span><strong>Investigate</strong><p>Follow the agent’s reads, findings and calculations.</p></div><div><span>03</span><strong>Review evidence</strong><p>Inspect pages and record your assessment.</p></div></div><div className="investigation-starters"><span className="eyebrow">FIVE EDITORIAL INVESTIGATION STARTERS</span><p className="starter-disclosure">Source-grounded questions prepared by the project editor. These are not completed model runs or verified answers. Preparing a question selects its filings; it does not call the model.</p>{investigationStarters.map(starter=><article className="starter-card" key={starter.id}><span className="issuer-label">{starter.issuer}</span><h3>{starter.title}</h3><p>{starter.question}</p><details><summary>What to inspect</summary><p>{starter.reviewFocus}</p></details><div className="citations">{starter.pages.map(page=><button className="citation" key={`${page.docId}-${page.page}`} onClick={event=>openEvidence(page, event.currentTarget)}><BookOpen size={12}/>Inspect p. {page.page}</button>)}</div><button className="button outline small" onClick={()=>{setSelectedIds([...starter.sourceIds]);setQuestion(starter.question);inputRef.current?.focus();}}><Plus size={14}/>Prepare question</button></article>)}</div></div>}
      {!queueOpen&&<div className="composer-wrap">{connectionPaused && running && <div className="connection-paused"><CircleAlert size={15} /><span>Progress is paused. Your saved work is intact.</span><button className="text-button" onClick={() => {setError('');setResumeKey(k => k + 1);}}>Retry connection</button></div>}<div className="composer-meta"><span>{followUpBlocked ? 'FOLLOW-UP UNAVAILABLE' : active ? 'CONTINUE THE INVESTIGATION' : 'ASK YOUR QUESTION'}</span><button onClick={event => { setNavTab('sources'); openNavigation(event.currentTarget); }}><FileText size={12} />{selectedSources.length} source{selectedSources.length !== 1 ? 's' : ''} {active ? 'in context' : 'selected'}</button></div><form className="composer" onSubmit={e => { e.preventDefault(); void submit(); }}><textarea ref={inputRef} disabled={composerBlocked} aria-describedby="composer-guidance" aria-label={active ? 'Follow-up question' : 'Investigation question'} placeholder={active ? 'Ask a follow-up. Challenge a finding. Explore another angle…' : 'What would you like to understand about these filings?'} value={question} onChange={e => setQuestion(e.target.value)} rows={3} maxLength={4000} onKeyDown={e => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); void submit(); } }} /><div className="composer-bottom"><span id="composer-guidance">{active&&!ready ? 'Load the saved details before continuing.' : followUpBlocked ? 'Start a new investigation to use current filings.' : running ? connectionPaused ? 'Reconnect or stop this investigation to continue.' : 'Keep this workspace open while the agent works.' : !active && !selectedIds.length ? 'Select at least one source to begin.' : question.trim().length > 0 && question.trim().length < 8 ? 'Use at least 8 characters for your question.' : 'Answers are grounded in your selected filings.'}</span>{running ? <button type="button" className="button outline" disabled={cancelling} onClick={async () => { const generation=navigation.current;setCancelling(true); try { update(await api(`/api/investigations/${active!.id}/cancel`,{method:'POST'})); if(navigation.current===generation)setConnectionPaused(false); } catch(e) { if(navigation.current===generation)setError((e as Error).message); } finally { setCancelling(false); } }}><Square size={13} />{cancelling ? 'Stopping…' : 'Stop'}</button> : <button className="button" type="submit" disabled={busy || composerBlocked || question.trim().length < 8 || !capabilities.canInvestigate || (!active && !selectedIds.length)}>{busy ? <LoaderCircle size={15} className="spin" /> : <Send size={15} />}{active ? 'Ask follow-up' : 'Investigate'}</button>}</div></form><div className="composer-foot"><span><ShieldCheck size={11} />Inspect the evidence before relying on a finding.</span><span>{followUpBlocked ? 'Saved findings and reviews remain available.' : '⌘ / Ctrl + Enter to send'}</span></div></div>}
    </main>
    {evidence && <>
      {modalInspector && !inspector && <button ref={inspectorToggle} className="inspector-toggle" aria-haspopup="dialog"
        onClick={event => { inspectorOpener.current = event.currentTarget; setInspector(true); }}>
        <BookOpen size={16} />Open evidence</button>}
      <ResponsivePanel id="source-inspector" label="Source inspector" className={`evidence-panel ${inspector ? 'is-open' : ''}`}
        backdrop="inspector-backdrop" modal={modalInspector} open={inspector}
        onDismiss={() => setInspector(false)} onReturnFocus={returnInspectorFocus}>
        <div className="evidence-heading"><span className="eyebrow">SOURCE INSPECTOR</span><button className="icon-button" aria-label="Close evidence viewer" onClick={closeEvidence}><X size={18} /></button><h2 id="source-inspector-heading" ref={focusInlineHeading} tabIndex={-1}>{source?.issuer || 'Original document'}</h2><p>{source?.title || evidence.docId}</p>{source?.url && <a href={source.url} target="_blank" rel="noreferrer">Open original filing<ExternalLink size={12} /></a>}{source?.sha256 && <details className="source-provenance"><summary>Document fingerprint</summary><p>{active ? 'SHA-256 captured when this investigation was created. External issuer links may change; compare the downloaded file digest.' : 'SHA-256 of the current prepared PDF.'}</p><code>{source.sha256}</code></details>}</div><SourceSearch docId={evidence.docId} state={sourceSearch} onOpen={citation=>{openEvidence(citation);setEvidenceMode('image');}} /><div className="page-toolbar"><label>Page<PhysicalPageInput key={evidence.docId} page={evidence.page} max={source?.pageCount || 9999}
          onPage={page => setEvidence({docId:evidence.docId,page})} /><span>/ {source?.pageCount || '—'}</span></label><div className="page-modes"><button className={evidenceMode === 'image' ? 'active' : ''} onClick={() => setEvidenceMode('image')}>Original</button><button className={evidenceMode === 'text' ? 'active' : ''} onClick={() => setEvidenceMode('text')}>Text</button></div></div><div className="page-caption">Physical PDF page · Full, unaltered source</div>{evidence.quote && <div className="quoted-evidence"><span className="eyebrow">CITED EXCERPT</span><blockquote>{evidence.quote}</blockquote></div>}<div className="page-canvas">{evidenceMode === 'image' ? imageError ? <div className="empty-panel"><FileText size={30} /><h3>Page image unavailable</h3><p>{pageError || 'The page image could not be loaded. Try the extracted text.'}</p><button className="button outline small" onClick={() => setEvidenceMode('text')}>Read page text</button><button className="text-button" onClick={() => setImageError(false)}>Retry image</button></div> : <img key={`${active?.id || 'catalog'}-${evidence.docId}-${evidence.page}`} src={`/api/sources/${encodeURIComponent(evidence.docId)}/pages/${evidence.page}/image${active?.id?'?investigationId='+encodeURIComponent(active.id):''}`} alt={`${source?.title || 'Source document'}, physical page ${evidence.page}`} style={{width:`${zoom}%`,maxWidth:'none'}} onError={() => setImageError(true)} /> : <div className="source-text"><span className="eyebrow">EXTRACTED TEXT · PAGE {evidence.page}</span><p>Text can omit visual structure. Use the original page to verify tables and figures.</p><pre>{pageError || pageText || 'Loading page text…'}</pre></div>}</div><div className="evidence-footer"><div><button className="icon-button" aria-label="Zoom out" disabled={zoom <= 50} onClick={() => setZoom(z => Math.max(50,z-25))}><ZoomOut size={16} /></button><span>{zoom}%</span><button className="icon-button" aria-label="Zoom in" disabled={zoom >= 250} onClick={() => setZoom(z => Math.min(250,z+25))}><ZoomIn size={16} /></button></div><button className="text-button" onClick={() => setZoom(100)}><RotateCcw size={12} />Reset</button></div>
      </ResponsivePanel></>}
  </div>;
}
