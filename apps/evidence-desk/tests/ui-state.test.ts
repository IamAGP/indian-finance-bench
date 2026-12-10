import test from 'node:test';
import assert from 'node:assert/strict';
import { normalizeInvestigation, normalizeSource } from '../components/ui-types';
import { advanceRetryDelay, detailsReady, preferInvestigation } from '../components/investigation-state';

test('saved summaries cannot be used as full findings before detail loads',()=>{
  const summary=normalizeInvestigation({id:'A',title:'Saved question',status:'completed',summaryOnly:true,revision:3,turnCount:2,reviewCount:1});
  assert.equal(summary.summaryOnly,true);assert.equal(summary.turnCount,2);assert.equal(summary.reviewCount,1);
  assert.equal(detailsReady(summary,false),false);
  const detail=normalizeInvestigation({...summary,summaryOnly:false,turns:[{id:'turn',claims:[{id:'claim',text:'Saved finding'}]}]});
  assert.equal(detailsReady(detail,true),false);assert.equal(detailsReady(detail,false),true);assert.equal(detailsReady(null,false),false);
  assert.equal(preferInvestigation(summary,detail),detail);assert.equal(preferInvestigation(detail,summary),detail);
});
test('server revision prevents stale polling from overwriting a review at the same timestamp',()=>{
  const common={id:'A',updatedAt:'2026-12-10T08:00:00.000Z'};
  const stale=normalizeInvestigation({...common,revision:4,reviews:[]}),saved=normalizeInvestigation({...common,revision:5,reviews:[{claimId:'claim',note:'Verified',verdict:'supported'}]});
  assert.equal(preferInvestigation(saved,stale),saved);assert.equal(preferInvestigation(stale,saved),saved);
  const other=normalizeInvestigation({id:'B',revision:0});assert.equal(preferInvestigation(saved,other),other);
});
test('permanent failures pause immediately and all transient retries are bounded',()=>{
  for(const status of [400,401,403,404,405,413,422,503])assert.equal(advanceRetryDelay(status,1),null);
  for(const status of [undefined,408,409,425,429,500,502,504]){
    assert.equal(advanceRetryDelay(status,1),5000);assert.equal(advanceRetryDelay(status,2),10000);
    assert.equal(advanceRetryDelay(status,5),30000);assert.equal(advanceRetryDelay(status,6),null);
  }
});
test('source normalization retains the PDF checksum for reviewer provenance',()=>{
  assert.equal(normalizeSource({id:'A',title:'Filing',sha256:'a'.repeat(64)}).sha256,'a'.repeat(64));
});
