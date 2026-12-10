/** JSON-persistable contracts; never return InvestigationState directly from a public API. */
export interface SourcePage { docId: string; page: number; text: string; title?: string; imageUrl?: string; imagePath?: string }
export interface Citation { docId: string; page: number }
export interface Claim { id: string; text: string; status: 'supported' | 'unsupported' | 'conflicting'; citations: Citation[]; calculationIds: string[] }
export interface Calculation { id: string; expression: string; result: number; explanation: string; citations: Citation[] }
export interface InvestigationEvent { id: string; at: string; type: 'status' | 'tool' | 'answer' | 'error'; title: string; tool?: string; input?: unknown; output?: unknown }
export type InvestigationStatus = 'running' | 'completed' | 'incomplete' | 'cancelled' | 'error';
export interface InvestigationUsage { inputTokens: number; outputTokens: number; requests: number }
export interface RawProviderExchange { turn: number; requestedAt: string; receivedAt?: string; provider: string; model: string; request: unknown; response?: unknown; httpStatus?: number; requestId?: string; error?: string }
export interface InvestigationHistory {
  turnId?: string;
  status?: string;
  question: string;
  summary: string;
  claimCount?: number;
  calculationCount?: number;
  claims?: (Claim & { position?: number; review?: { verdict: 'supported' | 'needs_revision' | 'unsupported'; note: string; issueTypes?:import('./review-queue').ReviewIssue[]; correction?:string } })[];
  calculations?: Calculation[];
}
export interface InvestigationInput { question: string; sourceIds: string[]; history?: InvestigationHistory[]; limits?: Partial<InvestigationLimits> }
export interface InvestigationLimits { maxTurns: number; maxToolCalls: number; maxDurationMs: number; requestTimeoutMs: number; maxPageChars: number; maxContextChars: number; maxImages: number }
export interface InvestigationState { version: 1; provider?: { kind:'tinker'|'openai'; model:string }; question: string; sourceIds: string[]; history: InvestigationHistory[]; messages: Record<string, unknown>[]; claims: Claim[]; summary: string; calculations: Calculation[]; events: InvestigationEvent[]; rawResponses: RawProviderExchange[]; usage: InvestigationUsage; status: InvestigationStatus; turns: number; toolCalls: number; startedAt: string; elapsedMs: number; limits: InvestigationLimits; inspectedPages: string[]; imagePages: Citation[]; error?: string }
export interface ProviderConfig {
  kind: 'tinker' | 'openai'; apiKey: string; model?: string; reasoningEffort?: 'none' | 'minimal' | 'low' | 'medium' | 'high' | 'xhigh'; maxTokens?: number;
  /** Must be explicitly set by budget-enforcing caller. Tinker always enforces the free ID. */
  allowPaid?: boolean;
  /** Caller must atomically reserve against an applicable explicit dollar cap; true authorizes this request only. */
  reservePaidRequest?: (request: { model: string; maxOutputTokens: number; requestBytes: number }) => Promise<boolean>;
  fetch?: typeof fetch;
}
export interface InvestigationStepConfig { pages: SourcePage[]; provider: ProviderConfig; signal?: AbortSignal; onEvent?: (event: InvestigationEvent) => void | Promise<void>; onRawExchange?: (exchange: RawProviderExchange) => Promise<void>; resolveImage?: (page: SourcePage, signal?: AbortSignal) => Promise<string> }
export type PublicInvestigation = Pick<InvestigationState, 'version' | 'question' | 'sourceIds' | 'claims' | 'summary' | 'calculations' | 'events' | 'usage' | 'status' | 'turns' | 'toolCalls' | 'startedAt' | 'elapsedMs' | 'error'>;
