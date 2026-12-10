/** Offline freeze, then one exact-free request per case. Labels are never read by this runner. */
import {readFile,writeFile,mkdir,access} from 'node:fs/promises';
import {resolve,dirname,join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {buildJudgeRequest,JUDGE_ENDPOINT,JUDGE_FREE_MODEL,JUDGE_PROTOCOL_VERSION,parseJudgeResponse,refKey,sha256} from '../lib/semantic-judge';
const app=resolve(dirname(fileURLToPath(import.meta.url)),'..');
const args=process.argv.slice(2);
const option=(name:string)=>{const i=args.indexOf(name);return i<0?undefined:args[i+1];};
const controlsPath=option('--controls'),outPath=option('--out'),mode=option('--mode');
if(!controlsPath||!outPath||!['freeze','execute'].includes(mode??''))throw new Error('Use --controls FILE --out DIR --mode freeze|execute. Never supply an answer key.');
const out=resolve(outPath);
const json=async(path:string)=>JSON.parse(await readFile(path,'utf8'));
async function put(path:string,value:unknown,exclusive=false){await writeFile(path,JSON.stringify(value,null,2)+'\n',{mode:0o600,flag:exclusive?'wx':'w'});}
const controlsBytes=await readFile(resolve(controlsPath));
const cases=controlsBytes.toString('utf8').trim().split('\n').map(line=>JSON.parse(line));
if(cases.length<1||cases.length>60||new Set(cases.map(c=>c.caseId)).size!==cases.length||cases.some(c=>!/^J[0-9]{5}$/.test(c.caseId)||!['development','heldout'].includes(c.partition)))throw new Error('Invalid bounded control manifest.');
// Keep source order within each partition; complete development before the sealed held-out portion.
cases.sort((a,b)=>Number(a.partition==='heldout')-Number(b.partition==='heldout'));
const enginePath=resolve(app,'lib/semantic-judge.ts');
const files=['data/sources.json','data/pages.json','data/source-lock.json','data/source-integrity.json'];
const fileHashes=Object.fromEntries(await Promise.all(files.map(async p=>[p,await sha256(await readFile(join(app,p)))])));
const configuration={protocolVersion:JUDGE_PROTOCOL_VERSION,model:JUDGE_FREE_MODEL,reasoningEffort:'high',temperature:1,maxTokens:12000,requestTimeoutMs:120000,maxRequests:cases.length,ordering:'development_then_heldout',noRetries:true,noPaidFallback:true,controlsSha256:await sha256(controlsBytes),engineSha256:await sha256(await readFile(enginePath)),runnerSha256:await sha256(await readFile(fileURLToPath(import.meta.url))),fileHashes};
const sources=await json(join(app,'data/sources.json')),pages=await json(join(app,'data/pages.json')),locks=(await json(join(app,'data/source-lock.json'))).sources,integrity=await json(join(app,'data/source-integrity.json'));

if(mode==='freeze'){
 await mkdir(out,{recursive:true});
 try{await access(join(out,'freeze.json'));throw new Error('Freeze exists; preserve it and use a new output directory for a different experiment.');}catch(e:any){if(e.code!=='ENOENT')throw e;}
 const checked=new Set<string>(),manifest=[];
 for(const c of cases){
  const input=structuredClone(c.input),images=new Map<string,Uint8Array>();
  // Resolve only the explicitly enumerated physical pages; no key-driven search or retrieval.
  for(let i=0;i<input.evidence.length;i++){
   const pointer=input.evidence[i];if(Object.keys(pointer).some(k=>!['docId','page'].includes(k)))throw new Error('Evidence pointers must not embed external instructions or answers.');
   const source=sources.find((s:any)=>s.id===pointer.docId),lock=locks.find((s:any)=>s.id===pointer.docId),proof=integrity.find((s:any)=>s.id===pointer.docId),page=pages.find((p:any)=>p.docId===pointer.docId&&p.page===pointer.page);
   if(!source||!lock||!proof||!page)throw new Error('Control refers to an unavailable source page.');
   if(!checked.has(source.id)){
    const actual=await sha256(await readFile(join(app,'public/sources',source.id,'original.pdf')));
    if(actual!==source.sha256||actual!==lock.sha256||actual!==proof.pdfSha256)throw new Error('Original PDF hash differs from frozen metadata.');
    checked.add(source.id);
   }
   const textSha256=await sha256(page.text),bytes=await readFile(join(app,'public',page.imagePath.replace(/^\//,''))),imageSha256=await sha256(bytes);
   if(textSha256!==lock.pageTextSha256[String(pointer.page)]||imageSha256!==proof.imageSha256[String(pointer.page)])throw new Error('Original evidence page differs from frozen text/image hashes.');
   input.evidence[i]={docId:pointer.docId,page:pointer.page,content:page.text,documentSha256:source.sha256,textSha256,imageSha256};images.set(refKey(pointer),bytes);
  }
  const built=await buildJudgeRequest(input,images),directory=join(out,c.caseId);await mkdir(directory);
  const requestBytes=JSON.stringify(built.request),packetBytes=JSON.stringify(built.input);
  await writeFile(join(directory,'request.json'),requestBytes,{mode:0o600,flag:'wx'});
  await writeFile(join(directory,'packet.json'),packetBytes,{mode:0o600,flag:'wx'});
  manifest.push({caseId:c.caseId,partition:c.partition,groupId:c.groupId,requestSha256:await sha256(requestBytes),packetSha256:await sha256(packetBytes),evidence:built.input.evidence.map(({content,...p})=>p)});
 }
 await put(join(out,'freeze.json'),{createdAt:new Date().toISOString(),configuration,cases:manifest},true);
 console.log(JSON.stringify({event:'frozen',cases:cases.length,sources:checked.size,configuration}));
}else{
 const freezeBytes=await readFile(join(out,'freeze.json')),freeze=JSON.parse(freezeBytes.toString('utf8'));
 if(JSON.stringify(freeze.configuration)!==JSON.stringify(configuration))throw new Error('Frozen code/configuration/data changed. No model request made.');
 const preflight=await json(join(out,'preflight.json'));
 if(preflight.paidModelCapUSD!==0||preflight.exactModel!==JUDGE_FREE_MODEL||preflight.maxRequests!==cases.length)throw new Error('Missing or mismatched free-only preflight.');
 if(preflight.freezeSha256!==await sha256(freezeBytes))throw new Error('The sealed freeze manifest changed.');
 const identities=(rows:any[])=>rows.map(({caseId,partition,groupId})=>({caseId,partition,groupId}));
 if(!Array.isArray(freeze.cases)||JSON.stringify(identities(freeze.cases))!==JSON.stringify(identities(cases)))throw new Error('Frozen case identities, partitions or ordering changed.');
 const key=process.env.TINKER_API_KEY?.trim();if(!key)throw new Error('TINKER_API_KEY must be supplied privately through the environment.');
 const predictionPath=join(out,'predictions.jsonl');
 // Never silently resume an outcome-uncertain run. An explicit separate recovery process is required.
 await writeFile(predictionPath,'',{mode:0o600,flag:'wx'});
 const pulse=async(phase:string)=>put(join(out,'publication_state.json'),{phase,updated_epoch:Date.now()/1000,pid:process.pid});
 const checkGuard=async()=>{const g=await json(join(out,'watchdog.json'));if(g.status!=='running'||!Number.isFinite(g.at)||g.at>Date.now()/1000+1||Date.now()/1000-g.at>30)throw new Error('Independent watchdog unavailable.');};
 const redact=(s:string)=>s.split(key).join('[REDACTED]');
 let completed=0,requests=0;const start=Date.now();
 try{
  for(const c of freeze.cases){
   if(Date.now()-start>3600000||requests>=preflight.maxRequests)throw new Error('Finite pilot budget reached.');
   await checkGuard();const directory=join(out,c.caseId),requestText=await readFile(join(directory,'request.json'),'utf8'),packetText=await readFile(join(directory,'packet.json'),'utf8');
   if(await sha256(requestText)!==c.requestSha256||await sha256(packetText)!==c.packetSha256)throw new Error('Frozen request/packet changed.');
   const packet=JSON.parse(packetText),request=JSON.parse(requestText);if(request.model!==JUDGE_FREE_MODEL)throw new Error('Paid or unexpected model prohibited.');
   await put(join(directory,'started.json'),{at:new Date().toISOString(),requestSha256:c.requestSha256,requestFile:'request.json',model:request.model},true);
   await pulse('judging');requests++;
   let prediction:any={caseId:c.caseId,status:'unavailable',verdict:null},stop=false;
   try{
    const response=await fetch(JUDGE_ENDPOINT,{method:'POST',headers:{Authorization:`Bearer ${key}`,'Content-Type':'application/json'},body:requestText,redirect:'error',signal:AbortSignal.timeout(configuration.requestTimeoutMs)});
    const reader=response.body?.getReader();if(!reader)throw new Error('Provider response body missing.');const chunks:Uint8Array[]=[];let total=0;while(true){const part=await reader.read();if(part.done)break;total+=part.value.byteLength;if(total>2000000){await reader.cancel();throw new Error('Response exceeded two million bytes; incomplete response not accepted.');}chunks.push(part.value);}const bytes=new Uint8Array(total);let offset=0;for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.byteLength;}const text=redact(new TextDecoder().decode(bytes));await writeFile(join(directory,'response.txt'),text,{mode:0o600,flag:'wx'});
    await put(join(directory,'received.json'),{at:new Date().toISOString(),httpStatus:response.status,requestId:response.headers.get('x-request-id'),sha256:await sha256(text)},true);
    if(!response.ok){prediction.error=`Provider HTTP ${response.status}; no retry or paid fallback.`;stop=true;}
    else if(text.length>2000000){prediction.error='Response too large.';prediction.status='invalid';}
    else {try{const raw=JSON.parse(text);if(raw.model!==JUDGE_FREE_MODEL){prediction.error='Unexpected model identity; stopping without fallback.';stop=true;}else{prediction={caseId:c.caseId,status:'ok',verdict:parseJudgeResponse(raw,packet),usage:raw.usage??null};}}catch{prediction.status='invalid';prediction.error='Response failed the frozen verdict contract; raw response retained.';}}
   }catch(e){prediction.error='Provider request or response archival failed; outcome may be uncertain. No retry.';stop=true;}
   await put(join(directory,'prediction.json'),prediction,true);
   await writeFile(predictionPath,JSON.stringify(prediction)+'\n',{flag:'a',mode:0o600});completed++;
   await pulse('between_cases');console.log(JSON.stringify({event:'judged',caseId:c.caseId,status:prediction.status,completed,total:freeze.cases.length}));
   if(stop)throw new Error('Pilot stopped after unavailable/uncertain exchange.');
  }
  await put(join(out,'execution.json'),{finishedAt:new Date().toISOString(),requests,completed,status:'completed',model:JUDGE_FREE_MODEL},true);await pulse('complete');
 }catch(e){await put(join(out,'execution.json'),{finishedAt:new Date().toISOString(),requests,completed,status:'stopped',error:e instanceof Error?e.message:'Pilot failure',model:JUDGE_FREE_MODEL},true);await pulse('failed');throw e;}
}
