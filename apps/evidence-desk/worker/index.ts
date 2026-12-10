import handler from 'vinext/server/fetch-handler';
export default {
 async fetch(request: Request, env: any, ctx: any) {
  const path = new URL(request.url).pathname;
  if(path.startsWith('/sources/') && !request.headers.get('oai-authenticated-user-id')) {
    return new Response('Sign in to inspect source documents.', { status:401, headers:{'Cache-Control':'private, no-store'} });
  }
  const response = await handler.fetch(request,env,ctx);
  const headers = new Headers(response.headers);
  headers.set('X-Content-Type-Options','nosniff');
  headers.set('Referrer-Policy','strict-origin-when-cross-origin');
  headers.set('Permissions-Policy','camera=(), microphone=(), geolocation=()');
  if(path.startsWith('/api/')||path.startsWith('/sources/'))headers.set('Cache-Control','private, no-store');
  return new Response(response.body,{status:response.status,statusText:response.statusText,headers});
 }
};
