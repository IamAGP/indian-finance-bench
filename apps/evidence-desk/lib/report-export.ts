import type { Citation, Investigation, Review } from './server-types';
import { REVIEW_ISSUES } from './review-queue';
import { sourceStatus } from './source-provenance';

export interface ReportSource {
  id: string;
  title: string;
  issuer?: string;
  period?: string;
  url: string;
  sha256?: string;
}

/** Treat user/model prose as text, not instructions to the Markdown renderer. */
function prose(value: unknown): string {
  return String(value ?? '').replace(/\\/g, '\\\\').replace(/([`*_{}\[\]()#+!|<>])/g, '\\$1')
    .replace(/^(\s*)([-=])/gm, '$1\\$2');
}
function code(value: unknown): string {
  const text = String(value ?? '').replace(/[\r\n]/g, ' ');
  const fence = '`'.repeat(Math.max(0, ...(text.match(/`+/g) ?? []).map(s => s.length)) + 1);
  return `${fence} ${text} ${fence}`;
}
function link(source: ReportSource, page?: number): string | undefined {
  try {
    const url = new URL(source.url);
    if (!['https:', 'http:'].includes(url.protocol)) return;
    if (page !== undefined) url.hash = `page=${page}`;
    return `[${prose(source.title)}](<${url.href}>)`;
  } catch { return; }
}
function evidence(citations: Citation[], sources: Map<string, ReportSource>): string {
  if (!citations.length) return 'No source citation provided.';
  return citations.map(c => {
    const source = sources.get(c.docId);
    const label = source ? link(source, c.page) ?? prose(source.title) : 'Source unavailable in this export';
    return `- ${label} — physical PDF page ${c.page}; source ID ${code(c.docId)}${c.quote ? `\n\n  Cited excerpt: ${prose(c.quote)}` : ''}`;
  }).join('\n');
}
function reviewText(review?: Review): string {
  if (!review) return '**Reviewer annotation:** Not reviewed.';
  return `**Reviewer annotation:** ${prose(review.verdict.replace(/_/g, ' '))}\n\nReview saved: ${code(review.updatedAt)}\n\nIssue categories: ${review.issueTypes?.length ? review.issueTypes.map(x=>prose(REVIEW_ISSUES[x]??x)).join(', ') : 'None selected.'}\n\nReviewer note:\n\n${prose(review.note) || '(No note supplied.)'}${review.correction ? `\n\nSuggested correction (reviewer-authored; original answer retained):\n\n${prose(review.correction)}` : ''}`;
}

/** A readable audit report. JSON/raw exports remain the machine-readable originals. */
export function renderInvestigationMarkdown(investigation: Investigation, sourceList: ReportSource[], exportedAt: string): string {
  const sources = new Map(sourceList.map(source => [source.id, source]));
  const reviews = new Map(investigation.reviews.map(review => [review.claimId, review]));
  const knownClaims = new Set(investigation.turns.flatMap(turn => turn.claims.map(claim => claim.id)));
  const sections: string[] = [
    `# ${prose(investigation.title)}`,
    'Model-generated analysis. Agent assessments are not independent verification. Reviewer annotations are recorded separately under their corresponding claims; the workspace does not verify reviewer credentials. Page numbers refer to physical PDF pages.',
    `Investigation ID: ${code(investigation.id)}\n\nStatus: **${prose(investigation.status)}**\n\nCreated: ${code(investigation.createdAt)}\n\nUpdated: ${code(investigation.updatedAt)}\n\nExported: ${code(exportedAt)}`,
  ];
  const provenance=sourceStatus(investigation);
  sections.push(`**Source identity: ${provenance.status==='captured'?'Captured at creation':'Legacy — not verified at creation'}.** ${prose(provenance.message)}`);
  if (investigation.error) sections.push(`Investigation error: ${prose(investigation.error)}`);
  investigation.turns.forEach((turn, turnIndex) => {
    const calculations = new Map(turn.calculations.map((calculation, index) => [calculation.id, `calculation-${turnIndex + 1}-${index + 1}`]));
    sections.push(`## ${turnIndex === 0 ? 'Initial question' : `Follow-up ${turnIndex}`}\n\n${prose(turn.question)}`);
    sections.push(`Turn ID: ${code(turn.id)}\n\nTurn status: **${prose(turn.status)}**\n\nStarted: ${code(turn.startedAt)}${turn.completedAt ? `\n\nFinished: ${code(turn.completedAt)}` : ''}`);
    if (turn.error) sections.push(`Turn error: ${prose(turn.error)}`);
    if (turn.summary) sections.push(`### Agent summary\n\n${prose(turn.summary)}`);
    if (!turn.claims.length) sections.push('No structured findings recorded for this turn.');
    turn.claims.forEach((claim, claimIndex) => {
      sections.push(`### Finding ${turnIndex + 1}.${claimIndex + 1}\n\nClaim ID: ${code(claim.id)}\n\n**Agent assessment:** ${prose(claim.status)}\n\n${prose(claim.text)}`);
      sections.push(`**Evidence**\n\n${evidence(claim.citations, sources)}`);
      sections.push(`**Calculations linked to this finding:** ${claim.calculationIds.length ? claim.calculationIds.map(id => calculations.has(id) ? `[${prose(id)}](#${calculations.get(id)})` : `${code(id)} (not present in this turn)`).join(', ') : 'None.'}`);
      sections.push(reviewText(reviews.get(claim.id)));
    });
    turn.calculations.forEach((calculation, calculationIndex) => {
      const anchor = `calculation-${turnIndex + 1}-${calculationIndex + 1}`;
      sections.push(`<a id="${anchor}"></a>\n\n### Calculation ${turnIndex + 1}.${calculationIndex + 1}\n\nCalculation ID: ${code(calculation.id)}\n\nExpression: ${code(calculation.expression)}\n\nRecorded result: ${code(calculation.result)}\n\nExplanation: ${prose(calculation.explanation) || '(None recorded.)'}\n\n**Calculation evidence**\n\n${evidence(calculation.citations ?? [], sources)}`);
    });
  });
  const unmatched = investigation.reviews.filter(review => !knownClaims.has(review.claimId));
  if (unmatched.length) sections.push('## Reviews without a matching recorded claim\n\nThese annotations are preserved but cannot be attributed to a finding in this export.\n\n' + unmatched.map(review => `Claim ID: ${code(review.claimId)}\n\n${reviewText(review)}`).join('\n\n'));
  sections.push('## Source provenance');
  for (const id of investigation.sourceIds) {
    const source = sources.get(id);
    if (!source) { sections.push(`Source ID: ${code(id)} — source metadata unavailable.`); continue; }
    sections.push(`### ${prose(source.title)}\n\nSource ID: ${code(id)}\n\nIssuer: ${prose(source.issuer) || 'Not recorded'}\n\nPeriod: ${prose(source.period) || 'Not recorded'}\n\nOfficial source: ${link(source) ?? 'Valid HTTP(S) source URL unavailable'}\n\nPDF SHA-256: ${source.sha256 ? code(source.sha256) : 'Not recorded'}`);
  }
  sections.push('## Audit scope\n\nThis report preserves recorded findings, statuses, calculations, citations, and reviewer annotations. It does not establish that a cited page semantically supports a claim. Download the structured JSON for activity records and the exact API archive for provider exchanges; raw-archive completeness is reported separately in that archive. Source links point to issuer websites and may change; use the recorded PDF hashes to identify the inspected document.');
  return sections.join('\n\n') + '\n';
}
