# Deployment

## Local development
Run `docker compose up -d --build --wait`. All five services have health checks (PostgreSQL, Redis, API readiness, Celery worker ping and web HTTP). API startup invokes Alembic. /health is liveness; /ready checks DB and Redis. The worker has 90-second Compose shutdown grace. Volumes persist database and Redis AOF.

## Private production-mode baseline
The overlay disables public DB, Redis and API ports. The web port binds loopback; configure TLS with a trusted reverse proxy. No external deployment has been performed.

```powershell
# Set strong, URL-safe PostgreSQL password and your actual HTTPS origin securely.
$env:POSTGRES_PASSWORD = '<secret supplied privately>'
$env:WEB_ORIGIN = 'https://your-evalforge.example'
docker compose -f compose.yml -f compose.production.yml up -d --build --wait
```

Production startup rejects missing/demo DB credentials and non-HTTPS origins. The demo reserved email and public demo password are rejected. Registration is disabled by default; enable EVALFORGE_ALLOW_REGISTRATION=true only while privately provisioning users, then remove it and recreate API. Production live requests are capped per run (EVALFORGE_LIVE_REQUEST_LIMIT default 200), with additional authentication and write rate limits. Use an authenticated reverse proxy with TLS, request limits, quotas, and a private network. Account provisioning and organization-specific retention policies remain operator responsibilities.

## Client IP and login rate limit
Login and registration are limited to 30 requests per minute per client address. Browser traffic reaches the API through the web service's `/api/*` proxy, so by default the API sees one address (the web service) for every user.

Two variables let the API recover the real client address. **Both values must match your real proxy chain.** A wrong value either shares one bucket among all users or lets a caller choose its own bucket, so check them after any change to the proxy setup.

- `EVALFORGE_TRUSTED_PROXY_CIDRS`: comma separated networks (for example `172.18.0.0/16`). The API reads `X-Forwarded-For` only when the TCP peer is inside one of them. In Compose the peer is the web service, so use the subnet of the Compose network (`docker network inspect`). Default empty: trust nothing.
- `EVALFORGE_TRUSTED_PROXY_HOPS`: integer of 0 or more. The number of reverse proxies in front of the web service that each append the address they received the request from. The web service passes the `X-Forwarded-For` chain on unchanged and does not append to it. Default `0`: trust nothing.

The client is the entry at position `HOPS` counting from the right of `X-Forwarded-For`. Entries further left are supplied by the caller and are never read. If the peer is outside the CIDRs, the header has fewer entries than `HOPS`, or the selected entry is not a valid IP address, the API uses the TCP peer address. Nothing a client sends can select its own bucket.

| Setup | `X-Forwarded-For` at the API | `HOPS` |
| --- | --- | --- |
| Browser, one reverse proxy, web, API | `203.0.113.9` | 1 |
| Browser, CDN, reverse proxy, web, API | `203.0.113.9, 172.70.0.1` | 2 |
| Same as one proxy, but the caller sent `X-Forwarded-For: 1.1.1.1` | `1.1.1.1, 203.0.113.9` | 1, result `203.0.113.9` |
| No reverse proxy in front of web (local Compose) | empty | 0 |

The reverse proxy must append to (not trust and pass through) any `X-Forwarded-For` the caller sends. `compose.production.yml` and `compose.yml` default to `0` and an empty CIDR list, so every browser user shares one bucket until you set both values. The earlier `EVALFORGE_TRUST_PROXY` boolean and `X-EvalForge-Client-IP` header are removed. The old setting is ignored, because trusting the header from any peer cannot be made safe. Invalid values (negative or non-numeric hops, malformed CIDRs) stop the API at startup with an error.

## Provider secrets
Set GEMINI_API_KEY, OPENAI_API_KEY or ANTHROPIC_API_KEY only in the private server environment. Mount a secret file read-only and configure the corresponding *_API_KEY_FILE variable when available. Credentials never enter provider settings, request bodies, run snapshots or the frontend. Docker environment variables are readable by container/host administrators; use restricted secret mounts in production. Gemini uses the fixed Google Generative Language host and API-key header. Free-tier limits and eligibility depend on the provider account; the application records configured prices, and does not purchase services.

## Backup and restore
Use pg_dump -Fc to back up PostgreSQL and pg_restore into a separate database; test schema and row counts. Never restore over a live database without a cutover plan. Redis AOF persists queued messages, while PostgreSQL active job recovery can recover lost submissions. Establish encrypted backup storage, retention and recovery objectives.

Run `pwsh -File scripts/validate_deployment.ps1` from the repo for an isolated fresh production-mode test. It uses a separate Compose project, random local password, and synthetic account on port 13001. It checks demo-account denial, migrations, pg_dump/pg_restore, container restart and database volume persistence; see the [deployment verification record](deployment-validation.json). The temporary test stack is removed by the script. HTTPS origin validation is exercised with an internal test hostname; actual TLS termination is not part of the local test.

Fault injection in `scripts/resilience.py` briefly interrupts only the local EvalForge worker, Redis and PostgreSQL services while synthetic jobs are active. Run during a maintenance window; never run against an external deployment. See the [fault verification record](resilience-results.json).
