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

const source = {id:'hul_fy25_results', title:'Test filing', issuer:'Test issuer', pageCount:20};
const saved = {id:'saved', status:'completed', title:'Completed example', sourceIds:[source.id]};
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
      if (/^\/api\/sources\/hul_fy25_results\/pages\/\d+$/.test(path)) return Response.json({text:'Filing text'});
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


test('saved investigation inspector uses captured metadata and scopes text/image/search requests to the run',async()=>{
 const requests:string[]=[];const captured={...source,title:'Captured original title',url:'https://issuer.example/original.pdf',sha256:'a'.repeat(64)};
 await mount(1600,path=>{
  requests.push(path);
  if(path==='/api/investigations/saved')return Response.json({...saved,sourceSnapshot:{version:1,capturedAt:'2026-12-11T00:00:00Z',sources:[captured]},sourceProvenance:{status:'captured',message:'Captured at creation.'},turns:[{id:'first',question:'Question',status:'completed',summary:'Saved answer'}]});
  if(path.includes('/pages/1?investigationId=saved'))return Response.json({text:'Pinned filing text'});
  if(path.includes('/search?q=cash&investigationId=saved'))return Response.json({query:'cash',matches:[],totalMatches:0});
 });
 await click(element('.segmented button:last-child'));
 await click(element('.saved-card'));
 await click(element('.segmented button:first-child'));
 await click(element('.source-preview'));
 assert.match(element('#source-inspector').textContent!,/Captured original title/);
 assert.equal(element<HTMLAnchorElement>('#source-inspector a').href,captured.url);
 assert.equal(element<HTMLImageElement>('.page-canvas img').getAttribute('src'),`/api/sources/${source.id}/pages/1/image?investigationId=saved`);
 assert(requests.includes(`/api/sources/${source.id}/pages/1?investigationId=saved`));
 await fillInput(element<HTMLInputElement>('.source-search input'),'cash');
 await click(element('[aria-label="Search within filing"]'));
 assert(requests.includes(`/api/sources/${source.id}/search?q=cash&investigationId=saved`));
});

test('legacy investigation visibly discloses missing identity and refuses scoped replacement evidence',async()=>{
 await mount(1600,path=>{
  if(path==='/api/investigations/saved')return Response.json({...saved,sourceProvenance:{status:'legacy_unverified',message:'Historical source identity was not captured. Start a new investigation.'},turns:[{id:'first',question:'Question',status:'completed',summary:'Saved answer'}]});
  if(path.includes('/pages/1?investigationId=saved'))return Response.json({error:'Historical source identity was not captured.'},{status:422});
 });
 await click(element('.segmented button:last-child'));await click(element('.saved-card'));
 assert.match(document.body.textContent!,/Source identity unavailable/);
 assert.match(document.body.textContent!,/Historical source identity is missing or invalid/);
 assert.match(document.body.textContent!,/Start a new investigation to use current filings/);
 await click(element('.segmented button:first-child'));await click(element('.source-preview'));
 assert.equal(document.querySelector('#source-inspector a'),null);
 await act(async()=>element('.page-canvas img').dispatchEvent(new window.Event('error')));
 assert.match(element('.page-canvas').textContent!,/Historical source identity was not captured/);
});


function historicalQueue(id='historical') {
 const claim={id:'historical-claim',text:'Historical reported finding.',status:'supported',citations:[{docId:source.id,page:19}],calculationIds:[]};
 return {items:[{investigationId:id,investigationTitle:'Historical investigation',investigation:{id,title:'Historical investigation',status:'completed',sourceIds:[source.id],summaryOnly:true},turnId:'historical-turn',question:'Historical question',claim}],total:1,limit:25};
}
function capturedDetail(id='historical') {
 return {id,title:'Historical investigation',status:'completed',sourceIds:[source.id],sourceSnapshot:{version:1,capturedAt:'2026-12-10T00:00:00Z',sources:[{...source,title:'Captured historical filing',issuer:'Captured issuer',url:'https://issuer.example/historical.pdf',sha256:'b'.repeat(64)}]},sourceProvenance:{status:'captured',message:'Captured at creation.'},turns:[{id:'historical-turn',question:'Historical question',status:'completed',claims:[historicalQueue(id).items[0].claim]}]};
}

test('queue citation from a new workspace loads its originating investigation before scoped inspection',async()=>{
 const requests:string[]=[];
 await mount(1600,path=>{
  requests.push(path);
  if(path.startsWith('/api/review-queue?'))return Response.json(historicalQueue());
  if(path==='/api/investigations/historical')return Response.json(capturedDetail());
  if(path==='/api/sources/hul_fy25_results/pages/19?investigationId=historical')return Response.json({text:'Historical evidence'});
 });
 await click(element('.review-queue-link'));await click(element('.review-queue .citation'));
 assert(requests.includes('/api/investigations/historical'),'must load the originating run');
 assert(requests.includes('/api/sources/hul_fy25_results/pages/19?investigationId=historical'));
 assert(!requests.includes('/api/sources/hul_fy25_results/pages/19'),'must never inspect current catalog without a run');
 assert.match(element('#source-inspector').textContent!,/Captured historical filing/);
 assert.equal(element<HTMLImageElement>('.page-canvas img').getAttribute('src'),'/api/sources/hul_fy25_results/pages/19/image?investigationId=historical');
});

test('queue citation switches away from a different active investigation before inspecting its page',async()=>{
 const requests:string[]=[];
 await mount(1600,path=>{
  requests.push(path);
  if(path==='/api/investigations/saved')return Response.json(capturedDetail('saved'));
  if(path.startsWith('/api/review-queue?'))return Response.json(historicalQueue());
  if(path==='/api/investigations/historical')return Response.json(capturedDetail());
  if(path.startsWith('/api/sources/hul_fy25_results/pages/19?'))return Response.json({text:'Scoped evidence'});
 });
 await click(element('.segmented button:last-child'));await click(element('.saved-card'));
 await click(element('.review-queue-link'));await click(element('.review-queue .citation'));
 assert(requests.includes('/api/investigations/historical'));
 assert(requests.includes('/api/sources/hul_fy25_results/pages/19?investigationId=historical'));
 assert(!requests.includes('/api/sources/hul_fy25_results/pages/19?investigationId=saved'));
});

test('active sidebar and source chips retain captured labels when current catalog removed the source',async()=>{
 await mount(1600,path=>{
  if(path==='/api/bootstrap')return Response.json({sources:[{id:'unrelated',title:'Unrelated new filing',issuer:'New issuer',pageCount:4}],investigations:[{...saved,summaryOnly:true}],capabilities:{canInvestigate:false}});
  if(path==='/api/investigations/saved')return Response.json(capturedDetail('saved'));
 });
 await click(element('.segmented button:last-child'));await click(element('.saved-card'));
 await click(element('.segmented button:first-child'));
 assert.match(element('.source-chips').textContent!,/Captured issuer/);
 assert.match(element('.claim-card .citation').textContent!,/Captured issuer/);
 assert.equal(element('.claim-card .citation').getAttribute('title'),'Captured historical filing');
 assert.match(element('.source-card').textContent!,/Captured historical filing/);
 assert(!element('#workspace-navigation').textContent!.includes('Unrelated new filing'));
 assert.match(element('.list-label').textContent!,/1 sources in this investigation/);
});

test('queue detail failure cannot silently fall back to current catalog evidence',async()=>{
 const requests:string[]=[];
 await mount(1600,path=>{
  requests.push(path);
  if(path.startsWith('/api/review-queue?'))return Response.json(historicalQueue());
  if(path==='/api/investigations/historical')return Response.json({error:'Saved investigation could not be loaded.'},{status:503});
 });
 await click(element('.review-queue-link'));await click(element('.review-queue .citation'));
 assert(requests.includes('/api/investigations/historical'));
 assert(!requests.some(path=>path.includes('/api/sources/')&&path.includes('/pages/')));
 assert.match(document.body.textContent!,/Saved investigation could not be loaded/);
 assert(!document.querySelector('.page-canvas img'));
});

test('legacy source labels use source IDs without borrowing current catalog metadata',async()=>{
 await mount(1600,path=>{
  if(path==='/api/investigations/saved')return Response.json({...saved,sourceProvenance:{status:'legacy_unverified',message:'Historical source identity was not captured.'},turns:[{id:'first',question:'Question',status:'completed'}]});
 });
 await click(element('.segmented button:last-child'));await click(element('.saved-card'));await click(element('.segmented button:first-child'));
 assert.match(element('.source-card').textContent!,/hul_fy25_results/);
 assert(!element('.source-card').textContent!.includes('Test filing'));
 assert(!element('.source-chips').textContent!.includes('Test issuer'));
});


test('superseding navigation cancels pending queue evidence without reopening a stale inspector',async()=>{
 const requests:string[]=[];let release!:(response:Response)=>void;
 const delayed=new Promise<Response>(resolve=>{release=resolve;});
 await mount(1600,path=>{
  requests.push(path);
  if(path.startsWith('/api/review-queue?'))return Response.json(historicalQueue());
  if(path==='/api/investigations/historical')return delayed;
 });
 await click(element('.review-queue-link'));await click(element('.review-queue .citation'));
 assert(requests.includes('/api/investigations/historical'));
 await click(element('.topbar-actions button'));
 await act(async()=>{release(Response.json(capturedDetail()));});await settle();
 assert(!requests.some(path=>path.includes('/api/sources/')&&path.includes('/pages/')));
 assert(!document.querySelector('.page-canvas img'));
 assert(document.querySelector('textarea[aria-label="Investigation question"]'));
});

test('queue evidence does not inspect a stale citation removed from the loaded finding',async()=>{
 const requests:string[]=[];
 await mount(1600,path=>{
  requests.push(path);
  if(path.startsWith('/api/review-queue?'))return Response.json(historicalQueue());
  if(path==='/api/investigations/historical'){
   const detail=capturedDetail();detail.turns[0].claims[0].citations=[];return Response.json(detail);
  }
 });
 await click(element('.review-queue-link'));await click(element('.review-queue .citation'));
 assert(!requests.some(path=>path.includes('/api/sources/')&&path.includes('/pages/')));
 assert.match(document.body.textContent!,/finding or citation has changed/);
 assert(!document.querySelector('.page-canvas img'));
});
