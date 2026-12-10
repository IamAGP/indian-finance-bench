import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { exportRawTrace } from '../lib/raw-export';
import type { Investigation } from '../lib/server-types';
const investigation: Investigation={id:'run1',title:'Audit',question:'Question?',sourceIds:['a'],status:'completed',createdAt:'now',updatedAt:'now',reviews:[],turns:[{id:'t1',question:'Question?',status:'completed',summary:'Summary',claims:[],calculations:[],events:[],startedAt:'now',rawArchiveKeys:[]}]};
function bucket(values: Record<string,string|null>) {return {get:async(key:string)=>values[key]==null?null:{
 size:Buffer.byteLength(values[key]!),text:async()=>values[key],arrayBuffer:async()=>new TextEncoder().encode(values[key]!).buffer,
}} as unknown as Pick<R2Bucket,'get'>;}
const key='runs/user/run1/t1/1.json';
const archives=[{turnId:'t1',turn:1,key}];
test('raw export streams owner-scoped exchange and explicit completion',async()=>{
 const response=exportRawTrace({investigation,ownerId:'user',archives,bucket:bucket({[key]:JSON.stringify({turn:1,request:{model:'free'},response:{choices:[]}})})});
 const records=(await response.text()).trim().split('\n').map(x=>JSON.parse(x));
 assert.equal(records[1].type,'provider_exchange');assert.equal(records[2].complete,true);assert.equal(records[2].exportedArchives,1);
 assert.equal(records[1].contentIntegrity,'no_stored_digest');
 assert.equal(response.headers.get('Cache-Control'),'private, no-store');assert(!JSON.stringify(records).includes('runs/user/'));
});

test('raw export verifies content-addressed bytes before exposing an exchange',async()=>{
 const original=JSON.stringify({turn:1,request:{},response:{text:'Original 📄'}});
 const digest=createHash('sha256').update(original).digest('hex');
 const contentKey=`runs/user/run1/t1/1-fixture-${digest}.json`;
 const contentArchive=[{...archives[0],key:contentKey}];
 for(const [text,matches] of [[original.replace('📄','��'),false],[original,true]] as const) {
   const response=exportRawTrace({investigation,ownerId:'user',archives:contentArchive,bucket:bucket({[contentKey]:text})});
   const records=(await response.text()).trim().split('\n').map(line=>JSON.parse(line));
   assert.equal(records.at(-1).complete,matches);
   assert.equal(records.at(-1).failedArchives,matches?0:1);
   assert.equal(records[1].type,matches?'provider_exchange':'archive_error');
   if(matches) assert.equal(records[1].contentIntegrity,'sha256_verified');
   else {
     assert.match(records[1].error,/digest/i);
     assert(!('exchange' in records[1]));
     assert(!JSON.stringify(records).includes(contentKey));
   }
 }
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

test('saved archive pointers require a ledger entry before a raw export can report completion',async()=>{
 const saved = structuredClone(investigation);
 saved.turns[0].rawArchiveKeys = [key];
 let reads = 0;
 const response = exportRawTrace({investigation:saved,ownerId:'user',archives:[],bucket:{get:async()=>{reads++;return null;}}});
 const records = (await response.text()).trim().split('\n').map(line=>JSON.parse(line));
 assert.equal(reads,0);
 assert.equal(records[0].expectedArchives,1);
 assert.equal(records[1].type,'archive_error');
 assert.equal(records[1].providerTurn,1);
 assert.equal(records[1].turnId,'t1');
 assert.match(records[1].error,/ledger/i);
 assert.equal(records[2].complete,false);
 assert.equal(records[2].failedArchives,1);
 assert.equal(records[2].exportedArchives,0);
 assert(!JSON.stringify(records).includes(key));
});

test('missing provider steps are counted per turn and available exchanges still export in order',async()=>{
 const saved = structuredClone(investigation);
 saved.turns[0].usage = {requests:3};
 saved.turns.push({...structuredClone(saved.turns[0]),id:'t2',usage:{requests:0}});
 const thirdKey = 'runs/user/run1/t1/3.json', nextKey = 'runs/user/run1/t2/1.json';
 const ledger = [{turnId:'t2',turn:1,key:nextKey},{turnId:'t1',turn:3,key:thirdKey},archives[0]];
 const object = (turn:number)=>JSON.stringify({turn,request:{},response:{}});
 const response = exportRawTrace({investigation:saved,ownerId:'user',archives:ledger,
   bucket:bucket({[key]:object(1),[thirdKey]:object(3),[nextKey]:object(1)})});
 const records = (await response.text()).trim().split('\n').map(line=>JSON.parse(line));
 assert.deepEqual(records.slice(1,-1).map(row=>[row.turnId,row.providerTurn,row.type]),[
   ['t1',1,'provider_exchange'],['t1',2,'archive_error'],['t1',3,'provider_exchange'],['t2',1,'provider_exchange'],
 ]);
 assert.deepEqual(records.at(-1),{type:'export_complete',complete:false,expectedArchives:4,exportedArchives:3,failedArchives:1,requestOnlyArchives:0});
});
