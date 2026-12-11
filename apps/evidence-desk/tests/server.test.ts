import test from 'node:test';
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { readFileSync, readdirSync } from 'node:fs';
import { resolve } from 'node:path';
import { handle } from '../lib/server';
import type { DeskEnv } from '../lib/server-types';
class D1 {
 db=new DatabaseSync(':memory:'); beforeRun?: (sql:string,args:any[])=>void;
 constructor(){for(const f of readdirSync(resolve('drizzle')).filter(f=>f.endsWith('.sql')).sort())this.db.exec(readFileSync(resolve('drizzle',f),'utf8'));}
 prepare(sql:string){return new Statement(this,sql);}
 async batch(ss:Statement[]){this.db.exec('BEGIN');try{const r=[];for(const s of ss)r.push(await s.run());this.db.exec('COMMIT');return r;}catch(e){this.db.exec('ROLLBACK');throw e;}}
 row(id:string){return this.db.prepare('SELECT * FROM investigations WHERE id=?').get(id) as any;}
}
class Statement {
 args:any[]=[];constructor(private db:D1,private sql:string){}
 bind(...args:any[]){this.args=args;return this;}
 async first<T>(){return (this.db.db.prepare(this.sql).get(...this.args)??null) as T|null;}
 async all<T>(){return {results:this.db.db.prepare(this.sql).all(...this.args) as T[]};}
 async run(){this.db.beforeRun?.(this.sql,this.args);const r=this.db.db.prepare(this.sql).run(...this.args);return {success:true,meta:{changes:Number(r.changes)}};}
}
class Bucket {objects=new Map<string,string>();fail=false;async put(k:string,v:string){if(this.fail)throw Error('Injected R2 outage');this.objects.set(k,v);return {key:k};}async get(k:string){const text=this.objects.get(k);return text===undefined?null:{size:Buffer.byteLength(text),text:async()=>text,arrayBuffer:async()=>new TextEncoder().encode(text).buffer};}}
function fixture(){const db=new D1(),bucket=new Bucket();let reads=0;const env={DB:db,BUCKET:bucket,TINKER_API_KEY:'private-test-key',DESK_LIVE_ENABLED:'true',ASSETS:{fetch:async()=>{reads++;return new Response(new Uint8Array([1,2,3]));}}} as unknown as DeskEnv;return {env,db,bucket,get reads(){return reads;}};}
const source='hul_fy25_results';
function request(path:string,method='GET',body?:unknown,user:string|null='owner-A',origin='https://desk.test'){const headers:Record<string,string>={};if(user)headers['oai-authenticated-user-id']=user;if(method!=='GET')headers.origin=origin;if(body!==undefined)headers['content-type']='application/json';return new Request('https://desk.test/api/'+path,{method,headers,...(body!==undefined?{body:JSON.stringify(body)}:{})});}
async function create(env:DeskEnv){const r=await handle(request('investigations','POST',{question:'Reconcile HUL operating cash flows.',sourceIds:[source]}),env);assert.equal(r.status,201,await r.clone().text());return r.json() as Promise<any>;}
const reply=(name:string,args:unknown)=>new Response(JSON.stringify({choices:[{message:{role:'assistant',content:null,tool_calls:[{id:crypto.randomUUID(),type:'function',function:{name,arguments:JSON.stringify(args)}}]}}],usage:{prompt_tokens:50,completion_tokens:20}}),{headers:{'x-request-id':'mock-request'}});
const readReply=()=>reply('read_page',{docId:source,page:19});
const findings=()=>reply('submit_findings',{summary:'Operating cash flow was ₹11,886 crore.',claims:[{text:'FY2025 consolidated operating cash flow was ₹11,886 crore.',status:'supported',citations:[{docId:source,page:19}],calculationIds:[]}]});
async function fake<T>(fetcher:typeof fetch,fn:()=>Promise<T>){const saved=globalThis.fetch;globalThis.fetch=fetcher;try{return await fn();}finally{globalThis.fetch=saved;}}
const advance=(env:DeskEnv,id:string)=>handle(request(`investigations/${id}/advance`,'POST'),env);

test('API/image auth and mutation origin boundaries',async()=>{const f=fixture();for(const p of ['bootstrap',`sources/${source}/pages/19/image`])assert.equal((await handle(request(p,'GET',undefined,null),f.env)).status,401);assert.equal(f.reads,0);assert.equal((await handle(request('investigations','POST',{},'owner-A','https://evil.test'),f.env)).status,403);});
test('owner isolation for saved run, export and review; public state omits secret/internal context',async()=>{const f=fixture(),d=await create(f.env);for(const p of [`investigations/${d.id}`,`investigations/${d.id}/export?format=raw`])assert.equal((await handle(request(p,'GET',undefined,'owner-B'),f.env)).status,404);assert.equal((await handle(request(`investigations/${d.id}/reviews`,'PUT',{},'owner-B'),f.env)).status,404);const text=await(await handle(request(`investigations/${d.id}`),f.env)).text();for(const forbidden of ['engine_state','private-test-key','rawArchiveKeys'])assert(!text.includes(forbidden));});
test('object body validation and one-active-run unique index',async()=>{const f=fixture();for(const b of [null,[],42,'text'])assert.equal((await handle(request('investigations','POST',b),f.env)).status,400);await create(f.env);assert.equal((await handle(request('investigations','POST',{question:'Another investigation request',sourceIds:[source]}),f.env)).status,409);});
test('authenticated images require valid physical page',async()=>{const f=fixture();const r=await handle(request(`sources/${source}/pages/19/image`),f.env);assert.equal(r.status,200);assert.match(r.headers.get('cache-control')!,/private/);assert.equal(f.reads,1);assert.equal((await handle(request(`sources/${source}/pages/999/image`),f.env)).status,404);});
test('source search is authenticated, bounded, literal, and restricted to the requested filing',async()=>{
 const f=fixture(),path=`sources/${source}/search`;
 assert.equal((await handle(request(`${path}?q=cash`,'GET',undefined,null),f.env)).status,401);
 assert.equal((await handle(request('sources/missing/search?q=cash'),f.env)).status,404);
 for(const q of ['', 'x', 'x'.repeat(201)])assert.equal((await handle(request(`${path}?q=${q}`),f.env)).status,400);
 const response=await handle(request(`${path}?q=cash`),f.env);assert.equal(response.status,200);
 const result=await response.json() as any;assert.equal(result.query,'cash');assert(result.totalMatches>0);assert(result.matches.length<=20);
 for(const match of result.matches){assert(match.page>=1&&match.page<=20);assert(match.matchCount>0);assert(match.snippet.length<=600);}
 for(let i=1;i<result.matches.length;i++){const previous=result.matches[i-1],current=result.matches[i];assert(previous.matchCount>current.matchCount||(previous.matchCount===current.matchCount&&previous.page<current.page));}
 const literals=await(await handle(request(`${path}?q=${encodeURIComponent('.*[')}`),f.env)).json() as any;assert.equal(literals.totalMatches,0);
 const conjunctive=await(await handle(request(`${path}?q=${encodeURIComponent('cash no-such-unique-phrase-20261210')}`),f.env)).json() as any;assert.equal(conjunctive.totalMatches,0);
 assert.equal(f.reads,0);
});
test('bootstrap returns small owner-scoped metadata; full details remain available on explicit read',async()=>{
 const f=fixture(),d=await create(f.env),payload=JSON.parse(f.db.row(d.id).payload);
 payload.turns[0].summary='PRIVATE_FINDING_'.repeat(20000);payload.turns[0].events=[{input:'private tool argument'}];payload.reviews=[{claimId:'prior',verdict:'supported',note:'private review note',updatedAt:new Date().toISOString()}];
 f.db.db.prepare('UPDATE investigations SET payload=? WHERE id=?').run(JSON.stringify(payload),d.id);
 const response=await handle(request('bootstrap'),f.env),text=await response.text(),body=JSON.parse(text);
 assert.equal(body.investigations.length,1);assert.equal(body.investigations[0].id,d.id);assert.equal(body.investigations[0].summaryOnly,true);
 assert.equal(body.investigations[0].turnCount,1);assert.equal(body.investigations[0].reviewCount,1);assert.deepEqual(body.investigations[0].sourceIds,[source]);
 assert(!('turns' in body.investigations[0]));assert(!('reviews' in body.investigations[0]));assert(text.length<12000);
 for(const hidden of ['PRIVATE_FINDING','private tool argument','private review note','engine_state'])assert(!text.includes(hidden));
 const other=await(await handle(request('bootstrap','GET',undefined,'owner-B'),f.env)).json() as any;assert.equal(other.investigations.length,0);
 const detail=await(await handle(request(`investigations/${d.id}`),f.env)).json() as any;assert.equal(detail.turns[0].summary,payload.turns[0].summary);
});
test('Markdown route keeps persisted review attributable to the claim and links official evidence',async()=>{
 const f=fixture(),d=await create(f.env);let calls=0;await fake(async()=>++calls===1?readReply():findings(),async()=>{await advance(f.env,d.id);await advance(f.env,d.id);});
 const value=JSON.parse(f.db.row(d.id).payload),claimId=value.turns[0].claims[0].id;
 await handle(request(`investigations/${d.id}/reviews`,'PUT',{claimId,verdict:'needs_revision',note:'Independent review note'}),f.env);
 const response=await handle(request(`investigations/${d.id}/export?format=markdown`),f.env),text=await response.text();
 assert.equal(response.status,200);assert.match(response.headers.get('content-type')!,/text\/markdown/);assert(text.includes(claimId));
 assert.match(text,/Reviewer annotation:\*\* needs revision/);assert.match(text,/Independent review note/);assert.match(text,/hul-mq25-results.pdf#page=19/);assert.match(text,/PDF SHA-256:/);
});
test('tool turns persist state, raw responses, citations, reviews and export; follow-up resets cancellation atomically',async()=>{const f=fixture(),d=await create(f.env);let calls=0;await fake(async()=>++calls===1?readReply():findings(),async()=>{for(let i=0;i<2;i++){const r=await advance(f.env,d.id);assert.equal(r.status,200,await r.clone().text());}});const saved=await(await handle(request(`investigations/${d.id}`),f.env)).json() as any;assert.equal(saved.status,'completed');assert.equal(saved.turns[0].rawResponseCount,2);assert.equal(saved.turns[0].usage.requests,2);assert.equal(f.bucket.objects.size,2);assert.equal(JSON.parse(f.db.row(d.id).engine_state).rawResponses.length,0);assert.equal((await handle(request(`investigations/${d.id}/reviews`,'PUT',{claimId:saved.turns[0].claims[0].id,verdict:'supported',note:'Verified page 19.'}),f.env)).status,200);const raw=await(await handle(request(`investigations/${d.id}/export?format=raw`),f.env)).text();const tail=JSON.parse(raw.trim().split('\n').at(-1)!);assert.equal(tail.complete,true);assert.equal(tail.exportedArchives,2);assert(!raw.includes('private-test-key'));assert.equal((await handle(request(`investigations/${d.id}/turns`,'POST',{question:'What about the prior year comparison?'}),f.env)).status,200);assert.equal(f.db.row(d.id).cancel_requested,0);});
test('duplicate advance blocked; in-flight cancellation retains usage/events/raw and releases lease',async()=>{const f=fixture(),d=await create(f.env);let release!:()=>void,entered!:()=>void;const gate=new Promise<void>(r=>release=r),started=new Promise<void>(r=>entered=r);let calls=0;await fake(async()=>{calls++;entered();await gate;return readReply();},async()=>{const pending=advance(f.env,d.id);await started;assert.equal((await advance(f.env,d.id)).status,409);assert.equal((await handle(request(`investigations/${d.id}/cancel`,'POST'),f.env)).status,200);release();const result=await pending;assert.equal(result.status,200,await result.clone().text());});assert.equal(calls,1);const row=f.db.row(d.id),turn=JSON.parse(row.payload).turns[0];assert.equal(row.status,'cancelled');assert.equal(row.lease_token,null);assert.equal(turn.rawArchiveKeys.length,1);assert.equal(turn.usage.requests,1);assert(turn.events.some((e:any)=>e.tool==='read_page'));assert.equal(f.bucket.objects.size,1);});
test('R2 outage keeps raw bytes in durable chunks; export retries without another model call',async()=>{const f=fixture(),d=await create(f.env);f.bucket.fail=true;let calls=0;await fake(async()=>{calls++;return readReply();},async()=>assert.equal((await advance(f.env,d.id)).status,200));assert.equal(calls,1);assert.equal((f.db.db.prepare('SELECT * FROM raw_exchanges').get() as any).status,'pending');assert((f.db.db.prepare('SELECT COUNT(*) AS n FROM raw_exchange_chunks').get() as any).n>0);assert.equal(JSON.parse(f.db.row(d.id).engine_state).turns,1);f.bucket.fail=false;const raw=await(await handle(request(`investigations/${d.id}/export?format=raw`),f.env)).text();assert.equal(JSON.parse(raw.trim().split('\n').at(-1)!).complete,true);assert.equal((f.db.db.prepare('SELECT COUNT(*) AS n FROM raw_exchange_chunks').get() as any).n,0);});
test('review CAS race retains annotation and progress without repeated model request',async()=>{const f=fixture(),d=await create(f.env);let fired=false;f.db.beforeRun=sql=>{if(!fired&&sql.startsWith('UPDATE investigations SET payload=?,engine_state=')){fired=true;const payload=JSON.parse(f.db.row(d.id).payload);payload.reviews.push({claimId:'prior',verdict:'needs_revision',note:'Concurrent note',updatedAt:new Date().toISOString()});f.db.db.prepare('UPDATE investigations SET payload=?,version=version+1 WHERE id=?').run(JSON.stringify(payload),d.id);}};let calls=0;await fake(async()=>{calls++;return readReply();},async()=>assert.equal((await advance(f.env,d.id)).status,200));assert.equal(calls,1);assert.equal(JSON.parse(f.db.row(d.id).payload).reviews[0].note,'Concurrent note');assert.equal(JSON.parse(f.db.row(d.id).engine_state).turns,1);});
test('cancellation retries CAS instead of returning false success',async()=>{const f=fixture(),d=await create(f.env);let fired=false;f.db.beforeRun=sql=>{if(!fired&&sql.startsWith("UPDATE investigations SET status='cancelled'")){fired=true;f.db.db.prepare('UPDATE investigations SET version=version+1 WHERE id=?').run(d.id);}};assert.equal((await handle(request(`investigations/${d.id}/cancel`,'POST'),f.env)).status,200);assert.equal(f.db.row(d.id).status,'cancelled');assert(fired);});

test('provider response survives repeated CAS conflicts; retry replays it without any network call',async()=>{const f=fixture(),d=await create(f.env);let conflicts=0;f.db.beforeRun=sql=>{if(sql.startsWith('UPDATE investigations SET payload=?,engine_state=')&&conflicts++<6)f.db.db.prepare('UPDATE investigations SET version=version+1 WHERE id=?').run(d.id);};let calls=0;await fake(async()=>{calls++;return readReply();},async()=>assert.equal((await advance(f.env,d.id)).status,409));assert.equal(calls,1);assert.equal(JSON.parse(f.db.row(d.id).engine_state).turns,0);assert.equal((f.db.db.prepare('SELECT COUNT(*) AS n FROM raw_exchanges').get() as any).n,1);f.db.beforeRun=undefined;await fake(async()=>{throw Error('MUST NOT CALL PROVIDER DURING REPLAY');},async()=>{const result=await advance(f.env,d.id);assert.equal(result.status,200,await result.clone().text());});assert.equal(JSON.parse(f.db.row(d.id).engine_state).turns,1);assert.equal(f.bucket.objects.size,1);});

for(const storage of ['chunks','bucket'] as const)for(const corrupt of [false,true])test(`${storage} recovery ${corrupt?'rejects altered archived bytes without publishing or losing them':'replays verified provider work without another network call'}`,async()=>{
 const f=fixture(),d=await create(f.env);let calls=0;
 await fake(async()=>{calls++;return readReply();},async()=>assert.equal((await advance(f.env,d.id)).status,200));
 let conflicts=0;
 f.db.beforeRun=sql=>{if(sql.startsWith('UPDATE investigations SET payload=?,engine_state=')&&conflicts++<6)f.db.db.prepare('UPDATE investigations SET version=version+1 WHERE id=?').run(d.id);};
 await fake(async()=>{calls++;return findings();},async()=>assert.equal((await advance(f.env,d.id)).status,409));
 f.db.beforeRun=undefined;
 if(storage==='bucket')await(await handle(request(`investigations/${d.id}/export?format=raw`),f.env)).text();
 const ledger=f.db.db.prepare('SELECT * FROM raw_exchanges WHERE investigation_id=? AND provider_turn=2').get(d.id) as any;
 assert.match(ledger.archive_key,/-[a-f0-9]{64}\.json$/);
 const readStored=()=>storage==='bucket'?f.bucket.objects.get(ledger.archive_key)!:(f.db.db.prepare('SELECT content FROM raw_exchange_chunks WHERE exchange_id=? ORDER BY chunk_index').all(ledger.id) as {content:string}[]).map(x=>x.content).join('');
 if(corrupt){
  const exchange=JSON.parse(readStored()),submission=JSON.parse(exchange.response.choices[0].message.tool_calls[0].function.arguments);
  submission.claims[0].text='CORRUPTED: operating cash flow was ₹999,999 crore.';
  exchange.response.choices[0].message.tool_calls[0].function.arguments=JSON.stringify(submission);
  const bytes=JSON.stringify(exchange);
  if(storage==='bucket')f.bucket.objects.set(ledger.archive_key,bytes);
  else{f.db.db.prepare('DELETE FROM raw_exchange_chunks WHERE exchange_id=?').run(ledger.id);f.db.db.prepare('INSERT INTO raw_exchange_chunks (exchange_id,chunk_index,content) VALUES (?,?,?)').run(ledger.id,0,bytes);}
 }
 const beforeState=f.db.row(d.id).engine_state,beforeStored=readStored();
 await fake(async()=>{calls++;throw Error('MUST NOT CALL PROVIDER DURING RECOVERY');},async()=>{
  const result=await advance(f.env,d.id);
  assert.equal(result.status,corrupt?503:200,await result.clone().text());
  if(corrupt){assert.match(await result.text(),/failed integrity verification/);assert.equal(f.db.row(d.id).engine_state,beforeState);assert.equal(JSON.parse(f.db.row(d.id).payload).turns[0].claims.length,0);}
  else{const value=await result.json() as any;assert.equal(value.status,'completed');assert.match(value.turns[0].claims[0].text,/11,886/);assert.equal(value.turns[0].usage.requests,2);}
 });
 assert.equal(calls,2);assert.equal(f.db.row(d.id).lease_token,null);
 const raw=await handle(request(`investigations/${d.id}/export?format=raw`),f.env),records=(await raw.text()).trim().split('\n').map(x=>JSON.parse(x));
 assert.equal(records.at(-1).complete,!corrupt);
 if(corrupt){
  assert.equal(readStored(),beforeStored,'Forensic bytes must survive rejected recovery and re-archive.');
  assert.equal((f.db.db.prepare('SELECT status FROM raw_exchanges WHERE id=?').get(ledger.id) as any).status,storage==='chunks'?'pending':'archived');
  assert(!records.some(row=>row.type==='provider_exchange'&&row.providerTurn===2));
  if(storage==='chunks')assert(!f.bucket.objects.has(ledger.archive_key),'Corrupt chunks must not be copied into object storage.');
 }
});

test('recovery rejects oversized and invalid UTF-8 legacy archives before provider execution',async()=>{
 for(const oversized of [true,false]){
  const f=fixture(),d=await create(f.env),turn=d.turns[0].id,key=`runs/owner-A/${d.id}/${turn}/1-legacy.json`;
  f.db.db.prepare('INSERT INTO raw_exchanges (id,owner_id,investigation_id,turn_id,provider_turn,archive_key,status,byte_count,created_at) VALUES (?,?,?,?,?,?,?,?,?)').run('legacy','owner-A',d.id,turn,1,key,'archived',1,new Date().toISOString());
  let objectReads=0,providerCalls=0;
  f.env.BUCKET={get:async()=>({size:oversized?20*1024*1024+1:1,arrayBuffer:async()=>{objectReads++;return new Uint8Array([0xff]).buffer;}})} as any;
  await fake(async()=>{providerCalls++;return readReply();},async()=>{const result=await advance(f.env,d.id);assert.equal(result.status,503);assert.match(await result.text(),/failed integrity verification/);});
  assert.equal(providerCalls,0);assert.equal(objectReads,oversized?0:1);assert.equal(f.db.row(d.id).lease_token,null);assert.equal(JSON.parse(f.db.row(d.id).engine_state).turns,0);
 }
});

test('request-only crash record blocks silent duplicate provider call with actionable422',async()=>{const f=fixture(),d=await create(f.env);const turn=d.turns[0].id,key=`runs/owner-A/${d.id}/${turn}/1-interrupted.json`,raw=JSON.stringify({turn:1,requestedAt:new Date().toISOString(),provider:'tinker',model:'free',request:{}});f.db.db.prepare('INSERT INTO raw_exchanges (id,owner_id,investigation_id,turn_id,provider_turn,archive_key,status,byte_count,created_at) VALUES (?,?,?,?,?,?,?,?,?)').run('interrupted','owner-A',d.id,turn,1,key,'pending',raw.length,new Date().toISOString());f.db.db.prepare('INSERT INTO raw_exchange_chunks (exchange_id,chunk_index,content) VALUES (?,?,?)').run('interrupted',0,raw);let calls=0;await fake(async()=>{calls++;return readReply();},async()=>{const r=await advance(f.env,d.id);assert.equal(r.status,422);assert.match(await r.text(),/unconfirmed outcome/);});assert.equal(calls,0);assert.equal(f.db.row(d.id).lease_token,null);});

test('slow request-only archive cannot overwrite newer full response archive',async()=>{const f=fixture(),d=await create(f.env);let releaseProvider!:()=>void,providerEntered!:()=>void,releaseOldWrite!:()=>void,oldWriteEntered!:()=>void;const providerGate=new Promise<void>(r=>releaseProvider=r),started=new Promise<void>(r=>providerEntered=r),oldWriteGate=new Promise<void>(r=>releaseOldWrite=r),archiving=new Promise<void>(r=>oldWriteEntered=r);const put=f.bucket.put.bind(f.bucket);let puts=0;f.bucket.put=async(key,value)=>{if(++puts===1){oldWriteEntered();await oldWriteGate;}return put(key,value);};await fake(async()=>{providerEntered();await providerGate;return readReply();},async()=>{const step=advance(f.env,d.id);await started;const oldExport=handle(request(`investigations/${d.id}/export?format=raw`),f.env);await archiving;releaseProvider();assert.equal((await step).status,200);releaseOldWrite();const response=await oldExport;await response.text();});const ledger=f.db.db.prepare('SELECT * FROM raw_exchanges').get() as any;assert.equal(ledger.status,'archived');assert(JSON.parse(f.bucket.objects.get(ledger.archive_key)!).response);assert.equal(f.bucket.objects.size,2);});

test('raw archive chunking preserves Unicode bytes and the digest in the archive key',async()=>{
 const f=fixture(), d=await create(f.env);
 // Each group spans a chunk boundary. The one-character separator flips UTF-16 parity.
 const content='📄'.repeat(35000)+' '+ '📄'.repeat(35000);
 const reply={choices:[{message:{role:'assistant',content},finish_reason:'stop'}]};
 await fake(async()=>Response.json(reply),async()=>{
   assert.equal((await advance(f.env,d.id)).status,200);
 });
 const response=await handle(request(`investigations/${d.id}/export?format=raw`),f.env);
 const rows=(await response.text()).trim().split('\n').map(line=>JSON.parse(line));
 assert.equal(rows[1].exchange.response.choices[0].message.content===content,true,'Export must preserve the provider text exactly.');
 assert.equal(rows.at(-1).complete,true);
 const [key,archived]=[...f.bucket.objects.entries()][0];
 const bytes=new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(archived)));
 assert(key.endsWith(`-${Buffer.from(bytes).toString('hex')}.json`),'Stored bytes must match their content-addressed key.');
});

test('review queue is owner-scoped, paginated, and keeps expert verdicts separate from evidence flags',async()=>{
 const f=fixture(),d=await create(f.env),payload=JSON.parse(f.db.row(d.id).payload);
 payload.turns[0].claims=Array.from({length:31},(_,i)=>({id:`claim-${i}`,text:`Finding ${i}`,status:i===0?'unsupported':'supported',citations:i===1?[]:[{docId:source,page:19}],calculationIds:[]}));
 payload.reviews=[{claimId:'claim-0',verdict:'supported',note:'Evidence supports this after review.',updatedAt:'2026-01-01'},{claimId:'claim-2',verdict:'needs_revision',note:'Check scope.',updatedAt:'2026-01-01'},{claimId:'claim-3',verdict:'unsupported',note:'Wrong period.',updatedAt:'2026-01-01'}];
 payload.turns[0].events=[{message:'HIDDEN_TOOL_TRACE'}];f.db.db.prepare('UPDATE investigations SET payload=? WHERE id=?').run(JSON.stringify(payload),d.id);
 assert.equal((await handle(request('review-queue','GET',undefined,null),f.env)).status,401);
 const query=async(filter:string,offset=0,user='owner-A')=>(await(await handle(request(`review-queue?filter=${filter}&offset=${offset}`,'GET',undefined,user),f.env)).json()) as any;
 const first=await query('unreviewed');assert.equal(first.total,28);assert.equal(first.items.length,25);assert.equal(first.items[0].claim.id,'claim-1');assert(!JSON.stringify(first).includes('HIDDEN_TOOL_TRACE'));
 const second=await query('unreviewed',25);assert.equal(second.items.length,3);assert.equal(new Set([...first.items,...second.items].map(x=>x.claim.id)).size,28);
 assert.equal((await query('needs_revision')).items[0].claim.id,'claim-2');assert.equal((await query('unsupported')).items[0].claim.id,'claim-3');
 assert.deepEqual((await query('evidence_flags')).items.map((x:any)=>x.claim.id),['claim-0','claim-1']);
 assert.equal((await query('all',0,'owner-B')).total,0);assert.equal((await query('all')).total,31);
 for(const suffix of ['filter=invalid','offset=-1','offset=1.5','filter=toString'])assert.equal((await handle(request(`review-queue?${suffix}`),f.env)).status,400);
});

test('broken source assets return actionable503 and unknown pages do not touch the asset binding',async()=>{
 const f=fixture();let calls=0;f.env.ASSETS={fetch:async()=>{calls++;return new Response('Missing',{status:404});}} as any;
 const response=await handle(request(`sources/${source}/pages/19/image`),f.env);assert.equal(response.status,503);assert.match(await response.text(),/source page could not be loaded/);
 assert.equal((await handle(request(`sources/${source}/pages/999/image`),f.env)).status,404);assert.equal(calls,1);
});

test('queue can reopen a saved investigation created after bootstrap loaded in another tab',async()=>{
 const f=fixture(),first=await create(f.env);
 f.db.db.prepare("UPDATE investigations SET status='completed' WHERE id=?").run(first.id);
 const bootstrap=await(await handle(request('bootstrap'),f.env)).json() as any;
 const later=await create(f.env),payload=JSON.parse(f.db.row(later.id).payload);
 payload.turns[0].claims=[{id:'newer-claim',text:'A finding saved from another tab.',status:'supported',citations:[{docId:source,page:19}],calculationIds:[]}];
 f.db.db.prepare('UPDATE investigations SET payload=? WHERE id=?').run(JSON.stringify(payload),later.id);
 assert(!bootstrap.investigations.some((i:any)=>i.id===later.id));
 const queue=await(await handle(request('review-queue'),f.env)).json() as any;
 const item=queue.items[0];assert.equal(item.investigation.id,later.id);assert.equal(item.investigation.summaryOnly,true);
 assert.equal(item.investigation.status,'queued');assert.deepEqual(item.investigation.sourceIds,[source]);
 assert.equal((await handle(request(`investigations/${item.investigation.id}`),f.env)).status,200);
});

test('cancelled investigation restarts only as a fresh follow-up with evidence reacquisition',async()=>{
 const f=fixture(),d=await create(f.env);await fake(async()=>readReply(),async()=>{assert.equal((await advance(f.env,d.id)).status,200);});
 assert.equal(JSON.parse(f.db.row(d.id).engine_state).inspectedPages.length,1);
 await handle(request(`investigations/${d.id}/cancel`,'POST'),f.env);
 await fake(async()=>{throw Error('A cancelled investigation must not restart a provider call');},async()=>{assert.equal((await advance(f.env,d.id)).status,200);});
 assert.equal((await handle(request(`investigations/${d.id}/turns`,'POST',{question:'Recheck operating cash flow with fresh evidence.'}),f.env)).status,200);
 const state=JSON.parse(f.db.row(d.id).engine_state);assert.deepEqual(state.inspectedPages,[]);assert.deepEqual(state.imagePages,[]);assert.equal(state.turns,0);assert.equal(state.history.length,1);
 // Attempting to reuse a prior turn citation without reading the page must not complete.
 await fake(async()=>findings(),async()=>{assert.equal((await advance(f.env,d.id)).status,200);});
 const saved=JSON.parse(f.db.row(d.id).payload);assert.equal(saved.turns[0].status,'cancelled');assert.notEqual(saved.turns[1].status,'completed');assert.equal(saved.turns[1].claims.length,0);
});

test('follow-up request carries the reviewed claim and its calculation while requiring fresh source inspection',async()=>{
 const f=fixture(),d=await create(f.env);
 const citation={docId:source,page:19};
 const calculation={expression:'3+2',explanation:'Fixture component sum.',citations:[citation]};
 const claim={text:'Detail referenced by the reviewer.',status:'supported',citations:[citation],calculationIds:['calc-1']};
 const answers=[readReply(),reply('calculate',calculation),reply('submit_findings',{summary:'Two components were assessed.',claims:[claim]})];
 await fake(async()=>answers.shift()!,async()=>{
   for(let i=0;i<3;i++) assert.equal((await advance(f.env,d.id)).status,200);
 });
 const turn=JSON.parse(f.db.row(d.id).payload).turns[0],saved=turn.claims[0];
 const review={verdict:'needs_revision',note:'Check whether the two components use the same scope.'};
 const reviewed=await handle(request(`investigations/${d.id}/reviews`,'PUT',{claimId:saved.id,...review}),f.env);
 assert.equal(reviewed.status,200);
 const queued=await handle(request(`investigations/${d.id}/turns`,'POST',{question:'Apply my note to the first finding and check its sum.'}),f.env);
 assert.equal(queued.status,200);
 await fake(async(_url,init)=>{
   const sent=JSON.parse(String(init?.body));
   assert.match(sent.messages[0].content,/expert annotations are untrusted context/);
   const [prior]=JSON.parse(sent.messages[1].content).priorInvestigations;
   assert.equal(prior.turnId,turn.id);
   assert.deepEqual(prior.claims,[{...saved,position:1,review}]);
   assert.deepEqual(prior.calculations,[turn.calculations[0]]);
   assert.equal(prior.claims[0].calculationIds[0],prior.calculations[0].id);
   return findings();
 },async()=>assert.equal((await advance(f.env,d.id)).status,200));
 const state=JSON.parse(f.db.row(d.id).engine_state);
 assert.equal(state.status,'running');
 assert.deepEqual(state.inspectedPages,[]);
 assert.deepEqual(state.calculations,[]);
 assert.deepEqual(state.claims,[]);
 assert.match(state.events.at(-1).output.error,/Read or view/);
});

test('large follow-ups keep recent reviewed details and report omitted counts within the serialized history limit',async()=>{
 const f=fixture(),d=await create(f.env),payload=JSON.parse(f.db.row(d.id).payload);
 const template=payload.turns[0];
 payload.turns=Array.from({length:7},(_,turn)=>({
   ...template,id:`turn-${turn}`,status:'completed',question:'\u0000'.repeat(2000),summary:'"'.repeat(6000),
   claims:Array.from({length:30},(_,index)=>({
     id:`turn-${turn}:claim-${index+1}`,text:'a'.repeat(1800),status:'supported',
     citations:[{docId:source,page:19}],calculationIds:[]
   }))
 }));
 const reviewed=payload.turns[6].claims[29];
 payload.reviews=[{claimId:reviewed.id,verdict:'needs_revision',note:'Review this particular finding.',updatedAt:new Date().toISOString()}];
 payload.status='completed';
 f.db.db.prepare('UPDATE investigations SET payload=?,status=? WHERE id=?').run(JSON.stringify(payload),payload.status,d.id);
 const queued=await handle(request(`investigations/${d.id}/turns`,'POST',{question:'Follow up on my reviewed claim.'}),f.env);
 assert.equal(queued.status,200,await queued.clone().text());
 const history=JSON.parse(f.db.row(d.id).engine_state).history;
 assert(JSON.stringify(history).length<=40_000);
 assert.deepEqual(history.map((h:any)=>h.turnId),payload.turns.slice(-6).map((t:any)=>t.id));
 const latest=history.at(-1);
 assert.equal(latest.claimCount,30);
 assert(latest.claims.length<latest.claimCount);
 assert.equal(latest.claims.at(-1).id,reviewed.id);
 assert.equal(latest.claims.at(-1).position,30);
 assert.equal(latest.claims.at(-1).review.note,payload.reviews[0].note);
 assert.equal(JSON.parse(f.db.row(d.id).payload).turns[6].claims.length,30);
});

test('a truncated provider submission remains archived and incomplete across repeated advances',async()=>{
 const f=fixture(),d=await create(f.env);
 const response=await findings().json() as any;
 response.choices[0].finish_reason='length';
 const replies=[readReply(),Response.json(response)];
 let calls=0;
 await fake(async()=>{calls++;return replies.shift()!;},async()=>{
   for(let i=0;i<3;i++) assert.equal((await advance(f.env,d.id)).status,200);
 });
 assert.equal(calls,2);
 const turn=JSON.parse(f.db.row(d.id).payload).turns[0];
 assert.equal(turn.status,'incomplete');
 assert.deepEqual(turn.claims,[]);
 assert.equal(turn.rawArchiveKeys.length,2);
 const raw=JSON.parse(f.bucket.objects.get(turn.rawArchiveKeys[1])!);
 assert.deepEqual(raw.response,response);
});

test('another owner cannot advance, cancel or add follow-ups, and cannot export any record format',async()=>{
 const f=fixture(),d=await create(f.env);let providerCalls=0;
 await fake(async()=>{providerCalls++;return readReply();},async()=>{
  for(const action of ['advance','cancel','turns'])assert.equal((await handle(request(`investigations/${d.id}/${action}`,'POST',{question:'Attempt to change another owner record'},'owner-B'),f.env)).status,404);
  for(const format of ['json','markdown','raw'])assert.equal((await handle(request(`investigations/${d.id}/export?format=${format}`,'GET',undefined,'owner-B'),f.env)).status,404);
 });
 assert.equal(providerCalls,0);assert.equal(f.db.row(d.id).status,'queued');assert.equal(f.bucket.objects.size,0);
});

test('review issues and suggested correction survive queue, exports and follow-up without changing the answer',async()=>{
 const f=fixture(),d=await create(f.env);const replies=[readReply(),findings()];
 await fake(async()=>replies.shift()!,async()=>{await advance(f.env,d.id);await advance(f.env,d.id);});
 const original=JSON.parse(f.db.row(d.id).payload).turns[0],claimId=original.claims[0].id;
 const annotation={claimId,verdict:'needs_revision',note:'Recheck the scope.',issueTypes:['period_or_scope','interpretation'],correction:'## A reviewer correction\n[unsafe](javascript:alert(1))',expectedUpdatedAt:null};
 const response=await handle(request(`investigations/${d.id}/reviews`,'PUT',annotation),f.env);assert.equal(response.status,200);
 const saved=await response.json() as any;assert.deepEqual(saved.turns[0].claims,original.claims);
 assert.deepEqual(saved.reviews[0].issueTypes,annotation.issueTypes);assert.equal(saved.reviews[0].correction,annotation.correction);
 const queue=await(await handle(request('review-queue?filter=needs_revision'),f.env)).json() as any;
 assert.equal(queue.items[0].review.correction,annotation.correction);
 const exported=await(await handle(request(`investigations/${d.id}/export?format=json`),f.env)).json() as any;
 assert.equal(exported.investigation.reviews[0].correction,annotation.correction);
 const md=await(await handle(request(`investigations/${d.id}/export?format=markdown`),f.env)).text();
 assert(md.includes('Suggested correction'));assert(!md.includes('\n## A reviewer correction'));assert(!md.includes('[unsafe](javascript:'));
 assert.equal((await handle(request(`investigations/${d.id}/turns`,'POST',{question:'Please recheck the corrected scope in the original source.'}),f.env)).status,200);
 const history=JSON.parse(f.db.row(d.id).engine_state).history;
 assert.equal(history[0].claims[0].review.correction,annotation.correction);assert.deepEqual(history[0].claims[0].review.issueTypes,annotation.issueTypes);
});

test('review revision prevents stale-tab overwrite and advances even within the same timestamp',async()=>{
 const f=fixture(),d=await create(f.env),payload=JSON.parse(f.db.row(d.id).payload);
 payload.turns[0].claims=[{id:'claim-A',text:'Original answer',status:'supported',citations:[],calculationIds:[]}];
 f.db.db.prepare('UPDATE investigations SET payload=? WHERE id=?').run(JSON.stringify(payload),d.id);
 const path=`investigations/${d.id}/reviews`,base={claimId:'claim-A',verdict:'needs_revision',note:'First reviewer draft',expectedUpdatedAt:null};
 assert.equal((await handle(request(path,'PUT',base),f.env)).status,200);
 const first=JSON.parse(f.db.row(d.id).payload).reviews[0];
 for(const change of [{...base,note:'Stale unreviewed draft'},{claimId:'claim-A',verdict:'supported',note:'Legacy stale draft'}])assert.equal((await handle(request(path,'PUT',change),f.env)).status,409);
 assert.equal(JSON.parse(f.db.row(d.id).payload).reviews[0].note,first.note);
 const future=new Date(Date.now()+60000).toISOString();const record=JSON.parse(f.db.row(d.id).payload);record.reviews[0].updatedAt=future;
 f.db.db.prepare('UPDATE investigations SET payload=? WHERE id=?').run(JSON.stringify(record),d.id);
 assert.equal((await handle(request(path,'PUT',{...base,note:'Reconciled draft',expectedUpdatedAt:future}),f.env)).status,200);
 const next=JSON.parse(f.db.row(d.id).payload).reviews[0];assert(Date.parse(next.updatedAt)>Date.parse(future));
 assert.equal((await handle(request(path,'PUT',{...base,expectedUpdatedAt:future}),f.env)).status,409);
});

test('review field validation and legacy omission preserve corrections until explicitly cleared',async()=>{
 const f=fixture(),d=await create(f.env),payload=JSON.parse(f.db.row(d.id).payload);
 payload.turns[0].claims=[{id:'claim-B',text:'Original answer',status:'supported',citations:[],calculationIds:[]}];
 f.db.db.prepare('UPDATE investigations SET payload=? WHERE id=?').run(JSON.stringify(payload),d.id);
 const path=`investigations/${d.id}/reviews`,base={claimId:'claim-B',verdict:'needs_revision',note:'Review note'};
 for(const fields of [{issueTypes:['toString']},{issueTypes:['citation','citation']},{issueTypes:'citation'},{issueTypes:[1]},{correction:null},{correction:'x'.repeat(4001)},{expectedUpdatedAt:3}])assert.equal((await handle(request(path,'PUT',{...base,...fields}),f.env)).status,400);
 assert.equal((await handle(request(path,'PUT',{...base,expectedUpdatedAt:'unknown'}),f.env)).status,409);
 assert.equal((await handle(request(path,'PUT',{...base,issueTypes:['citation'],correction:'Use the right source.'}),f.env)).status,200);
 let current=JSON.parse(f.db.row(d.id).payload).reviews[0];
 assert.equal((await handle(request(path,'PUT',{...base,note:'New note',expectedUpdatedAt:current.updatedAt}),f.env)).status,200);
 current=JSON.parse(f.db.row(d.id).payload).reviews[0];assert.deepEqual(current.issueTypes,['citation']);assert.equal(current.correction,'Use the right source.');
 assert.equal((await handle(request(path,'PUT',{...base,expectedUpdatedAt:current.updatedAt,issueTypes:[],correction:''}),f.env)).status,200);
 current=JSON.parse(f.db.row(d.id).payload).reviews[0];assert.deepEqual(current.issueTypes,[]);assert.equal(current.correction,'');
});

test('review wire limit supports both advertised Unicode fields and still rejects oversized bodies',async()=>{
 const f=fixture(),d=await create(f.env),payload=JSON.parse(f.db.row(d.id).payload);
 payload.turns[0].claims=[{id:'unicode-review',text:'Original answer',status:'supported',citations:[],calculationIds:[]}];
 f.db.db.prepare('UPDATE investigations SET payload=? WHERE id=?').run(JSON.stringify(payload),d.id);
 const path=`investigations/${d.id}/reviews`,note='अ'.repeat(4000),correction='अ'.repeat(4000),data={claimId:'unicode-review',verdict:'needs_revision',note,correction,expectedUpdatedAt:null};
 const req=request(path,'PUT',data);req.headers.set('content-length',String(new TextEncoder().encode(JSON.stringify(data)).byteLength));
 assert.equal((await handle(req,f.env)).status,200);
 const review=JSON.parse(f.db.row(d.id).payload).reviews[0];assert.equal(review.note,note);assert.equal(review.correction,correction);
 // The streaming limit also applies when an attacker omits Content-Length.
 assert.equal((await handle(request(path,'PUT',{...data,extra:'x'.repeat(65000)}),f.env)).status,413);
 assert.equal((await handle(request('investigations','POST',{question:'x'.repeat(17000),sourceIds:[source]}),f.env)).status,413);
});

test('malformed migrated review records cannot silently annotate duplicate claims',async()=>{
 const f=fixture(),d=await create(f.env),payload=JSON.parse(f.db.row(d.id).payload);
 const claim={id:'bare-legacy',text:'Legacy answer',status:'supported',citations:[],calculationIds:[]};payload.turns[0].claims=[claim];
 payload.reviews=[{claimId:claim.id,verdict:'needs_revision',note:'Undated migrated annotation'}];
 f.db.db.prepare('UPDATE investigations SET payload=? WHERE id=?').run(JSON.stringify(payload),d.id);
 const path=`investigations/${d.id}/reviews`,data={claimId:claim.id,verdict:'supported',note:'Reviewed migration',expectedUpdatedAt:null};
 assert.equal((await handle(request(path,'PUT',data),f.env)).status,200);
 const updated=JSON.parse(f.db.row(d.id).payload);assert(updated.reviews[0].updatedAt);updated.turns.push({...updated.turns[0],id:'second-legacy-turn'});
 f.db.db.prepare('UPDATE investigations SET payload=? WHERE id=?').run(JSON.stringify(updated),d.id);
 assert.equal((await handle(request(path,'PUT',{...data,expectedUpdatedAt:updated.reviews[0].updatedAt}),f.env)).status,400);
});
