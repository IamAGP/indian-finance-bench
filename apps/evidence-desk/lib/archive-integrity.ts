export const MAX_ARCHIVE_BYTES = 20 * 1024 * 1024;

export class ArchiveIntegrityError extends Error {
  constructor(public readonly reason: 'digest_mismatch' | 'too_large' | 'invalid_utf8') {
    super(`Saved provider archive failed validation: ${reason}.`);
  }
}

export function archiveDigest(key: string): string | undefined {
  return /-([0-9a-f]{64})\.json$/i.exec(key)?.[1].toLowerCase();
}

/** Validate original bytes before decoding, replaying or re-archiving them.
 * Legacy keys have no digest; retain their compatibility without claiming verification.
 */
export async function decodeArchiveBytes(bytes: ArrayBuffer, key: string): Promise<string> {
  if (bytes.byteLength > MAX_ARCHIVE_BYTES) throw new ArchiveIntegrityError('too_large');
  const expected = archiveDigest(key);
  if (expected) {
    const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
    const actual = Array.from(hash, byte => byte.toString(16).padStart(2, '0')).join('');
    if (actual !== expected) throw new ArchiveIntegrityError('digest_mismatch');
  }
  try { return new TextDecoder('utf-8', {fatal: true}).decode(bytes); }
  catch { throw new ArchiveIntegrityError('invalid_utf8'); }
}
