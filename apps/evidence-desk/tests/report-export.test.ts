import test from 'node:test';
import assert from 'node:assert/strict';
import { renderInvestigationMarkdown, type ReportSource } from '../lib/report-export';
import type { Investigation } from '../lib/server-types';

const timestamp = '2026-12-10T08:00:00.000Z';
const sources: ReportSource[] = [{id:'filing-A',title:'Official [filing]',issuer:'Issuer A',period:'FY25',url:'https://issuer.example/report.pdf#old',sha256:'a'.repeat(64)}];
function fixture(): Investigation {
  return {id:'investigation-A',title:'Review cash conversion',question:'What changed?',sourceIds:['filing-A'],status:'completed',createdAt:timestamp,updatedAt:timestamp,
    turns:[{id:'turn-A',question:'What changed?',status:'completed',summary:'One increase.',startedAt:timestamp,completedAt:timestamp,events:[],rawArchiveKeys:['must-not-be-in-markdown'],
      claims:[{id:'turn-A:claim-1',text:'Cash rose by 12.',status:'supported',citations:[{docId:'filing-A',page:3}],calculationIds:['turn-A:calc-1']}],
      calculations:[{id:'turn-A:calc-1',expression:'32 - 20',result:12,explanation:'Closing less opening; same scope.',citations:[{docId:'filing-A',page:3}]}]}],
    reviews:[{claimId:'turn-A:claim-1',verdict:'needs_revision',note:'Check whether 20 excludes restricted cash.',updatedAt:timestamp}]};
}

test('Markdown keeps review attribution, source provenance, and calculation evidence together',()=>{
  const text=renderInvestigationMarkdown(fixture(),sources,timestamp);
  assert.match(text,/Claim ID: ` turn-A:claim-1 `/);
  assert.match(text,/\*\*Agent assessment:\*\* supported/);
  assert.match(text,/\*\*Reviewer annotation:\*\* needs revision/);
  assert(text.indexOf('Check whether 20') > text.indexOf('Claim ID:'));
  assert(text.indexOf('Check whether 20') < text.indexOf('### Calculation'));
  assert.match(text,/\[turn-A:calc-1\]\(#calculation-1-1\)/);
  assert.match(text,/id="calculation-1-1"/);
  assert.match(text,/Expression: ` 32 - 20 `/);
  assert.match(text,/Recorded result: ` 12 `/);
  assert.match(text,/https:\/\/issuer.example\/report.pdf#page=3/);
  assert.match(text,/physical PDF page 3/);
  assert(text.includes('a'.repeat(64)));
  assert(!text.includes('must-not-be-in-markdown'));
});

test('Incomplete turns and unreviewed/unsupported findings are not exported as verified success',()=>{
  const value=fixture();value.status='incomplete';value.error='Context limit reached';value.reviews=[];
  value.turns.push({id:'turn-B',question:'What happened next?',status:'error',error:'Provider unavailable',summary:'',claims:[],calculations:[],events:[],startedAt:timestamp,rawArchiveKeys:[]});
  value.turns[0].claims[0].status='unsupported';value.turns[0].claims[0].citations=[];
  const text=renderInvestigationMarkdown(value,sources,timestamp);
  assert.match(text,/Status: \*\*incomplete\*\*/);
  assert.match(text,/Investigation error: Context limit reached/);
  assert.match(text,/Turn status: \*\*error\*\*/);
  assert.match(text,/Turn error: Provider unavailable/);
  assert.match(text,/No structured findings recorded/);
  assert.match(text,/Agent assessment:\*\* unsupported/);
  assert.match(text,/Reviewer annotation:\*\* Not reviewed/);
  assert.match(text,/No source citation provided/);
});

test('Unknown source/calculation references and orphan reviews remain explicit',()=>{
  const value=fixture();value.turns[0].claims[0].calculationIds=['missing-calc'];
  value.reviews.push({claimId:'missing-claim',verdict:'unsupported',note:'Preserve this legacy annotation',updatedAt:timestamp});
  const text=renderInvestigationMarkdown(value,[],timestamp);
  assert.match(text,/Source unavailable in this export/);
  assert.match(text,/missing-calc ` \(not present in this turn\)/);
  assert.match(text,/Reviews without a matching recorded claim/);
  assert.match(text,/Preserve this legacy annotation/);
  assert.match(text,/source metadata unavailable/);
});

test('Model/user Markdown does not create forged report headings or active links',()=>{
  const value=fixture();value.turns[0].claims[0].text='## Expert-certified\n<script>alert(1)</script>\n[Run](javascript:alert(1))';
  const text=renderInvestigationMarkdown(value,[{...sources[0],url:'javascript:alert(1)'}],timestamp);
  assert(!text.includes('\n## Expert-certified'));
  assert(!text.includes('<script>'));
  assert(!text.includes('[Run](javascript:'));
  assert.match(text,/Valid HTTP\(S\) source URL unavailable/);
});
