export interface Citation {docId:string;page:number;quote?:string}
export interface Claim {id:string;text:string;status:"supported"|"unsupported"|"conflicting";citations:Citation[];calculationIds:string[]}
export interface DeskTurn {id:string;question:string;status:string;summary:string;claims:Claim[];calculations:any[];events:any[];error?:string;startedAt:string;completedAt?:string;rawArchiveKeys:string[];usage?:unknown}
export interface Review {claimId:string;verdict:'supported'|'needs_revision'|'unsupported';note:string;updatedAt:string;issueTypes?:import('./review-queue').ReviewIssue[];correction?:string}
export interface Investigation {id:string;title:string;question:string;sourceIds:string[];sourceSnapshot?:import('./source-provenance').SourceSnapshot;status:string;createdAt:string;updatedAt:string;turns:DeskTurn[];reviews:Review[];error?:string}
export interface DeskEnv {DB:D1Database;BUCKET:R2Bucket;ASSETS?:Fetcher;TINKER_API_KEY?:string;DESK_LIVE_ENABLED?:string}
export interface StoredRow {id:string;owner_id:string;status:string;payload:string;engine_state:string|null;version:number;lease_token:string|null;lease_until:number;cancel_requested:number;created_at:string;updated_at:string}
