// Forwarding chain for the API's per-IP auth rate limit. The web proxy does not choose a client address. It passes on
// the X-Forwarded-For chain it received and the API picks the client from the right, using
// EVALFORGE_TRUSTED_PROXY_HOPS and only when the web service is inside EVALFORGE_TRUSTED_PROXY_CIDRS.
// X-Real-IP is deliberately ignored: a caller can set it when the proxy does not overwrite it.
export function forwardedChain(headers:{get(name:string):string|null}):string|null{
  const chain=(headers.get('x-forwarded-for')||'').split(',').map(h=>h.trim()).filter(Boolean);
  return chain.length?chain.join(', '):null;
}
