import { env } from 'cloudflare:workers';
import { handle } from '../../../lib/server';
import type { DeskEnv } from '../../../lib/server-types';
export const dynamic='force-dynamic';
export const GET=(request:Request)=>handle(request,env as unknown as DeskEnv);
export const POST=GET;
export const PUT=GET;
