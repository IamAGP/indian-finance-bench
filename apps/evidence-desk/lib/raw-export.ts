import type { Investigation } from './server-types';

export interface RawTraceArchive { turnId: string; turn: number; key: string; status?: string }
export interface RawTraceExportOptions { investigation: Investigation; ownerId: string; bucket: Pick<R2Bucket,'get'>; archives: RawTraceArchive[] }
interface ExpectedExchange { turnId: string; turn: number; archive?: RawTraceArchive }

function expectedExchanges(investigation: Investigation, ownerId: string, archives: RawTraceArchive[]): ExpectedExchange[] {
  const ledger = new Map(investigation.turns.map(turn => [turn.id, new Map<number, RawTraceArchive>()]));
  for (const archive of archives) {
    const entries = ledger.get(archive.turnId);
    if (!entries || !Number.isSafeInteger(archive.turn) || archive.turn < 1 ||
        !archive.key.startsWith(`runs/${ownerId}/${investigation.id}/${archive.turnId}/`) || !archive.key.endsWith('.json')) {
      throw new Error('Archive does not belong to this investigation.');
    }
    if (entries.has(archive.turn)) throw new Error('Duplicate provider turn in archive ledger.');
    entries.set(archive.turn, archive);
  }

  const expected: ExpectedExchange[] = [];
  for (const turn of investigation.turns) {
    const entries = ledger.get(turn.id)!;
    const usage = turn.usage;
    const requests = usage && typeof usage === 'object' && 'requests' in usage ? usage.requests : 0;
    if (typeof requests !== 'number' || !Number.isSafeInteger(requests) || requests < 0) {
      throw new Error('Invalid recorded provider request count.');
    }
    // Provider steps start at one in every turn. A live ledger can be ahead of the
    // saved turn, or a ledger row can be missing from an otherwise saved record.
    const count = Math.max(requests, turn.rawArchiveKeys?.length ?? 0, ...entries.keys());
    if (expected.length + count > 1000) throw new Error('Invalid raw trace export request.');
    for (let step = 1; step <= count; step++) {
      expected.push({turnId:turn.id, turn:step, archive:entries.get(step)});
    }
  }
  return expected;
}

/** Call only after authenticating the request and loading this investigation by owner ID.
 * A streaming export reads one object at a time. The terminal export_complete record is
 * authoritative: missing/unreadable archives produce explicit errors, never silent omissions.
 */
export function exportRawTrace({investigation,ownerId,bucket,archives}: RawTraceExportOptions): Response {
  if (!ownerId || !investigation.id || archives.length > 1000) throw new Error('Invalid raw trace export request.');
  const ordered = expectedExchanges(investigation,ownerId,archives);
  async function* records() {
    yield {type:'export_metadata',schemaVersion:1,exportedAt:new Date().toISOString(),investigationId:investigation.id,title:investigation.title,sourceIds:investigation.sourceIds,expectedArchives:ordered.length,notice:'Private provider request/response archive, including provider-exposed reasoning and image bytes when present. Authorization headers and API keys are excluded. A final export_complete record reports whether every archive was available.'};
    let exported=0,failed=0,incomplete=0;
    for (const {turnId, turn, archive} of ordered) {
      if (!archive) {
        failed++;
        yield {type:'archive_error',turnId,providerTurn:turn,error:'The investigation records this provider step, but its archive ledger entry is missing.'};
        continue;
      }
      try {
        if (archive.status === 'pending') throw new Error('Latest archive revision is awaiting durable object storage.');
        const object = await bucket.get(archive.key);
        if (!object) throw new Error('Archive has not reached object storage.');
        if (object.size > 20 * 1024 * 1024) throw new Error('Archive exceeds the per-record export limit.');
        const expectedDigest = /-([0-9a-f]{64})\.json$/i.exec(archive.key)?.[1].toLowerCase();
        let text: string;
        if (expectedDigest) {
          // Check the original bytes before UTF-8 decoding or JSON reserialization.
          const bytes = await object.arrayBuffer();
          if (bytes.byteLength > 20 * 1024 * 1024) throw new Error('Archive exceeds the per-record export limit.');
          const hash = new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
          const actualDigest = Array.from(hash, byte => byte.toString(16).padStart(2,'0')).join('');
          if (actualDigest !== expectedDigest) {
            failed++;
            yield {type:'archive_error',turnId,providerTurn:turn,error:'The archived bytes differ from their recorded SHA-256 digest.'};
            continue;
          }
          text = new TextDecoder('utf-8',{fatal:true}).decode(bytes);
        } else {
          text = await object.text();
        }
        if (text.length > 20 * 1024 * 1024) throw new Error('Archive exceeds the per-record export limit.');
        const exchange: unknown = JSON.parse(text);
        if (!exchange || typeof exchange !== 'object' || Array.isArray(exchange)) throw new Error('Archive is not a provider exchange object.');
        const item = exchange as Record<string,unknown>;
        const hasResponse = item.response !== undefined;
        if (!hasResponse) incomplete++;
        yield {type:'provider_exchange',turnId:archive.turnId,providerTurn:archive.turn,responseRecorded:hasResponse,
          contentIntegrity:expectedDigest?'sha256_verified':'no_stored_digest',exchange};
        exported++;
      } catch {
        // Never return internal bucket errors, archive paths or provider credentials.
        failed++;
        yield {type:'archive_error',turnId:archive.turnId,providerTurn:archive.turn,error:'This provider archive is missing, unreadable or exceeds the export limit. It remains listed for recovery; it has not been silently omitted.'};
      }
    }
    yield {type:'export_complete',complete:failed===0&&incomplete===0,expectedArchives:ordered.length,exportedArchives:exported,failedArchives:failed,requestOnlyArchives:incomplete};
  }
  const iterator=records(),encoder=new TextEncoder();
  const stream=new ReadableStream<Uint8Array>({
    async pull(controller) { try {const {done,value}=await iterator.next();if(done)controller.close();else controller.enqueue(encoder.encode(JSON.stringify(value)+'\n'));} catch {controller.error(new Error('Raw trace export interrupted.'));} },
    async cancel(){await iterator.return();},
  });
  const filename=investigation.id.replace(/[^A-Za-z0-9_-]/g,'_').slice(0,100);
  return new Response(stream,{headers:{'Content-Type':'application/x-ndjson; charset=utf-8','Content-Disposition':`attachment; filename="investigation-${filename}-raw.ndjson"`,'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'}});
}
