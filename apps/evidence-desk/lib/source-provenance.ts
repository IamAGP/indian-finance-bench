import catalog from '../data/sources.json';
import pages from '../data/pages.json';
import lock from '../data/source-lock.json';
import integrity from '../data/source-integrity.json';
import type { Investigation } from './server-types';

export interface CapturedSource {
  id:string; title:string; issuer?:string; period?:string; description?:string;
  url:string; sha256:string; pageCount:number; textPolicy:string;
  pageTextSha256:Record<string,string>; imageSha256:Record<string,string>;
}
export interface SourceSnapshot {version:1;capturedAt:string;sources:CapturedSource[]}
export class SourceVersionError extends Error {}
const validHash=(v:unknown):v is string=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
export async function sourceDigest(value:string|Uint8Array):Promise<string>{
  const bytes=typeof value==='string'?new TextEncoder().encode(value):value;
  return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes as BufferSource)),b=>b.toString(16).padStart(2,'0')).join('');
}
const unavailable=()=>new SourceVersionError('The selected evidence has changed or is unavailable. Saved findings and exports remain accessible. Start a new investigation with the current sources.');

/** Capture only internally consistent prepared evidence. No network, model or historic backfill. */
export async function captureSources(ids:string[],capturedAt:string):Promise<SourceSnapshot>{
  const sources:CapturedSource[]=[];
  for(const id of ids){
    const meta=catalog.find(s=>s.id===id),frozen=lock.sources.find(s=>s.id===id),proof=integrity.find(s=>s.id===id);
    if(!meta||!frozen||!proof||!validHash(meta.sha256)||meta.sha256!==frozen.sha256||meta.sha256!==proof.pdfSha256||meta.pageCount!==frozen.pageCount||meta.pageCount!==proof.pageCount)throw unavailable();
    for(const key of ['title','issuer','period','url'] as const)if(meta[key]!==frozen[key])throw unavailable();
    if(frozen.textPolicy!==proof.textPolicy)throw unavailable();
    const textHashes=frozen.pageTextSha256 as Record<string,string>,imageHashes=proof.imageSha256 as Record<string,string>;
    const selected=pages.filter(p=>p.docId===id);
    if(selected.length!==meta.pageCount||new Set(selected.map(p=>p.page)).size!==meta.pageCount)throw unavailable();
    const pageTextSha256:Record<string,string>={},imageSha256:Record<string,string>={};
    for(let n=1;n<=meta.pageCount;n++){
      const page=selected.find(p=>p.page===n),key=String(n);
      if(!page||!validHash(textHashes[key])||!validHash(imageHashes[key])||await sourceDigest(page.text)!==textHashes[key])throw unavailable();
      pageTextSha256[key]=textHashes[key];imageSha256[key]=imageHashes[key];
    }
    sources.push({id:meta.id,title:meta.title,issuer:meta.issuer,period:meta.period,description:meta.description,url:meta.url,sha256:meta.sha256,pageCount:meta.pageCount,textPolicy:frozen.textPolicy,pageTextSha256,imageSha256});
  }
  return {version:1,capturedAt,sources};
}

export function hasCapturedSources(d:Investigation):boolean{
  const snapshot=d.sourceSnapshot;
  return !!snapshot&&snapshot.version===1&&Array.isArray(snapshot.sources)&&snapshot.sources.length===d.sourceIds.length&&new Set(d.sourceIds).size===d.sourceIds.length&&d.sourceIds.every(id=>snapshot.sources.filter(s=>s.id===id).length===1);
}
export function sourceStatus(d:Investigation){
  return hasCapturedSources(d)
    ? {status:'captured' as const,capturedAt:d.sourceSnapshot!.capturedAt,message:'Source identity captured when this investigation was created. External issuer links can change; compare the recorded PDF digest.'}
    : {status:'legacy_unverified' as const,message:'Historical source identity was not captured for this saved investigation. Findings, reviews and raw archives remain available; current catalog sources cannot verify which bytes were originally used. Start a new investigation to use current evidence.'};
}
export function capturedSources(d:Investigation):CapturedSource[]{return hasCapturedSources(d)?d.sourceSnapshot!.sources:[];}

/** Fail before a provider request or scoped inspection can mix evidence versions. */
export async function requireMatchingSources(d:Investigation):Promise<void>{
  if(!hasCapturedSources(d))throw new SourceVersionError(sourceStatus(d).message);
  const current=await captureSources(d.sourceIds,d.sourceSnapshot!.capturedAt);
  for(const expected of d.sourceSnapshot!.sources){
    const found=current.sources.find(s=>s.id===expected.id);
    if(JSON.stringify(found)!==JSON.stringify(expected))throw unavailable();
  }
}
export async function verifySourceImage(d:Investigation,docId:string,page:number,bytes:Uint8Array):Promise<void>{
  const expected=capturedSources(d).find(s=>s.id===docId)?.imageSha256[String(page)];
  if(!validHash(expected)||await sourceDigest(bytes)!==expected)throw unavailable();
}
