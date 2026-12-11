import assert from 'node:assert/strict';
import { after, afterEach, test } from 'node:test';
import { JSDOM } from 'jsdom';
import { act, createElement, useState } from 'react';
import type { Review } from '../components/ui-types';
import type { ReviewDraft, ReviewSubmission } from '../components/claim-review';

const dom = new JSDOM('<!doctype html><body></body>', {url: 'https://desk.test', pretendToBeVisual: true});
const { window } = dom;
window.HTMLElement.prototype.scrollIntoView = () => {}; // JSDOM has no layout engine.
// Install the DOM before React DOM and Radix choose their effect implementations.
Object.assign(globalThis, {window, document: window.document, IS_REACT_ACT_ENVIRONMENT: true});
for (const key of ['Element','HTMLElement','HTMLInputElement','HTMLTextAreaElement','Event','CustomEvent',
  'MouseEvent','KeyboardEvent','MutationObserver','Node','NodeFilter','Document','DocumentFragment'] as const) {
  Object.defineProperty(globalThis, key, {configurable: true, value: window[key]});
}
Object.assign(globalThis, {
  getComputedStyle: window.getComputedStyle.bind(window),
  requestAnimationFrame: window.requestAnimationFrame.bind(window),
  cancelAnimationFrame: window.cancelAnimationFrame.bind(window),
});
const { createRoot } = await import('react-dom/client');
const { default: EvidenceDesk } = await import('../components/evidence-desk');
const { default: ClaimReview } = await import('../components/claim-review');

let width = 1600;
const mediaListeners = new Set<() => void>();
window.matchMedia = (query: string) => ({
  matches: width <= Number(query.match(/max-width: (\d+)px/)?.[1]), media: query,
  addEventListener: (_: string, listener: () => void) => mediaListeners.add(listener),
  removeEventListener: (_: string, listener: () => void) => mediaListeners.delete(listener),
}) as unknown as MediaQueryList;

const source = {id:'hul_fy25_results', title:'Test filing', issuer:'Test issuer', pageCount:20,url:'https://issuer.example/filing.pdf',sha256:'a'.repeat(64)};
const saved = {id:'saved', status:'completed', title:'Completed example', sourceIds:[source.id],sourceSnapshot:{version:1,capturedAt:'2026-12-11T00:00:00Z',sources:[source]},sourceProvenance:{status:'captured',message:'Source identity captured at creation.'}};
let root: ReturnType<typeof createRoot>;
const unexpectedRequests: string[] = [];
async function mount(viewportWidth: number, fixture?: (path: string, options?: RequestInit) => Response | Promise<Response> | undefined) {
  width = viewportWidth;
  globalThis.fetch = async (url, options) => {
    const path = String(url);
    const response = fixture?.(path, options);
    if (response) return response;
    if (!options?.method || options.method === 'GET') {
      if (path === '/api/bootstrap') return Response.json({sources:[source], investigations:[{...saved,summaryOnly:true}], capabilities:{canInvestigate:false}});
      if (path === '/api/sources/hul_fy25_results/search?q=cash') return Response.json({
        query:'cash', totalMatches:1, matches:[{page:19,matchCount:1,snippet:'sample cash flow'}],
      });
      if (path === '/api/investigations/saved') return Response.json({...saved, turns:[{id:'first', question:'Completed example', status:'completed', summary:'Saved answer'}]});
      if (/^\/api\/sources\/hul_fy25_results\/pages\/\d+(?:\?investigationId=[A-Za-z0-9_-]+)?$/.test(path)) return Response.json({text:'Filing text'});
    }
    unexpectedRequests.push(path);
    throw Error('Unexpected test request');
  };
  const container = document.body.appendChild(document.createElement('div'));
  root = createRoot(container);
  await act(async () => root.render(createElement(EvidenceDesk)));
}
afterEach(async () => {
  await act(async () => root.unmount());
  await settle();
  document.body.replaceChildren();
  assert.deepEqual(unexpectedRequests.splice(0), []);
});
after(() => dom.window.close());
function element<T extends HTMLElement = HTMLButtonElement>(selector: string): T {
  const node = document.querySelector<T>(selector);
  assert.ok(node, selector);
  return node;
}
async function settle() {
  // Radix defers roving tab focus and dialog focus restoration by one timer.
  await act(() => new Promise<void>(resolve => setTimeout(resolve, 5)));
}
async function click(button: HTMLElement) {
  await act(async () => { button.focus(); button.click(); });
  await settle();
}
async function key(target: HTMLElement, key: string) {
  await act(async () => { target.dispatchEvent(new window.KeyboardEvent('keydown',{key,bubbles:true,cancelable:true})); });
  await settle();
}
async function fillInput(input: HTMLInputElement, draft: string) {
  await act(async () => {
    input.focus();
    Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,'value')!.set!.call(input,draft);
    input.dispatchEvent(new window.Event('input',{bubbles:true}));
  });
  assert.equal(input.value,draft);
}

test('physical page input and original image agree after clamping, blank input, and page changes', async () => {
  await mount(1600);
  const opener = element('.source-preview');
  await click(opener);
  assert.equal(document.activeElement,element('#source-inspector-heading'));
  const input = element<HTMLInputElement>('[aria-label="Physical PDF page"]');
  const checkPage = (page: number) => {
    assert.equal(input.value, String(page));
    assert.equal(element<HTMLImageElement>('.page-canvas img').getAttribute('src'), `/api/sources/${source.id}/pages/${page}/image`);
  };
  await fillInput(input,'0');
  await act(async () => input.blur());
  checkPage(1);
  await fillInput(input,'20');
  await key(input,'Enter');
  checkPage(20);
  assert.equal(document.activeElement,input);
  await fillInput(input,'22');
  await act(async () => input.blur());
  checkPage(20);
  await fillInput(input,'');
  await key(input,'Enter');
  checkPage(20);
  await fillInput(input,'8.9');
  await key(input,'Enter');
  checkPage(8);
  await click(element('#source-inspector [aria-label="Close evidence viewer"]'));
  assert.equal(document.querySelector('#source-inspector'),null);
  assert.equal(document.activeElement,opener);
});

test('mobile panels isolate focus, transfer it between panels, and restore it when dismissed', async () => {
  await mount(720);
  const trigger = element('[aria-label="Open navigation"]');
  assert.equal(document.querySelector('#workspace-navigation'),null);
  await click(trigger);
  const navigation = element('#workspace-navigation[role="dialog"][aria-modal="true"]');
  assert.equal(document.getElementById(navigation.getAttribute('aria-labelledby')!)?.textContent,'Workspace navigation');
  assert(navigation.contains(document.activeElement));
  await act(async () => trigger.focus());
  assert(navigation.contains(document.activeElement));
  await key(document.activeElement as HTMLElement,'Escape');
  assert.equal(document.querySelector('#workspace-navigation'),null);
  assert.equal(document.activeElement,trigger);
  await click(trigger);
  await click(element('.source-preview'));
  assert.equal(document.querySelector('#workspace-navigation'),null);
  const inspector = element('#source-inspector[role="dialog"]');
  assert.equal(document.getElementById(inspector.getAttribute('aria-labelledby')!)?.textContent,'Source inspector');
  assert(inspector.contains(document.activeElement));
  await key(document.activeElement as HTMLElement,'Escape');
  assert.equal(document.querySelector('#source-inspector'),null);
  assert.equal(document.activeElement,trigger);
  await click(element('.inspector-toggle'));
  await key(document.activeElement as HTMLElement,'Escape');
  assert.equal(document.activeElement,element('.inspector-toggle'));
  await act(async () => { width = 1600; mediaListeners.forEach(listener => listener()); });
  assert.equal(element('#workspace-navigation').tagName,'ASIDE');
  assert.equal(element('#source-inspector').tagName,'ASIDE');
  assert.equal(document.querySelector('.inspector-toggle'),null);
  await click(element('#source-inspector [aria-label="Close evidence viewer"]'));
  assert.equal(document.querySelector('#source-inspector'),null);
});

test('filing inspector uses a backdrop at 1499px and returns keyboard focus to the source without hiding desktop navigation', async () => {
  await mount(1499);
  const navigation = element('#workspace-navigation');
  assert.equal(navigation.tagName,'ASIDE');
  const opener = element('.source-preview');
  await click(opener);
  assert(element('#source-inspector[role="dialog"]').contains(document.activeElement));
  await fillInput(element<HTMLInputElement>('.source-search input'),'cash');
  await click(element('[aria-label="Search within filing"]'));
  assert.match(element('.source-search-results').textContent,/sample cash flow/);
  const backdrop = element('.inspector-backdrop');
  await act(async () => {
    backdrop.dispatchEvent(new window.PointerEvent('pointerdown',{bubbles:true,button:0,pointerType:'mouse'}));
    backdrop.dispatchEvent(new window.PointerEvent('pointerup',{bubbles:true,button:0,pointerType:'mouse'}));
    backdrop.click();
  });
  await settle();
  assert.equal(document.querySelector('#source-inspector'),null);
  assert.equal(document.activeElement,opener);
  await act(async () => { width = 1500; mediaListeners.forEach(listener => listener()); });
  assert.equal(element('#source-inspector').tagName,'ASIDE');
  assert.equal(element<HTMLInputElement>('.source-search input').value,'cash');
  assert.match(element('.source-search-results').textContent,/sample cash flow/);
  assert.equal(document.querySelector('.inspector-backdrop'),null);
  assert.equal(element('#workspace-navigation'),navigation);
  await click(element('#source-inspector [aria-label="Close evidence viewer"]'));
  assert.equal(document.activeElement,opener);
  await click(opener);
  assert.equal(element<HTMLInputElement>('.source-search input').value,'');
  assert.equal(document.querySelector('.source-search-results'),null);
});

test('saved investigation tabs have linked panels and support wrapping arrow, Home and End keys', async () => {
  await mount(1600);
  await click(element('.segmented button:nth-child(2)'));
  await click(element('.saved-card'));
  const tabs = Array.from(document.querySelectorAll<HTMLButtonElement>('[role="tab"]'));
  assert.equal(tabs.length,3);
  const selected = (index: number) => {
    tabs.forEach((tab,i) => {
      const panel = document.getElementById(tab.getAttribute('aria-controls')!);
      assert.ok(panel);
      assert.equal(panel.getAttribute('aria-labelledby'),tab.id);
      assert.equal(panel.getAttribute('role'),'tabpanel');
      assert.equal(tab.getAttribute('aria-selected'),String(i===index));
      assert.equal(tab.classList.contains('active'),i===index);
      assert.equal(tab.tabIndex,i===index?0:-1);
      assert.equal(panel.hidden,i!==index);
    });
    assert.equal(document.activeElement,tabs[index]);
  };
  await act(async () => tabs[0].focus());
  selected(0);
  for (const [press,index] of [['ArrowLeft',2],['ArrowRight',0],['End',2],['Home',0],['ArrowRight',1]] as const) {
    await key(document.activeElement as HTMLElement,press);
    selected(index);
  }
});

const reviewClaim = {id:'claim-2', status:'supported', text:'Margin rose in Q4.',
  citations:[{docId:source.id, page:8}], calculationIds:['calc-2']};
const reviewTurn = {id:'first', question:'Which quarter does the margin describe?', status:'completed',
  claims:[{id:'claim-1', status:'unsupported', text:'No margin breakdown.', citations:[]}, reviewClaim],
  calculations:[{id:'calc-2', expression:'20 / 100 * 100', result:20, citations:reviewClaim.citations}]};
// Older records can reuse calculation IDs across different turns.
const detail = (reviews: Review[]) => ({...saved, turns:[reviewTurn, {id:'follow-up', status:'completed',
  question:'A different quarter?', claims:[], calculations:[{id:'calc-2', expression:'999 / 100', result:9.99}]}], reviews});
function queue(reviews: Review[]) {
  const item = {investigationId:saved.id, investigationTitle:saved.title, turnId:reviewTurn.id,
    investigation:saved, question:reviewTurn.question, claim:reviewClaim,
    review:reviews.find(review => review.claimId === reviewClaim.id)};
  return Response.json({items:[item], total:1, limit:25});
}
function button(label: string, parent: Pick<ParentNode, 'querySelectorAll'> = document) {
  const candidate = Array.from(parent.querySelectorAll('button')).find(node => node.textContent === label);
  assert.ok(candidate, label);
  return candidate;
}
async function selectOption(control: HTMLSelectElement, value: string) {
  await act(async () => { control.value = value; control.dispatchEvent(new window.Event('change',{bubbles:true})); });
}
async function fillArea(control: HTMLTextAreaElement, value: string) {
  await act(async () => {
    Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value')!.set!.call(control, value);
    control.dispatchEvent(new window.Event('input', {bubbles:true}));
  });
}

test('reviewer edits a legacy note alongside its cited page and calculation and reopens structured annotations from the queue', async () => {
  let review: Review = {claimId:reviewClaim.id, verdict:'supported', note:'Prior reviewer note', updatedAt:'2026-12-01T00:00:00.000Z'};
  const writes: ReviewSubmission[] = [];
  await mount(1600, (path, options) => {
    if (path === '/api/investigations/saved') return Response.json(detail([review]));
    if (path === '/api/investigations/saved/reviews' && options?.method === 'PUT') {
      const submission = JSON.parse(String(options.body)) as ReviewSubmission;
      writes.push(submission);
      review = {claimId:submission.claimId, verdict:submission.verdict, issueTypes:submission.issueTypes,
        note:submission.note, correction:submission.correction, updatedAt:`2026-12-01T00:00:00.00${writes.length}Z`};
      return Response.json(detail([review]));
    }
    if (path === '/api/review-queue?filter=unreviewed&offset=0') return Response.json({items:[], total:0, limit:25});
    if (path === '/api/review-queue?filter=all&offset=0') return queue([review]);
  });
  await click(element('.segmented button:nth-child(2)'));
  await click(element('.saved-card'));
  await click(button('Edit review'));
  const target = element('#review-claim-2');
  assert.ok(document.activeElement === target, 'Focus should move to the selected claim (active ' + document.activeElement?.tagName + ' ' + document.activeElement?.id + ')');
  assert.equal(element('#source-inspector').tagName, 'ASIDE');
  assert.match(element<HTMLImageElement>('#source-inspector img').src, /pages\/8\/image\?investigationId=saved$/);
  const calc = target.querySelector<HTMLDetailsElement>('.review-calculations')!;
  await click(calc.querySelector('summary')!);
  assert(calc.open);
  assert.match(calc.textContent, /20 \/ 100 \* 100/);
  assert.doesNotMatch(calc.textContent, /999/);
  const editor = target.querySelector('form')!;
  const verdict = editor.querySelector('select')!;
  const [correction, note] = editor.querySelectorAll('textarea');
  assert.equal(note.value, 'Prior reviewer note');
  assert.equal(verdict.value, 'supported');
  await selectOption(verdict, 'needs_revision');
  assert.equal(editor.querySelector('[aria-expanded]')!.getAttribute('aria-expanded'), 'true');
  for (const label of ['Period or reporting scope', 'Calculation']) {
    const checkbox = Array.from(editor.querySelectorAll('fieldset label')).find(node => node.textContent === label)!;
    await click(checkbox.querySelector('input')!);
  }
  await fillArea(correction, 'The table reports the full year.');
  await click(button('Save review', editor));
  assert.match(editor.querySelector('[role=status]')!.textContent, /Review saved/);
  assert.deepEqual(writes, [{claimId:'claim-2', verdict:'needs_revision', note:'Prior reviewer note',
    issueTypes:['period_or_scope','calculation'], correction:'The table reports the full year.', expectedUpdatedAt:'2026-12-01T00:00:00.000Z'}]);
  assert.match(target.querySelector('.claim-assessment')!.textContent, /Agent: Supported/);
  await click(element('.review-queue-link'));
  await selectOption(element('.queue-toolbar').querySelector('select')!, 'all');
  const card = element('.review-queue .claim-card');
  assert.match(card.textContent, /Agent: Supported/);
  assert.match(card.textContent, /Reviewer verdict · Needs Revision/);
  assert.match(card.textContent, /Period or reporting scope, Calculation/);
  assert.match(card.textContent, /The table reports the full year\./);
  assert.match(card.textContent, /Prior reviewer note/);
  await click(button('Edit review', card));
  const reopened = element('#review-claim-2 form');
  assert.equal(reopened.querySelectorAll('input:checked').length, 2);
  assert.equal(reopened.querySelector('textarea')!.value, review.correction);
  for (const issue of reopened.querySelectorAll<HTMLInputElement>('input:checked')) await click(issue);
  await fillArea(reopened.querySelector('textarea')!, '');
  await click(button('Save review', reopened));
  assert.equal(writes[1].expectedUpdatedAt, '2026-12-01T00:00:00.001Z');
  assert.deepEqual(writes[1].issueTypes, []);
  assert.equal(writes[1].correction, '');
});

test('a mobile queue review keeps its draft through page inspection and concurrent review conflict', async () => {
  let review: Review | undefined;
  const writes: ReviewSubmission[] = [];
  await mount(720, (path, options) => {
    if (path === '/api/review-queue?filter=unreviewed&offset=0') return queue([]);
    if (path === '/api/investigations/saved') return Response.json(detail(review ? [review] : []));
    if (path === '/api/investigations/saved/reviews' && options?.method === 'PUT') {
      const submission = JSON.parse(String(options.body)) as ReviewSubmission;
      writes.push(submission);
      if (writes.length === 1) {
        review = {claimId:'claim-2', verdict:'needs_revision', note:'Saved in another tab',
          issueTypes:['citation'], correction:'See page nine.', updatedAt:'2026-12-01T10:00:00.000Z'};
        return Response.json({error:'Stale review'}, {status:409});
      }
      review = {...submission, updatedAt:'2026-12-01T10:00:01.000Z'};
      return Response.json(detail([review]));
    }
  });
  await click(element('[aria-label="Open navigation"]'));
  await click(element('.review-queue-link'));
  await click(button('Review this finding'));
  assert.ok(!document.querySelector('#source-inspector'), 'Reviewing a queue entry should keep the mobile editor visible');
  const target = element('#review-claim-2');
  assert.ok(document.activeElement === target, 'Focus should move to the selected claim (active ' + document.activeElement?.tagName + ' ' + document.activeElement?.id + ')');
  const editor = target.querySelector('form')!;
  const note = editor.querySelectorAll('textarea')[1];
  await selectOption(element('.queue-toolbar').querySelector('select')!, 'unreviewed');
  await selectOption(editor.querySelector('select')!, 'unsupported');
  await fillArea(note, 'I could not verify the quarter.');
  const citation = target.querySelector<HTMLButtonElement>('.citation')!;
  await click(citation);
  assert(element('#source-inspector[role=dialog]').contains(document.activeElement));
  await key(document.activeElement as HTMLElement, 'Escape');
  assert.ok(document.activeElement === citation, 'Focus should return to the citation');
  assert.equal(note.value, 'I could not verify the quarter.');
  await click(button('Save review', editor));
  assert.equal(writes[0].expectedUpdatedAt, null);
  assert.match(editor.querySelector('[role=alert]')!.textContent, /Compare the latest/);
  assert.equal(button('Save review', editor).disabled, true);
  await click(button('Compare saved review', editor));
  assert.match(element('.queue-toolbar').textContent, /1 unsaved draft outside this filter/);
  assert.match(editor.querySelector('.review-conflict')!.textContent, /Saved in another tab/);
  assert.match(editor.querySelector('.review-conflict')!.textContent, /See page nine/);
  assert.equal(note.value, 'I could not verify the quarter.');
  await click(button('Keep my draft', editor));
  await click(button('Save review', editor));
  assert.equal(writes[1].expectedUpdatedAt, '2026-12-01T10:00:00.000Z');
  assert.equal(writes[1].verdict, 'unsupported');
  assert.equal(writes[1].note, 'I could not verify the quarter.');
  assert.ok(!document.getElementById('review-claim-2'));
  assert.match(document.body.textContent, /Review saved. This finding is outside the selected filter/);
  await selectOption(element('.queue-toolbar').querySelector('select')!, 'all');
  assert.match(element('#review-claim-2 .claim-assessment').textContent, /Agent: Supported/);
});

test('a clean annotation refreshes while a dirty review keeps its original version until explicitly reconciled', async () => {
  root = createRoot(document.body.appendChild(document.createElement('div')));
  const original: Review = {claimId:'c1', verdict:'supported', note:'First note', updatedAt:'2026-12-01T00:00:00.000Z'};
  const second: Review = {...original, verdict:'needs_revision', note:'Checked the annual column',
    issueTypes:['period_or_scope'], correction:'Use the quarter.', updatedAt:'2026-12-01T00:00:01.000Z'};
  const third: Review = {...second, note:'Another reviewer edit', updatedAt:'2026-12-01T00:00:02.000Z'};
  const writes: ReviewSubmission[] = [];
  const callbacks = {
    onLoadLatest: async () => third,
    onSave: async (submission: ReviewSubmission): Promise<Review> => {
      writes.push(submission);
      throw Object.assign(new Error('Stale version'), {status:409});
    },
  };
  function Editor({saved}: {saved: Review}) {
    const [edits, onDraftChange] = useState<ReviewDraft | null>(null);
    return createElement(ClaimReview, {...callbacks, claimId:'c1', saved, edits, onDraftChange});
  }
  async function render(saved: Review) {
    await act(async () => root.render(createElement(Editor, {saved})));
  }
  await render(original);
  const editor = element('.review-editor');
  const [correction, note] = editor.querySelectorAll('textarea');
  await render(second);
  assert.equal(editor.querySelector('select')!.value, 'needs_revision');
  assert.equal(correction.value, 'Use the quarter.');
  assert.equal(note.value, 'Checked the annual column');
  assert.equal(editor.querySelectorAll('input:checked').length, 1);
  assert.equal(button('Save review').disabled, true);
  await fillArea(note, 'My pending assessment');
  await render(third);
  assert.equal(note.value, 'My pending assessment');
  await click(button('Save review'));
  assert.equal(writes[0].expectedUpdatedAt, second.updatedAt);
  await click(button('Compare saved review'));
  assert.match(element('.review-conflict').textContent, /Another reviewer edit/);
  await click(button('Use saved review'));
  assert.equal(note.value, third.note);
  assert.equal(button('Save review').disabled, true);
});

test('switching investigation tabs preserves unsaved fields and excludes the inactive editor from keyboard interaction', async () => {
  await mount(1600, path => path === '/api/investigations/saved' ? Response.json(detail([])) : undefined);
  await click(element('.segmented button:nth-child(2)'));
  await click(element('.saved-card'));
  const finding = Array.from(document.querySelectorAll('article.claim-card')).find(card => card.textContent.includes(reviewClaim.text))!;
  await click(button('Review finding', finding));
  const panel = element('#review-claim-2').closest('[role=tabpanel]')!;
  const editor = element('#review-claim-2 form');
  await selectOption(editor.querySelector('select')!, 'needs_revision');
  const issue = editor.querySelectorAll('input')[0];
  await click(issue);
  const [correction, note] = editor.querySelectorAll('textarea');
  await fillArea(correction, 'Use the cited quarter.');
  await fillArea(note, 'Check which column the agent read.');
  const tabs = Array.from(document.querySelectorAll<HTMLButtonElement>('[role=tab]'));
  for (const tab of [tabs[1], tabs[0]]) {
    await click(tab);
    assert.equal(tab.getAttribute('aria-selected'), 'true');
    assert(panel.hasAttribute('hidden'));
    assert(panel.hasAttribute('inert'));
    assert.ok(!panel.contains(document.activeElement));
  }
  await click(tabs[2]);
  assert.ok(!panel.hasAttribute('hidden'));
  assert.ok(!panel.hasAttribute('inert'));
  const reopened = element('#review-claim-2 form');
  assert.equal(reopened.querySelector('select')!.value, 'needs_revision');
  assert.equal(reopened.querySelectorAll('input:checked').length, 1);
  assert.deepEqual(Array.from(reopened.querySelectorAll('textarea'), area => area.value),
    ['Use the cited quarter.', 'Check which column the agent read.']);
  assert.equal(button('Save review', reopened).disabled, false);
});

function savedCard(title = saved.title) {
  const card = Array.from(document.querySelectorAll<HTMLButtonElement>('.saved-card'))
    .find(node => node.querySelector('strong')?.textContent === title);
  assert.ok(card, title);
  return card;
}
async function openReviewCard(title = saved.title) {
  await click(savedCard(title));
  const finding = Array.from(document.querySelectorAll('article.claim-card')).find(card => card.textContent?.includes(reviewClaim.text))!;
  await click(button(finding.textContent?.includes('Reviewer verdict') ? 'Edit review' : 'Review finding', finding));
  return element<HTMLFormElement>('#review-claim-2 form');
}

test('review drafts survive queue, saved-detail reload, and new-investigation navigation with separate state for identical claim IDs', async () => {
  const other = {...detail([]), id:'other', title:'Another saved investigation'};
  await mount(1600, path => {
    if (path === '/api/bootstrap') return Response.json({sources:[source], investigations:[{...saved,summaryOnly:true}, {...other,summaryOnly:true}], capabilities:{canInvestigate:false}});
    if (path === '/api/investigations/saved') return Response.json(detail([]));
    if (path === '/api/investigations/other') return Response.json(other);
    if (path.startsWith('/api/review-queue?')) return Response.json({items:[],total:0,limit:25});
  });
  await click(element('.segmented button:nth-child(2)'));
  let editor = await openReviewCard();
  await selectOption(editor.querySelector('select')!, 'needs_revision');
  await fillArea(editor.querySelectorAll('textarea')[1], 'First investigation draft');
  await click(editor.querySelector('fieldset input')!);
  await fillArea(editor.querySelector('textarea')!, 'Check the quarter column.');
  await click(element('.review-queue-link'));
  editor = await openReviewCard(other.title);
  assert.equal(editor.querySelectorAll('textarea')[1].value, '');
  await selectOption(editor.querySelector('select')!, 'unsupported');
  await fillArea(editor.querySelectorAll('textarea')[1], 'Second investigation draft');
  editor = await openReviewCard();
  assert.equal(editor.querySelector('select')!.value, 'needs_revision');
  assert.equal(editor.querySelectorAll('input:checked').length, 1);
  assert.deepEqual(Array.from(editor.querySelectorAll('textarea'), area => area.value), ['Check the quarter column.', 'First investigation draft']);
  // Reloading the same saved details also unmounts the editor while loading.
  editor = await openReviewCard();
  assert.equal(editor.querySelectorAll('textarea')[1].value, 'First investigation draft');
  await click(button('Discard draft', editor));
  editor = await openReviewCard();
  assert.equal(editor.querySelector('select')!.value, '');
  assert.deepEqual(Array.from(editor.querySelectorAll('textarea'), area => area.value), ['', '']);
  assert.equal(button('Save review', editor).disabled, true);
  await click(button('New investigation'));
  await click(element('.segmented button:nth-child(2)'));
  editor = await openReviewCard(other.title);
  assert.equal(editor.querySelectorAll('textarea')[1].value, 'Second investigation draft');
});

test('a reopened review draft retains its original concurrency version and clears only after conflict resolution and confirmed save', async () => {
  let review: Review = {claimId:reviewClaim.id, verdict:'supported', note:'Original note', updatedAt:'2026-12-01T00:00:00.000Z'};
  const originalTime = review.updatedAt;
  const writes: ReviewSubmission[] = [];
  await mount(1600, (path, options) => {
    if (path === '/api/investigations/saved') return Response.json(detail([review]));
    if (path.startsWith('/api/review-queue?')) return Response.json({items:[],total:0,limit:25});
    if (path === '/api/investigations/saved/reviews' && options?.method === 'PUT') {
      const submission = JSON.parse(String(options.body)) as ReviewSubmission;
      writes.push(submission);
      if (submission.expectedUpdatedAt !== review.updatedAt) return Response.json({error:'Stale review'}, {status:409});
      review = {...submission, updatedAt:'2026-12-01T00:00:02.000Z'};
      return Response.json(detail([review]));
    }
  });
  await click(element('.segmented button:nth-child(2)'));
  let editor = await openReviewCard();
  await fillArea(editor.querySelectorAll('textarea')[1], 'My retained draft');
  await click(element('.review-queue-link'));
  review = {...review, note:'Changed elsewhere', updatedAt:'2026-12-01T00:00:01.000Z'};
  editor = await openReviewCard();
  assert.equal(editor.querySelectorAll('textarea')[1].value, 'My retained draft');
  await click(button('Save review', editor));
  assert.equal(writes[0].expectedUpdatedAt, originalTime);
  assert.match(editor.querySelector('[role=alert]')!.textContent!, /Compare the latest/);
  await click(button('Compare saved review', editor));
  await click(button('Keep my draft', editor));
  await click(button('Save review', editor));
  assert.equal(writes[1].expectedUpdatedAt, '2026-12-01T00:00:01.000Z');
  assert.equal(review.note, 'My retained draft');
  assert.equal(button('Save review', editor).disabled, true);
  await click(element('.review-queue-link'));
  review = {...review, note:'A later saved review', updatedAt:'2026-12-01T00:00:03.000Z'};
  editor = await openReviewCard();
  assert.equal(editor.querySelectorAll('textarea')[1].value, 'A later saved review');
  assert.equal(Array.from(editor.querySelectorAll('button')).some(node => node.textContent === 'Discard draft'), false);
});

test('a late review save cannot clear newer edits made after reopening its editor', async () => {
  let finish!: (response: Response) => void;
  const pending = new Promise<Response>(resolve => { finish = resolve; });
  await mount(1600, (path, options) => {
    if (path === '/api/investigations/saved') return Response.json(detail([]));
    if (path === '/api/investigations/saved/reviews' && options?.method === 'PUT') return pending;
  });
  await click(element('.segmented button:nth-child(2)'));
  let editor = await openReviewCard();
  await selectOption(editor.querySelector('select')!, 'needs_revision');
  await fillArea(editor.querySelectorAll('textarea')[1], 'Submitted note');
  await click(button('Save review', editor));
  editor = await openReviewCard();
  await fillArea(editor.querySelectorAll('textarea')[1], 'Newer unsaved assessment');
  await act(async () => finish(Response.json(detail([{claimId:reviewClaim.id, verdict:'needs_revision', note:'Submitted note', updatedAt:'2026-12-01T00:00:01.000Z'}]))));
  assert.equal(editor.querySelectorAll('textarea')[1].value, 'Newer unsaved assessment');
  assert.equal(button('Save review', editor).disabled, false);
});

test('new-investigation and follow-up responses preserve newer composer edits while unchanged submissions clear and failures retain text', async () => {
  let finish!: (response: Response) => void;
  const writes: {path: string; question: string}[] = [];
  await mount(1600, (path, options) => {
    if (path === '/api/bootstrap') return Response.json({sources:[source], investigations:[], capabilities:{canInvestigate:true}});
    if (options?.method === 'POST' && [ '/api/investigations', '/api/investigations/saved/turns' ].includes(path)) {
      writes.push({path, question:JSON.parse(String(options.body)).question});
      return new Promise<Response>(resolve => { finish = resolve; });
    }
  });
  await click(element('.source-select input'));
  let composer = element<HTMLTextAreaElement>('.composer textarea');
  await fillArea(composer, 'First investigation question');
  await click(button('Investigate'));
  await fillArea(composer, 'A follow-up composed while submitting');
  await act(async () => finish(Response.json(detail([]))));
  composer = element<HTMLTextAreaElement>('.composer textarea');
  assert.equal(composer.value, 'A follow-up composed while submitting');
  assert.deepEqual(writes[0], {path:'/api/investigations', question:'First investigation question'});
  await click(button('Ask follow-up'));
  // Returning to the original text is still a new edit; a string comparison is insufficient.
  await fillArea(composer, 'A different draft');
  await fillArea(composer, 'A follow-up composed while submitting');
  await act(async () => finish(Response.json(detail([]))));
  assert.equal(composer.value, 'A follow-up composed while submitting');
  await click(button('Ask follow-up'));
  await act(async () => finish(Response.json(detail([]))));
  assert.equal(composer.value, '');
  await fillArea(composer, 'Retain this question on an error');
  await click(button('Ask follow-up'));
  await act(async () => finish(Response.json({error:'Temporary request failure'}, {status:500})));
  assert.equal(composer.value, 'Retain this question on an error');
  assert.match(element('.error-banner').textContent!, /Temporary request failure/);
});

const unavailableProvenance: [string, Record<string, unknown>][] = [
  ['legacy record', {sourceSnapshot:undefined, sourceProvenance:{status:'legacy_unverified',message:'Historical identity was not captured.'}}],
  ['missing provenance', {sourceProvenance:undefined}],
  ['missing snapshot', {sourceSnapshot:undefined}],
  ['mismatched snapshot', {sourceSnapshot:{...saved.sourceSnapshot,sources:[{...source,id:'another_filing'}]}}],
  ['invalid fingerprint', {sourceSnapshot:{...saved.sourceSnapshot,sources:[{...source,sha256:'not-a-digest'}]}}],
  ['missing captured page count', {sourceSnapshot:{...saved.sourceSnapshot,sources:[{...source,pageCount:undefined}]}}],
  ['zero captured page count', {sourceSnapshot:{...saved.sourceSnapshot,sources:[{...source,pageCount:0}]}}],
  ['string captured page count', {sourceSnapshot:{...saved.sourceSnapshot,sources:[{...source,pageCount:'20'}]}}],
  ['null captured page count', {sourceSnapshot:{...saved.sourceSnapshot,sources:[{...source,pageCount:null}]}}],
  ['missing captured id with catalog alias', {sourceSnapshot:{...saved.sourceSnapshot,sources:[{...source,id:undefined,docId:source.id}]}}],
];
for (const [label, overrides] of unavailableProvenance) {
  test(`${label} blocks follow-up form and keyboard submission while guiding a new investigation`, async () => {
    const record = {...detail([]),...overrides,turns:[{...reviewTurn,error:'Previous attempt stopped.'}]};
    const writes: string[] = [];
    await mount(1600, (path, options) => {
      if (path === '/api/bootstrap') return Response.json({sources:[source],investigations:[{...record,summaryOnly:true}],capabilities:{canInvestigate:true}});
      if (path === '/api/investigations/saved') return Response.json(record);
      if (path === '/api/investigations/saved/turns' && options?.method === 'POST') {
        writes.push(String(options.body)); return Response.json(record);
      }
    });
    await click(element('.segmented button:nth-child(2)'));
    await click(element('.saved-card'));
    const composer = element<HTMLTextAreaElement>('[aria-label="Follow-up question"]');
    // Synthetic events deliberately exercise the submit guard even if the native control is disabled.
    await fillArea(composer, 'Recheck the margin against current evidence');
    for (const modifiers of [{ctrlKey:true},{metaKey:true}]) {
      await act(async () => composer.dispatchEvent(new window.KeyboardEvent('keydown',{
        key:'Enter',...modifiers,bubbles:true,cancelable:true,
      })));
    }
    await act(async () => element('.composer').dispatchEvent(new window.Event('submit',{bubbles:true,cancelable:true})));
    assert.deepEqual(writes,[],'No follow-up request may leave the client');
    assert.equal(composer.disabled,true);
    assert.equal(button('Ask follow-up').disabled,true);
    assert.match(element('#composer-guidance').textContent!,/Start a new investigation/);
    assert.doesNotMatch(element('.composer-wrap').textContent!,/Answers are grounded|Enter to send/);
    assert.doesNotMatch(document.body.textContent!,/Try a narrower follow-up|Reuse this question in a new follow-up/);
    assert.match(document.body.textContent!,/Margin rose in Q4/);
    await click(button('Start new investigation'));
    assert.equal(element<HTMLTextAreaElement>('[aria-label="Investigation question"]').disabled,false);
    assert.equal(document.querySelector('[aria-label="Follow-up question"]'),null);
    await click(element('.source-select input'));
    await fillArea(element<HTMLTextAreaElement>('.composer textarea'),'A new question using current evidence');
    assert.equal(button('Investigate').disabled,false);
    assert.deepEqual(writes,[]);
  });
}

test('legacy provenance retains findings, review saving and all export formats without enabling follow-ups', async () => {
  let reviews: Review[] = [];
  const legacy = () => ({...detail(reviews),sourceSnapshot:undefined,
    sourceProvenance:{status:'legacy_unverified',message:'Historical identity was not captured.'}});
  const exports: string[] = [], downloads: string[] = [];
  const originalClick = window.HTMLAnchorElement.prototype.click;
  window.HTMLAnchorElement.prototype.click = function () { downloads.push(this.download); };
  try {
    await mount(1600, (path, options) => {
      if (path === '/api/bootstrap') return Response.json({sources:[source],investigations:[{...legacy(),summaryOnly:true}],capabilities:{canInvestigate:true}});
      if (path === '/api/investigations/saved') return Response.json(legacy());
      if (path === '/api/investigations/saved/reviews' && options?.method === 'PUT') {
        const submission=JSON.parse(String(options.body));
        reviews=[{...submission,updatedAt:'2026-12-11T00:01:00Z'}];return Response.json(legacy());
      }
      if (path.startsWith('/api/investigations/saved/export?format=')) {
        exports.push(path.split('=')[1]);return new Response('Saved historical report');
      }
      if (path.includes('/pages/8?investigationId=saved')) return Response.json({error:'Historical evidence cannot be verified.'},{status:422});
    });
    await click(element('.segmented button:nth-child(2)'));
    await click(element('.saved-card'));
    assert.match(element('.investigation-content').textContent!,/Margin rose in Q4/);
    const finding = Array.from(document.querySelectorAll<HTMLElement>('.claim-card')).find(node=>node.textContent?.includes('Margin rose in Q4'))!;
    await click(button('Review finding', finding));
    const editor = element('#review-claim-2 form');
    await selectOption(editor.querySelector('select')!, 'needs_revision');
    await fillArea(editor.querySelectorAll('textarea')[1], 'Historical identity is unavailable; recheck this conclusion.');
    await click(button('Save review', editor));
    assert.equal(reviews[0].note,'Historical identity is unavailable; recheck this conclusion.');
    assert.match(editor.querySelector('[role=status]')!.textContent!,/Review saved/);
    for (const exportButton of element('.export-menu').querySelectorAll<HTMLButtonElement>('button')) {
      assert.equal(exportButton.disabled,false);
      await click(exportButton);
    }
    assert.deepEqual(exports,['markdown','json','raw']);
    assert.deepEqual(downloads,['evidence-desk-saved.md','evidence-desk-saved.json','evidence-desk-saved-api-archive.ndjson']);
    assert.equal(element<HTMLTextAreaElement>('[aria-label="Follow-up question"]').disabled,true);
  } finally {
    window.HTMLAnchorElement.prototype.click = originalClick;
  }
});
