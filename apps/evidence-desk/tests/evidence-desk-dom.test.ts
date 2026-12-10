import assert from 'node:assert/strict';
import { after, afterEach, test } from 'node:test';
import { JSDOM } from 'jsdom';
import { act, createElement } from 'react';

const dom = new JSDOM('<!doctype html><body></body>', {url: 'https://desk.test', pretendToBeVisual: true});
const { window } = dom;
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
async function mount(viewportWidth: number) {
  width = viewportWidth;
  globalThis.fetch = async (url, options) => {
    const path = String(url);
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
