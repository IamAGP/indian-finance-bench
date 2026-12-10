import test from 'node:test';
import assert from 'node:assert/strict';
import {evidenceFlags,matchesReviewFilter} from '../lib/review-queue';

test('review filters distinguish agent uncertainty, missing citations and independent expert verdicts',()=>{
 const claim={id:'c',text:'A finding',status:'unsupported',citations:[]};
 assert.deepEqual(evidenceFlags(claim),['No citation','Agent: unsupported']);
 assert(matchesReviewFilter(claim,undefined,'unreviewed'));
 assert(matchesReviewFilter(claim,{verdict:'supported'},'evidence_flags'));
 assert(!matchesReviewFilter(claim,{verdict:'supported'},'unsupported'));
 assert(matchesReviewFilter({...claim,status:'supported',citations:[{docId:'a',page:1}]},{verdict:'unsupported'},'unsupported'));
 assert(!matchesReviewFilter(claim,{verdict:'needs_revision'},'unreviewed'));
 assert(matchesReviewFilter(claim,{verdict:'needs_revision'},'needs_revision'));
 assert.deepEqual(evidenceFlags({...claim,status:'conflicting',citations:[{docId:'a',page:1}]}),['Agent: conflicting evidence']);
});
