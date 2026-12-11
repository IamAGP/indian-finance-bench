import test from 'node:test';
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { readFileSync, readdirSync } from 'node:fs';
import { resolve } from 'node:path';
import { handle } from '../lib/server';
import sources from '../data/sources.json';
import pages from '../data/pages.json';
import locks from '../data/source-lock.json';
import proofs from '../data/source-integrity.json';
import { sourceDigest } from '../lib/source-provenance';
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


function completed(f:ReturnType<typeof fixture>,id:string){const d=JSON.parse(f.db.row(id).payload);d.status='completed';d.turns[0].status='completed';d.turns[0].claims=[{id:'fixture-claim',text:'Synthetic test finding.',status:'supported',citations:[{docId:source,page:19}],calculationIds:[]}];f.db.db.prepare("UPDATE investigations SET status='completed',payload=? WHERE id=?").run(JSON.stringify(d),id);return d;}
const exported=async(env:DeskEnv,id:string)=>(await handle(request(`investigations/${id}/export?format=json`),env)).json() as Promise<any>;
const scoped=(id:string,suffix:string)=>`sources/${source}/${suffix}${suffix.includes('?')?'&':'?'}investigationId=${id}`;
async function noNetwork(fn:()=>Promise<void>){let calls=0;await fake(async()=>{calls++;throw Error('Unexpected provider invocation');},fn);assert.equal(calls,0);}
async function catalogRevision(fn:()=>Promise<void>){
 const m=sources.find(s=>s.id===source)!,l=locks.sources.find(s=>s.id===source)!,p=proofs.find(s=>s.id===source)!;const old=[structuredClone(m),structuredClone(l),structuredClone(p)];
 Object.assign(m,{sha256:'f'.repeat(64),url:'https://example.invalid/corrected.pdf',title:'Synthetic revised filing'});Object.assign(l,{sha256:m.sha256,url:m.url,title:m.title});p.pdfSha256=m.sha256;
 try{await fn();}finally{Object.assign(m,old[0]);Object.assign(l,old[1]);Object.assign(p,old[2]);}
}

test('creation pins prepared PDF and page identities; unchanged read/JSON/Markdown/raw retain them',async()=>{
 const f=fixture(),d=await create(f.env);assert.equal(d.sourceProvenance.status,'captured');assert.equal(d.sourceSnapshot.version,1);
 const pin=d.sourceSnapshot.sources[0];assert.equal(pin.sha256,sources.find(s=>s.id===source)!.sha256);assert.equal(Object.keys(pin.pageTextSha256).length,pin.pageCount);assert.equal(Object.keys(pin.imageSha256).length,pin.pageCount);
 completed(f,d.id);const before=f.db.row(d.id).payload;
 const detail=await(await handle(request(`investigations/${d.id}`),f.env)).json() as any;assert.deepEqual(detail.sourceSnapshot,d.sourceSnapshot);
 const out=await exported(f.env,d.id);assert.equal(out.schemaVersion,2);assert.deepEqual(out.sources,d.sourceSnapshot.sources);assert.equal(out.sourceProvenance.status,'captured');
 const md=await(await handle(request(`investigations/${d.id}/export?format=markdown`),f.env)).text();assert(md.includes(pin.sha256));assert(md.includes('Captured at creation'));
 const raw=(await(await handle(request(`investigations/${d.id}/export?format=raw`),f.env)).text()).trim().split('\n').map(x=>JSON.parse(x));assert.equal(raw[0].sourceProvenance.status,'captured');assert.deepEqual(raw[0].sources,d.sourceSnapshot.sources);assert.equal(raw.at(-1).complete,true);
 assert.equal(f.db.row(d.id).payload,before);assert.equal((await handle(request(scoped(d.id,'pages/19')),f.env)).status,200);
});

test('coherent future catalog revision cannot reattribute historical exports and blocks scoped inspection/follow-up',async()=>{
 const f=fixture(),d=await create(f.env);completed(f,d.id);const before=f.db.row(d.id).payload;
 await noNetwork(()=>catalogRevision(async()=>{
   const out=await exported(f.env,d.id);assert.deepEqual(out.sources,d.sourceSnapshot.sources);
   const md=await(await handle(request(`investigations/${d.id}/export?format=markdown`),f.env)).text();assert(md.includes(d.sourceSnapshot.sources[0].sha256));assert(!md.includes('https://example.invalid/corrected.pdf'));
   for(const suffix of ['pages/19','pages/19/image','search?q=cash'])assert.equal((await handle(request(scoped(d.id,suffix)),f.env)).status,422);
   assert.equal((await handle(request(`investigations/${d.id}/turns`,'POST',{question:'Recheck this reported figure.'}),f.env)).status,422);
   assert.equal(f.reads,0);assert.equal(f.db.row(d.id).payload,before);
   const created=await handle(request('investigations','POST',{question:'A new investigation on current evidence.',sourceIds:[source]},'owner-B'),f.env);assert.equal(created.status,201);const newer=await created.json() as any;assert.equal(newer.sourceSnapshot.sources[0].sha256,'f'.repeat(64));
 }));
});

test('queued resume rejects current catalog, extraction and missing-source drift before any provider request',async()=>{
 const f=fixture(),d=await create(f.env),before=f.db.row(d.id).payload;
 await noNetwork(async()=>{
  await catalogRevision(async()=>{assert.equal((await advance(f.env,d.id)).status,422);});
  const page=pages.find(p=>p.docId===source&&p.page===19)!,text=page.text;try{page.text='Synthetic corrupted prepared text';assert.equal((await advance(f.env,d.id)).status,422);assert.equal((await handle(request(scoped(d.id,'pages/19')),f.env)).status,422);}finally{page.text=text;}
  const index=sources.findIndex(s=>s.id===source),removed=sources.splice(index,1)[0];try{assert.equal((await advance(f.env,d.id)).status,422);assert.deepEqual((await exported(f.env,d.id)).sources,d.sourceSnapshot.sources);}finally{sources.splice(index,0,removed);}
 });
 assert.equal(f.db.row(d.id).payload,before);assert.equal(f.db.row(d.id).lease_token,null);assert.equal(f.db.db.prepare('SELECT COUNT(*) n FROM raw_exchanges').get()?.n,0);
});

test('legacy records stay readable/reviewable/exportable without invented historical source identity',async()=>{
 const f=fixture(),d=await create(f.env);const stored=completed(f,d.id);delete stored.sourceSnapshot;f.db.db.prepare('UPDATE investigations SET payload=? WHERE id=?').run(JSON.stringify(stored),d.id);const before=f.db.row(d.id).payload;
 await noNetwork(async()=>{
  const detail=await(await handle(request(`investigations/${d.id}`),f.env)).json() as any;assert.equal(detail.sourceProvenance.status,'legacy_unverified');assert.equal(detail.sourceSnapshot,undefined);
  const out=await exported(f.env,d.id);assert.deepEqual(out.sources,[]);assert.equal(out.sourceProvenance.status,'legacy_unverified');
  const md=await(await handle(request(`investigations/${d.id}/export?format=markdown`),f.env)).text();assert(md.includes('Legacy — not verified at creation'));assert(!md.includes(sources.find(s=>s.id===source)!.sha256));
  const raw=(await(await handle(request(`investigations/${d.id}/export?format=raw`),f.env)).text()).trim().split('\n').map(x=>JSON.parse(x));assert.equal(raw[0].sourceProvenance.status,'legacy_unverified');assert.deepEqual(raw[0].sources,[]);assert.equal(raw.at(-1).complete,true);
  assert.equal(f.db.row(d.id).payload,before);
  assert.equal((await handle(request(scoped(d.id,'pages/19')),f.env)).status,422);
  assert.equal((await handle(request(`investigations/${d.id}/turns`,'POST',{question:'Recheck this financial finding.'}),f.env)).status,422);
  const review=await handle(request(`investigations/${d.id}/reviews`,'PUT',{claimId:'fixture-claim',verdict:'needs_revision',note:'Historical evidence identity needs re-establishment.',expectedUpdatedAt:null}),f.env);assert.equal(review.status,200);assert(!('sourceSnapshot' in JSON.parse(f.db.row(d.id).payload)));
  // A legacy active record is blocked before replay/provider spend, but remains cancellable.
  const legacy=JSON.parse(f.db.row(d.id).payload);legacy.status='queued';legacy.turns[0].status='queued';f.db.db.prepare("UPDATE investigations SET payload=?,status='queued' WHERE id=?").run(JSON.stringify(legacy),d.id);
  assert.equal((await advance(f.env,d.id)).status,422);assert.equal((await handle(request(`investigations/${d.id}/cancel`,'POST'),f.env)).status,200);
 });
});

test('scoped inspection authenticates owner and selected sources; standalone catalog stays explicitly current',async()=>{
 const f=fixture(),d=await create(f.env);
 assert.equal((await handle(request(scoped(d.id,'pages/19'),'GET',undefined,'owner-B'),f.env)).status,404);
 assert.equal((await handle(request(`sources/icici_fy25_presentation/pages/1?investigationId=${d.id}`),f.env)).status,404);
 const standalone=await(await handle(request(`sources/${source}/pages/19`),f.env)).json() as any;assert.equal(standalone.sourceProvenance.status,'current_catalog');
});

test('matching source permits mocked advance; corrupted image bytes are rejected before provider hydration',async()=>{
 const f=fixture(),d=await create(f.env);let calls=0;await fake(async()=>{calls++;return readReply();},async()=>{assert.equal((await advance(f.env,d.id)).status,200);});assert.equal(calls,1);
 // Simulate an already inspected image in a persisted conversation. Hydration must validate it before another request.
 const state=JSON.parse(f.db.row(d.id).engine_state);state.messages.push({role:'user',content:[{type:'page_image',docId:source,page:19}]});f.db.db.prepare('UPDATE investigations SET engine_state=? WHERE id=?').run(JSON.stringify(state),d.id);
 await noNetwork(async()=>{const r=await advance(f.env,d.id);assert.equal(r.status,200);const current=await r.json() as any;assert.equal(current.status,'error');assert.match(current.error,/Original source image could not be loaded/);});
 assert.equal(f.reads,1);assert.equal(f.db.db.prepare('SELECT COUNT(*) n FROM raw_exchanges').get()?.n,1);
});

test('scoped original image verifies exact bytes; matching image passes and later byte corruption fails',async()=>{
 const f=fixture();const proof=proofs.find(s=>s.id===source)!,hashes=proof.imageSha256 as Record<string,string>,previous=hashes['19'];
 // A synthetic image fixture has a matching captured manifest, never a real issuer content claim.
 hashes['19']=await sourceDigest(new Uint8Array([1,2,3]));try{
  const d=await create(f.env);let result=await handle(request(scoped(d.id,'pages/19/image')),f.env);assert.equal(result.status,200);assert.equal(result.headers.get('cache-control'),'private, no-store');assert.deepEqual(new Uint8Array(await result.arrayBuffer()),new Uint8Array([1,2,3]));
  f.env.ASSETS={fetch:async()=>new Response(new Uint8Array([9,9,9]))} as any;result=await handle(request(scoped(d.id,'pages/19/image')),f.env);assert.equal(result.status,422);
 }finally{hashes['19']=previous;}
});
