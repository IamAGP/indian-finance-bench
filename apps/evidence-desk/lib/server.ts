import sources from '../data/sources.json';
import pages from '../data/pages.json';
import { createInvestigationState, MAX_HISTORY_CHARS, MAX_HISTORY_TURNS, stepInvestigation } from './agent';
import type { Calculation, InvestigationHistory, InvestigationState, RawProviderExchange } from './agent-types';
import { exportRawTrace } from './raw-export';
import { ArchiveIntegrityError, decodeArchiveBytes, MAX_ARCHIVE_BYTES } from './archive-integrity';
import { renderInvestigationMarkdown } from './report-export';
import { REVIEW_ISSUES } from './review-queue';
import { captureSources, capturedSources, requireMatchingSources, sourceStatus, SourceVersionError, verifySourceImage } from './source-provenance';
import type { DeskEnv, StoredRow, Investigation, DeskTurn } from './server-types';

class ApiError extends Error { constructor(public status:number, message:string){super(message);} }
const now=()=>new Date().toISOString();
const active=(s:string)=>s==='queued'||s==='running';
const json=(v:unknown,status=200)=>Response.json(v,{status,headers:{'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'}});
function owner(req:Request){const id=req.headers.get('oai-authenticated-user-id');if(!id)throw new ApiError(401,'Sign in to open your private investigations.');return id;}
function mutation(req:Request){const u=new URL(req.url),origin=req.headers.get('origin');if(origin!==u.origin||req.headers.get('sec-fetch-site')==='cross-site')throw new ApiError(403,'A same-origin request is required.');}
async function body(req:Request,maxBytes=16000){
 if(Number(req.headers.get('content-length')||0)>maxBytes)throw new ApiError(413,'Request too large.');
 const reader=req.body?.getReader(),chunks:Uint8Array[]=[];let total=0;
 if(reader)while(true){const part=await reader.read();if(part.done)break;total+=part.value.byteLength;if(total>maxBytes){await reader.cancel();throw new ApiError(413,'Request too large.');}chunks.push(part.value);}
 const bytes=new Uint8Array(total);let offset=0;for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.byteLength;}
 try{const text=new TextDecoder('utf-8',{fatal:true}).decode(bytes),parsed=JSON.parse(text);if(!parsed||typeof parsed!=='object'||Array.isArray(parsed))throw new Error();return parsed;}catch{throw new ApiError(400,'Expected a JSON object.');}
}
function question(v:unknown){if(typeof v!=='string'||v.trim().length<8||v.length>4000)throw new ApiError(400,'Use a question between 8 and 4,000 characters.');return v.trim();}
function selected(v:unknown){if(!Array.isArray(v)||!v.length||v.length>3||v.some(x=>typeof x!=='string'||!sources.some(s=>s.id===x)))throw new ApiError(400,'Select one to three available filings.');return [...new Set(v)] as string[];}
function enabled(env:DeskEnv){return env.DESK_LIVE_ENABLED==='true'&&!!env.TINKER_API_KEY;}
function requireEnabled(env:DeskEnv){if(!enabled(env))throw new ApiError(503,'Live investigations are temporarily unavailable. Saved evidence remains accessible.');}
async function row(env:DeskEnv,id:string,user:string){const r=await env.DB.prepare('SELECT * FROM investigations WHERE id=? AND owner_id=?').bind(id,user).first<StoredRow>();if(!r)throw new ApiError(404,'Investigation not found.');return r;}
function parse(r:StoredRow):Investigation{return JSON.parse(r.payload);}
function publicRecord(r:StoredRow){const d=parse(r);return {...d,sourceProvenance:sourceStatus(d),revision:r.version,turns:d.turns.map(({rawArchiveKeys,...t})=>({...t,rawResponseCount:rawArchiveKeys.length}))};}
function newTurn(q:string):DeskTurn{return {id:crypto.randomUUID(),question:q,status:'queued',summary:'',claims:[],calculations:[],events:[],startedAt:now(),rawArchiveKeys:[]};}
function historyExcerpt(text:string, maxChars:number):string {
  // The history cap applies to serialized JSON. Control characters can expand sixfold.
  if (JSON.stringify(text).length <= maxChars) return text;
  let remaining = maxChars - 3, prefix = '';
  for (const character of text) {
    remaining -= JSON.stringify(character).length - 2;
    if (remaining < 0) break;
    prefix += character;
  }
  return prefix + '…';
}

function followUpHistory(investigation:Investigation):InvestigationHistory[] {
  const turns = investigation.turns.slice(-MAX_HISTORY_TURNS);
  const history:Required<InvestigationHistory>[] = turns.map(turn => ({
    turnId: turn.id, status: turn.status, question: historyExcerpt(turn.question, 2000), summary: historyExcerpt(turn.summary, 3000),
    claimCount: turn.claims.length, calculationCount: turn.calculations.length, claims: [], calculations: []
  }));
  let remaining = MAX_HISTORY_CHARS - JSON.stringify(history).length;
  function append<T>(list:T[], item:T):boolean {
    const size = JSON.stringify(item).length + (list.length ? 1 : 0);
    if (size > remaining) return false;
    list.push(item);
    remaining -= size;
    return true;
  }
  const reviews = new Map(investigation.reviews.map(review => [review.claimId, review]));
  for (let i = turns.length - 1; i >= 0; i--) {
    const turn = turns[i], entry = history[i];
    const calculations: Calculation[] = turn.calculations;
    const byId = new Map(calculations.map(calc => [calc.id, calc]));
    const included = new Set<string>();
    const includeCalculation = (id:string) => {
      const calc = byId.get(id);
      if (!calc || included.has(id)) return;
      const item = {id, expression:calc.expression, result:calc.result, explanation:historyExcerpt(calc.explanation ?? '', 600),
        citations:(calc.citations ?? []).map(({docId,page}) => ({docId,page}))};
      if (append(entry.calculations, item)) included.add(id);
    };
    // Reviewed findings and their arithmetic get first use of the remaining space.
    const priority = turn.claims.map((claim,index) => ({claim,position:index+1}))
      .sort((a,b) => Number(reviews.has(b.claim.id)) - Number(reviews.has(a.claim.id)));
    for (const {claim,position} of priority) {
      const review = reviews.get(claim.id);
      const item = {id:claim.id, position, text:historyExcerpt(claim.text, 1200), status:claim.status,
        citations:claim.citations.map(({docId,page}) => ({docId,page})), calculationIds:claim.calculationIds,
        ...(review ? {review:{verdict:review.verdict, note:historyExcerpt(review.note, 1200),
          ...(review.issueTypes ? {issueTypes:review.issueTypes} : {}),
          ...(review.correction !== undefined ? {correction:historyExcerpt(review.correction, 1200)} : {})}} : {})};
      if (append(entry.claims, item)) claim.calculationIds.forEach(includeCalculation);
    }
    calculations.forEach(calc => includeCalculation(calc.id));
    // Preserve visible finding order for references such as “the second finding.”
    entry.claims.sort((a,b) => a.position! - b.position!);
  }
  return history;
}
function eventView(e:any){
 let truncated=false;const trim=(v:any,depth=0):any=>{if(depth>8){truncated=true;return '[Nested data omitted from display; see raw export]';}if(typeof v==='string'&&v.length>2000){truncated=true;return v.slice(0,2000)+'…';}if(Array.isArray(v))return v.map(x=>trim(x,depth+1));if(v&&typeof v==='object')return Object.fromEntries(Object.entries(v).map(([k,x])=>[k,trim(x,depth+1)]));return v;};
 let result=trim(e);if(JSON.stringify(result).length>8000){truncated=true;result={...e,input:{preview:JSON.stringify(e.input??null).slice(0,2000)},output:{preview:JSON.stringify(e.output??null).slice(0,2000)}};}
 return {...result,...(truncated?{truncated:true,displayNote:'Display abbreviated. Exact tool inputs/outputs remain in the private raw trace export.'}:{})};
}
async function save(env:DeskEnv,r:StoredRow,d:Investigation,state:InvestigationState|null,lease?:string){
 d.updatedAt=now();
 const payload=JSON.stringify(d),engine=state?JSON.stringify(state):null;if(new TextEncoder().encode(payload).length>1500000||(engine&&new TextEncoder().encode(engine).length>1500000))throw new ApiError(413,'This investigation has reached its saved-record limit. Exact provider work is preserved in raw export. Export and start a new investigation.');
 const result=await env.DB.prepare("UPDATE investigations SET payload=?,engine_state=?,status=?,updated_at=?,version=version+1,lease_token=NULL,lease_until=0,cancel_requested=CASE WHEN ?='queued' THEN 0 ELSE cancel_requested END WHERE id=? AND owner_id=? AND version=?"+(lease?' AND lease_token=?':''))
 .bind(payload,engine,d.status,d.updatedAt,d.status,r.id,r.owner_id,r.version,...(lease?[lease]:[])).run();
 if(!result.meta.changes)throw new ApiError(409,'This investigation changed in another request. Refresh to continue.');
}
async function asset(env:DeskEnv,req:Request,path:string){if(!env.ASSETS)throw new ApiError(503,'Source image storage is unavailable.');const u=new URL(path,req.url);const response=await env.ASSETS.fetch(new Request(u));if(!response.ok)throw new ApiError(503,'The source page could not be loaded.');return response;}
function pageFor(id:string,n:string){const p=pages.find(x=>x.docId===id&&String(x.page)===n);if(!p)throw new ApiError(404,'Source page not found.');return p;}
interface RawRow {id:string;owner_id:string;investigation_id:string;turn_id:string;provider_turn:number;archive_key:string;status:string;byte_count:number;created_at:string;revision:number}
async function rawRows(env:DeskEnv,id:string,user:string){return (await env.DB.prepare('SELECT * FROM raw_exchanges WHERE investigation_id=? AND owner_id=? ORDER BY turn_id,provider_turn').bind(id,user).all<RawRow>()).results;}
/** The durable ledger is written before network I/O. Chunking avoids D1's per-value size limit. */
async function recordRaw(env:DeskEnv,raw:RawProviderExchange,record:RawRow){
 const text=JSON.stringify(raw),digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text)))).map(b=>b.toString(16).padStart(2,'0')).join(''),archiveKey=record.archive_key.replace(/\.json$/,`-${digest}.json`),chunks:string[]=[];
 for(let start=0;start<text.length;){
   let end=Math.min(start+64000,text.length);
   // D1 encodes each TEXT value separately. Keep both UTF-16 halves in one chunk.
   const last=text.charCodeAt(end-1),next=text.charCodeAt(end);
   if(last>=0xd800&&last<=0xdbff&&next>=0xdc00&&next<=0xdfff)end--;
   chunks.push(text.slice(start,end));
   start=end;
 }
 const statements=[env.DB.prepare('INSERT INTO raw_exchanges (id,owner_id,investigation_id,turn_id,provider_turn,archive_key,status,byte_count,created_at) VALUES (?,?,?,?,?,?,?, ?,?) ON CONFLICT(id) DO UPDATE SET status=excluded.status,byte_count=excluded.byte_count,archive_key=excluded.archive_key,revision=raw_exchanges.revision+1').bind(record.id,record.owner_id,record.investigation_id,record.turn_id,raw.turn,archiveKey,'pending',new TextEncoder().encode(text).length,record.created_at),env.DB.prepare('DELETE FROM raw_exchange_chunks WHERE exchange_id=?').bind(record.id),...chunks.map((chunk,i)=>env.DB.prepare('INSERT INTO raw_exchange_chunks (exchange_id,chunk_index,content) VALUES (?,?,?)').bind(record.id,i,chunk))];
 await env.DB.batch(statements);
}
async function rawText(env:DeskEnv,record:RawRow){
 try {
  const chunks=await env.DB.prepare('SELECT content FROM raw_exchange_chunks WHERE exchange_id=? ORDER BY chunk_index').bind(record.id).all<{content:string}>();
  if(chunks.results.length)return await decodeArchiveBytes(new TextEncoder().encode(chunks.results.map(x=>x.content).join('')).buffer,record.archive_key);
  const object=await env.BUCKET.get(record.archive_key);if(!object)throw new ApiError(503,'A saved provider exchange is temporarily unavailable. No new model call was made.');
  if(object.size>MAX_ARCHIVE_BYTES)throw new ArchiveIntegrityError('too_large');
  return await decodeArchiveBytes(await object.arrayBuffer(),record.archive_key);
 }catch(error){
  if(error instanceof ArchiveIntegrityError){
   console.error(JSON.stringify({event:'raw_integrity_failure',id:record.investigation_id,exchange:record.id,reason:error.reason}));
   throw new ApiError(503,'A saved provider exchange failed integrity verification. Its bytes were preserved; no new model call was made.');
  }
  throw error;
 }
}
async function archivePending(env:DeskEnv,id:string,user:string){
 for(const record of await rawRows(env,id,user))if(record.status==='pending'){
  try{const text=await rawText(env,record);await env.BUCKET.put(record.archive_key,text,{httpMetadata:{contentType:'application/json'}});
   // Keep the durable chunks until object storage acknowledges the complete write.
   await env.DB.batch([env.DB.prepare("UPDATE raw_exchanges SET status='archived' WHERE id=? AND status='pending' AND revision=?").bind(record.id,record.revision),env.DB.prepare("DELETE FROM raw_exchange_chunks WHERE exchange_id=? AND EXISTS(SELECT 1 FROM raw_exchanges WHERE id=? AND revision=? AND status='archived')").bind(record.id,record.id,record.revision)]);
  }catch{console.error(JSON.stringify({event:'raw_archive_pending',id,exchange:record.id}));}
 }
}
function applyStep(d:Investigation,state:InvestigationState,turnId:string,records:RawRow[],cancelled:boolean){
 const t=d.turns.find(turn=>turn.id===turnId);if(!t)throw new ApiError(409,'The investigation turn changed. Its raw exchange was preserved.');
 if(cancelled)state.status='cancelled';
 t.rawArchiveKeys=records.filter(x=>x.turn_id===turnId).map(x=>x.archive_key);
 t.status=state.status;t.summary=state.summary;t.error=state.error;t.usage=state.usage;
 t.claims=state.claims.map(c=>({...c,id:`${t.id}:${c.id}`,calculationIds:c.calculationIds.map(id=>`${t.id}:${id}`)}));
 t.calculations=state.calculations.map(c=>({...c,id:`${t.id}:${c.id}`}));t.events=state.events.map(eventView);
 if(!active(state.status))t.completedAt=now();d.status=state.status;d.error=state.error;
}
async function advance(req:Request,env:DeskEnv,r:StoredRow){
 requireEnabled(env);if(!active(r.status)){await archivePending(env,r.id,r.owner_id);return publicRecord(r);}
 await requireMatchingSources(parse(r));
 const token=crypto.randomUUID(),until=Date.now()+120000;
 const lock=await env.DB.prepare('UPDATE investigations SET lease_token=?,lease_until=? WHERE id=? AND owner_id=? AND version=? AND (lease_token IS NULL OR lease_until<?) AND status IN (\'queued\',\'running\')').bind(token,until,r.id,r.owner_id,r.version,Date.now()).run();
 if(!lock.meta.changes)throw new ApiError(409,'An investigation step is already running.');
 const initial=parse(r),turnId=initial.turns[initial.turns.length-1].id;let state:InvestigationState=JSON.parse(r.engine_state!);
 try{
   const existing=(await rawRows(env,r.id,r.owner_id)).find(x=>x.turn_id===turnId&&x.provider_turn===state.turns+1);
   let replay:RawProviderExchange|undefined;
   if(existing){replay=JSON.parse(await rawText(env,existing));if(!replay!.response&&!replay!.error)throw new ApiError(422,'An earlier provider request has an unconfirmed outcome. Its request is preserved; cancel and start a follow-up rather than silently repeating it.');}
   const archive:RawRow=existing??{id:crypto.randomUUID(),owner_id:r.owner_id,investigation_id:r.id,turn_id:turnId,provider_turn:state.turns+1,archive_key:`runs/${r.owner_id}/${r.id}/${turnId}/${state.turns+1}-${token}.json`,status:'pending',byte_count:0,created_at:now(),revision:0};
   state=await stepInvestigation(state,{pages:pages.filter(p=>initial.sourceIds.includes(p.docId)),provider:{kind:'tinker',apiKey:env.TINKER_API_KEY!,...(replay?{fetch:async()=>{if(!replay!.response)throw new Error('Previously recorded provider failure.');return new Response(typeof replay!.response==='string'?replay!.response:JSON.stringify(replay!.response),{status:replay!.httpStatus??200});}}:{})},
    ...(replay?{}:{onRawExchange:async raw=>recordRaw(env,raw,archive)}),resolveImage:async p=>{
     const meta=pageFor(p.docId,String(p.page));const response=await asset(env,req,meta.imagePath);const bytes=new Uint8Array(await response.arrayBuffer());await verifySourceImage(initial,p.docId,p.page,bytes);if(bytes.length>2*1024*1024)throw new Error('Source image exceeds the provider image limit.');let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));return 'data:image/webp;base64,'+btoa(binary);
   }});
   // A callback error keeps the final exchange in state; retry durable storage before discarding it.
   if(!replay)for(const raw of state.rawResponses)await recordRaw(env,raw,archive);
   state.rawResponses=[];
   const records=await rawRows(env,r.id,r.owner_id);
   let saved=false;
   for(let attempt=0;attempt<6;attempt++){
    const latest=await row(env,r.id,r.owner_id);if(latest.lease_token!==token)throw new ApiError(409,'The step lease changed. Its provider exchange is preserved for recovery.');
    const d=parse(latest);applyStep(d,state,turnId,records,!!latest.cancel_requested||latest.status==='cancelled');
    try{await save(env,latest,d,state,token);saved=true;break;}catch(e){if(!(e instanceof ApiError&&e.status===409))throw e;}
   }
   if(!saved)throw new ApiError(409,'Reviews changed repeatedly. Provider work is preserved; refresh and retry without another model request.');
   await archivePending(env,r.id,r.owner_id);
   console.info(JSON.stringify({event:'investigation_step',id:r.id,step:state.turns,status:state.status,toolCalls:state.toolCalls,replayed:!!replay}));
   return publicRecord(await row(env,r.id,r.owner_id));
 }catch(e){
   console.error(JSON.stringify({event:'investigation_step_failure',id:r.id,error:e instanceof ApiError?e.message:'Provider, storage or execution failure'}));
   await env.DB.prepare('UPDATE investigations SET lease_token=NULL,lease_until=0 WHERE id=? AND lease_token=?').bind(r.id,token).run();
   throw e;
 }
}

export async function handle(req:Request,env:DeskEnv):Promise<Response>{try{
 const user=owner(req);const path=new URL(req.url).pathname.split('/').filter(Boolean).slice(1);const method=req.method;
 if(method!=='GET')mutation(req);
 if(path[0]==='bootstrap'&&method==='GET'){
   // The saved-list view must not load every full investigation and private engine state.
   // Detail is fetched separately when a user opens a record.
   const found=await env.DB.prepare("SELECT id,status,version,created_at,updated_at,json_extract(payload,'$.title') AS title,json_extract(payload,'$.sourceIds') AS source_ids,json_array_length(payload,'$.turns') AS turn_count,json_array_length(payload,'$.reviews') AS review_count FROM investigations WHERE owner_id=? ORDER BY updated_at DESC LIMIT 100").bind(user).all<{id:string;status:string;version:number;created_at:string;updated_at:string;title:string;source_ids:string;turn_count:number;review_count:number}>();
   const summaries=found.results.map(r=>({id:r.id,title:r.title,status:r.status,revision:r.version,sourceIds:JSON.parse(r.source_ids),createdAt:r.created_at,updatedAt:r.updated_at,turnCount:r.turn_count,reviewCount:r.review_count,summaryOnly:true}));
   return json({sources,investigations:summaries,capabilities:{canInvestigate:enabled(env),provider:'Tinker',model:'Inkling 2 Mini · free 64K',reason:enabled(env)?undefined:'Live investigations are temporarily unavailable.',inputMode:'Text search and original page images',maxSources:3}});
 }
 if(path[0]==='review-queue'&&path.length===1&&method==='GET'){
   const params=new URL(req.url).searchParams,filter=params.get('filter')??'unreviewed';
   const predicates:Record<string,string>={all:'1=1',unreviewed:'review IS NULL',needs_revision:"json_extract(review,'$.verdict')='needs_revision'",unsupported:"json_extract(review,'$.verdict')='unsupported'",evidence_flags:"COALESCE(json_array_length(claim,'$.citations'),0)=0 OR json_extract(claim,'$.status') IN ('unsupported','conflicting')"};
   if(!Object.hasOwn(predicates,filter))throw new ApiError(400,'Choose a valid review filter.');
   const rawOffset=params.get('offset')??'0';if(!/^\d{1,6}$/.test(rawOffset))throw new ApiError(400,'Invalid review queue offset.');const offset=Number(rawOffset),limit=25;
   // Project findings only. Never retrieve engine state, raw provider records or another owner's data.
   const cte=`WITH findings AS (SELECT i.id AS investigation_id,json_extract(i.payload,'$.title') AS title,i.updated_at,i.created_at,i.status,i.version,json_extract(i.payload,'$.sourceIds') AS source_ids,json_extract(t.value,'$.id') AS turn_id,json_extract(t.value,'$.question') AS question,c.value AS claim,(SELECT r.value FROM json_each(i.payload,'$.reviews') r WHERE json_extract(r.value,'$.claimId')=json_extract(c.value,'$.id') LIMIT 1) AS review,CAST(t.key AS INTEGER) AS turn_index,CAST(c.key AS INTEGER) AS claim_index FROM investigations i,json_each(i.payload,'$.turns') t,json_each(t.value,'$.claims') c WHERE i.owner_id=?)`;
   const condition=predicates[filter];
   const count=await env.DB.prepare(`${cte} SELECT COUNT(*) AS total FROM findings WHERE ${condition}`).bind(user).first<{total:number}>();
   const found=await env.DB.prepare(`${cte} SELECT * FROM findings WHERE ${condition} ORDER BY updated_at DESC,investigation_id,turn_index,claim_index LIMIT ? OFFSET ?`).bind(user,limit,offset).all<{investigation_id:string;title:string;updated_at:string;created_at:string;status:string;version:number;source_ids:string;turn_id:string;question:string;claim:string;review:string|null}>();
   const items=found.results.map(r=>({investigationId:r.investigation_id,investigationTitle:r.title,investigation:{id:r.investigation_id,title:r.title,status:r.status,revision:r.version,sourceIds:JSON.parse(r.source_ids),createdAt:r.created_at,updatedAt:r.updated_at,summaryOnly:true},updatedAt:r.updated_at,turnId:r.turn_id,question:r.question,claim:JSON.parse(r.claim),review:r.review?JSON.parse(r.review):undefined}));
   return json({items,total:count?.total??0,offset,limit,filter});
 }
 let inspection:Investigation|undefined;
 if(path[0]==='sources'){
   const investigationId=new URL(req.url).searchParams.get('investigationId');
   if(investigationId){inspection=parse(await row(env,investigationId,user));if(!inspection.sourceIds.includes(path[1]))throw new ApiError(404,'Source is not selected in this investigation.');await requireMatchingSources(inspection);}
 }
 if(path[0]==='sources'&&path[2]==='search'&&path.length===3&&method==='GET'){
   if(!sources.some(source=>source.id===path[1]))throw new ApiError(404,'Source not found.');
   const query=(new URL(req.url).searchParams.get('q')??'').trim();
   if(query.length<2||query.length>200)throw new ApiError(400,'Search with between 2 and 200 characters.');
   const terms=[...new Set(query.toLocaleLowerCase().split(/\s+/))];
   const matches=pages.filter(page=>page.docId===path[1]).flatMap(page=>{
     const text=page.text.toLocaleLowerCase();let matchCount=0,first=Infinity;
     for(const term of terms){let offset=0,count=0,index:number;while((index=text.indexOf(term,offset))!==-1){count++;first=Math.min(first,index);offset=index+term.length;}if(!count)return [];matchCount+=count;}
     return [{page:page.page,matchCount,snippet:page.text.slice(Math.max(0,first-100),first+500)}];
   }).sort((a,b)=>b.matchCount-a.matchCount||a.page-b.page);
   return json({query,matches:matches.slice(0,20),totalMatches:matches.length});
 }
 if(path[0]==='sources'&&path[2]==='pages'&&method==='GET'){
   const p=pageFor(path[1],path[3]);
   if(path[4]==='image'){const a=await asset(env,req,p.imagePath);const bytes=new Uint8Array(await a.arrayBuffer());if(inspection)await verifySourceImage(inspection,p.docId,p.page,bytes);return new Response(bytes,{headers:{'Content-Type':'image/webp','Cache-Control':inspection?'private, no-store':'private, max-age=3600','X-Content-Type-Options':'nosniff'}});}
   return json({...p,imagePath:undefined,sourceProvenance:inspection?sourceStatus(inspection):{status:'current_catalog',message:'Current prepared source; not proof of a historical investigation source.'},imageUrl:`/api/sources/${p.docId}/pages/${p.page}/image${inspection?'?investigationId='+encodeURIComponent(inspection.id):''}`});
 }
 if(path[0]!=='investigations')throw new ApiError(404,'Not found.');
 if(path.length===1&&method==='POST'){
   requireEnabled(env);const b=await body(req),q=question(b.question),ids=selected(b.sourceIds);
   const count=await env.DB.prepare('SELECT COUNT(*) AS n FROM investigations WHERE owner_id=?').bind(user).first<{n:number}>();if((count?.n||0)>=100)throw new ApiError(429,'This workspace has reached its 100-investigation limit. Export your investigations before requesting more capacity.');
   const time=now(),d:Investigation={id:crypto.randomUUID(),title:q.slice(0,90),question:q,sourceIds:ids,sourceSnapshot:await captureSources(ids,time),status:'queued',createdAt:time,updatedAt:time,turns:[newTurn(q)],reviews:[]};
   try{await env.DB.prepare('INSERT INTO investigations (id,owner_id,status,payload,engine_state,created_at,updated_at) VALUES (?,?,?,?,?,?,?)').bind(d.id,user,d.status,JSON.stringify(d),JSON.stringify(createInvestigationState({question:q,sourceIds:ids})),time,time).run();}catch(e){if(String(e).includes('UNIQUE'))throw new ApiError(409,'Finish or cancel your active investigation before starting another.');throw e;}
   return json(publicRecord(await row(env,d.id,user)),201);
 }
 const r=await row(env,path[1],user);const d=parse(r);
 if(path.length===2&&method==='GET')return json(publicRecord(r));
 if(path[2]==='advance'&&method==='POST')return json(await advance(req,env,r));
 if(path[2]==='cancel'&&method==='POST'){
   for(let attempt=0;attempt<6;attempt++){
    const latest=attempt?await row(env,r.id,user):r;if(!active(latest.status))return json(publicRecord(latest));
    const current=parse(latest);current.status='cancelled';const t=current.turns[current.turns.length-1];t.status='cancelled';t.completedAt=now();current.updatedAt=now();
    const result=await env.DB.prepare("UPDATE investigations SET status='cancelled',payload=?,cancel_requested=1,version=version+1,updated_at=? WHERE id=? AND owner_id=? AND version=?").bind(JSON.stringify(current),current.updatedAt,r.id,user,latest.version).run();
    if(result.meta.changes)return json(publicRecord(await row(env,r.id,user)));
   }
   throw new ApiError(409,'The investigation changed repeatedly. Please retry cancellation.');
 }
 if(path[2]==='turns'&&method==='POST'){
   requireEnabled(env);if(active(r.status)||r.lease_until>Date.now())throw new ApiError(409,'Wait for the current step to finish or expire before continuing.');if(d.turns.length>=10)throw new ApiError(429,'An investigation supports up to ten questions. Start another investigation.');
   await requireMatchingSources(d);const q=question((await body(req)).question);const history=followUpHistory(d);d.turns.push(newTurn(q));d.status='queued';d.error=undefined;
   try{await save(env,r,d,createInvestigationState({question:q,sourceIds:d.sourceIds,history}));}catch(e){if(String(e).includes('UNIQUE'))throw new ApiError(409,'Another investigation is already running.');throw e;}
   return json(publicRecord(await row(env,r.id,user)));
 }
 if(path[2]==='reviews'&&method==='PUT'){
   // Two 4,000-character Unicode/JSON-escaped text fields can exceed the normal mutation wire limit.
   const b=await body(req,64000),claims=d.turns.flatMap(t=>t.claims).filter(c=>c.id===b.claimId);
   if(claims.length!==1||!['supported','needs_revision','unsupported'].includes(b.verdict)||typeof b.note!=='string'||b.note.length>4000)throw new ApiError(400,'Choose one uniquely identified claim, a review verdict, and a note of at most 4,000 characters.');
   if(Object.hasOwn(b,'issueTypes')&&(!Array.isArray(b.issueTypes)||b.issueTypes.length>Object.keys(REVIEW_ISSUES).length||b.issueTypes.some((x:unknown)=>typeof x!=='string'||!Object.hasOwn(REVIEW_ISSUES,x))||new Set(b.issueTypes).size!==b.issueTypes.length))throw new ApiError(400,'Choose valid, distinct review issue categories.');
   if(Object.hasOwn(b,'correction')&&(typeof b.correction!=='string'||b.correction.length>4000))throw new ApiError(400,'Use a suggested correction of at most 4,000 characters.');
   const previous=d.reviews.find(x=>x.claimId===b.claimId);
   if(Object.hasOwn(b,'expectedUpdatedAt')&&b.expectedUpdatedAt!==null&&typeof b.expectedUpdatedAt!=='string')throw new ApiError(400,'Invalid saved review revision.');
   if((previous&&(!Object.hasOwn(b,'expectedUpdatedAt')||b.expectedUpdatedAt!==(previous.updatedAt??null)))||(!previous&&b.expectedUpdatedAt!=null))throw new ApiError(409,'This finding has a newer saved review. Reload it before saving; keep your draft to reconcile the changes.');
   // Legacy clients may omit the new optional fields, but cannot overwrite a review without its revision.
   // Advance the token even when two saves occur in the same millisecond.
   const previousTime=previous ? Date.parse(previous.updatedAt) : NaN;
   const updatedAt=new Date(Math.max(Date.now(),Number.isFinite(previousTime)?previousTime+1:0)).toISOString();
   const review={claimId:b.claimId,verdict:b.verdict,note:b.note,updatedAt,
    ...(Object.hasOwn(b,'issueTypes')?{issueTypes:b.issueTypes}:previous?.issueTypes?{issueTypes:previous.issueTypes}:{}),
    ...(Object.hasOwn(b,'correction')?{correction:b.correction}:previous?.correction!==undefined?{correction:previous.correction}:{})};
   d.reviews=d.reviews.filter(x=>x.claimId!==b.claimId);d.reviews.push(review);d.updatedAt=now();
   const result=await env.DB.prepare('UPDATE investigations SET payload=?,updated_at=?,version=version+1 WHERE id=? AND owner_id=? AND version=?').bind(JSON.stringify(d),d.updatedAt,r.id,user,r.version).run();if(!result.meta.changes)throw new ApiError(409,'The investigation changed; retry saving your review.');return json(publicRecord(await row(env,r.id,user)));
 }
 if(path[2]==='export'&&method==='GET'){
   const format=new URL(req.url).searchParams.get('format');const record=publicRecord(r);
   if(format==='raw'){await archivePending(env,r.id,user);const archives=(await rawRows(env,r.id,user)).map(x=>({turnId:x.turn_id,turn:x.provider_turn,key:x.archive_key,status:x.status}));return exportRawTrace({investigation:d,ownerId:user,bucket:env.BUCKET,archives});}
   if(format==='markdown'){const text=renderInvestigationMarkdown(d,capturedSources(d),now());return new Response(text,{headers:{'Content-Type':'text/markdown; charset=utf-8','Content-Disposition':`attachment; filename="investigation-${d.id}.md"`,'Cache-Control':'private, no-store'}});}
   return new Response(JSON.stringify({schemaVersion:2,exportedAt:now(),sourceProvenance:sourceStatus(d),sources:capturedSources(d),investigation:record},null,2),{headers:{'Content-Type':'application/json','Content-Disposition':`attachment; filename="investigation-${d.id}.json"`,'Cache-Control':'private, no-store'}});
 }
 throw new ApiError(404,'Not found.');
 }catch(e){if(e instanceof SourceVersionError)return json({error:e.message},422);if(e instanceof ApiError)return json({error:e.message},e.status);console.error(JSON.stringify({event:'api_failure',path:new URL(req.url).pathname,error:'Unexpected execution failure'}));return json({error:'The request could not be completed. Your saved investigations are preserved. Please retry.'},500);}}
