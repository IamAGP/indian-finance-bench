import test from 'node:test';
import assert from 'node:assert/strict';
import { exportRawTrace } from '../lib/raw-export';
import type { Investigation } from '../lib/server-types';
const investigation: Investigation={id:'run1',title:'Audit',question:'Question?',sourceIds:['a'],status:'completed',createdAt:'now',updatedAt:'now',reviews:[],turns:[{id:'t1',question:'Question?',status:'completed',summary:'Summary',claims:[],calculations:[],events:[],startedAt:'now',rawArchiveKeys:[]}]};
function bucket(values: Record<string,string|null>) {return {get:async(key:string)=>values[key]==null?null:{size:values[key]!.length,text:async()=>values[key]}} as unknown as Pick<R2Bucket,'get'>;}
const key='runs/user/run1/t1/1.json';
const archives=[{turnId:'t1',turn:1,key}];
test('raw export streams owner-scoped exchange and explicit completion',async()=>{
 const response=exportRawTrace({investigation,ownerId:'user',archives,bucket:bucket({[key]:JSON.stringify({turn:1,request:{model:'free'},response:{choices:[]}})})});
 const records=(await response.text()).trim().split('\n').map(x=>JSON.parse(x));
 assert.equal(records[1].type,'provider_exchange');assert.equal(records[2].complete,true);assert.equal(records[2].exportedArchives,1);
 assert.equal(response.headers.get('Cache-Control'),'private, no-store');assert(!JSON.stringify(records).includes('runs/user/'));
});
test('raw export rejects cross-owner archive keys before reading storage',()=>{
 assert.throws(()=>exportRawTrace({investigation,ownerId:'other-user',archives,bucket:bucket({})}),/belong/);
});
test('missing and malformed raw objects are surfaced as export errors',async()=>{
 for(const value of [null,'not json','null']) {
 const records=(await exportRawTrace({investigation,ownerId:'user',archives,bucket:bucket({[key]:value})}).text()).trim().split('\n').map(x=>JSON.parse(x));
 assert.equal(records[1].type,'archive_error');assert.equal(records[2].complete,false);assert.equal(records[2].failedArchives,1);
 }
});
test('request-only crash checkpoints are preserved and flagged incomplete',async()=>{
 const records=(await exportRawTrace({investigation,ownerId:'user',archives,bucket:bucket({[key]:'{"request":{"model":"free"},"turn":1}'})}).text()).trim().split('\n').map(x=>JSON.parse(x));
 assert.equal(records[1].responseRecorded,false);assert.equal(records[2].complete,false);assert.equal(records[2].requestOnlyArchives,1);
});
test('pending latest revision never exports a stale request object',async()=>{
 let reads=0;
 const response=exportRawTrace({investigation,ownerId:'user',archives:[{...archives[0],status:'pending'}],bucket:{get:async()=>{reads++;return null;}} as unknown as Pick<R2Bucket,'get'>});
 const records=(await response.text()).trim().split('\n').map(x=>JSON.parse(x));
 assert.equal(reads,0);assert.equal(records[1].type,'archive_error');assert.equal(records[2].complete,false);
});
