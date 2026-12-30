// Forwarding chain for the API's per-IP auth rate limit. The web proxy does not choose a client address. It passes on
// the X-Forwarded-For chain it received (else X-Real-IP as a one entry chain) and the API picks the client from the
// right, using EVALFORGE_TRUSTED_PROXY_HOPS and only when the web service is inside EVALFORGE_TRUSTED_PROXY_CIDRS.
export function forwardedChain(headers:{get(name:string):string|null}):string|null{
  const chain=(headers.get('x-forwarded-for')||'').split(',').map(h=>h.trim()).filter(Boolean);
  if(chain.length) return chain.join(', ');
  return headers.get('x-real-ip')?.trim()||null;
}
