// Client address for the API's per-IP auth rate limit. The API honours the forwarded header only when
// EVALFORGE_TRUST_PROXY=true. The last X-Forwarded-For entry is the one appended by the nearest trusted reverse proxy.
export function forwardedClient(headers:{get(name:string):string|null}):string|null{
  const hops=(headers.get('x-forwarded-for')||'').split(',').map(h=>h.trim()).filter(Boolean);
  return hops[hops.length-1]||headers.get('x-real-ip')||null;
}
