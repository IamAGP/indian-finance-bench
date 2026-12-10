import test from 'node:test';
import assert from 'node:assert/strict';
import { investigationStarters } from '../lib/investigation-starters';
import sources from '../data/sources.json';
import pages from '../data/pages.json';

test('five editorial starters select available complete filings and inspect actual physical pages',()=>{
 assert.equal(investigationStarters.length,5);assert.equal(new Set(investigationStarters.map(s=>s.id)).size,5);
 for(const starter of investigationStarters){
  assert(starter.sourceIds.length>=1&&starter.sourceIds.length<=3);
  assert(starter.question.length>=8&&starter.question.length<=4000);
  assert(starter.reviewFocus.length>30);
  for(const id of starter.sourceIds){const source=sources.find(s=>s.id===id);assert(source);assert.equal(pages.filter(p=>p.docId===id).length,source.pageCount);}
  for(const reference of starter.pages){assert((starter.sourceIds as readonly string[]).includes(reference.docId));assert(pages.some(p=>p.docId===reference.docId&&p.page===reference.page&&p.text.trim()));}
 }
});
