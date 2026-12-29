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
Login and registration are limited to 30 requests per minute per client address. Browser traffic reaches the API through the web service's `/api/*` proxy, so the API would see one address for every user. The proxy therefore sends the client address (last `X-Forwarded-For` entry, else `X-Real-IP`) in `X-EvalForge-Client-IP`. The API uses that header only when `EVALFORGE_TRUST_PROXY=true` and the value is a valid IP address; otherwise it is ignored and the TCP peer address is used, so a caller cannot choose its own bucket. `compose.production.yml` sets it to `true` by default; `compose.yml` leaves it `false` (the local web port has no reverse proxy, so every browser user shares one bucket there). Enable it only when the API is reachable solely from the web service and the reverse proxy in front of web appends the real client address to `X-Forwarded-For`. Set `EVALFORGE_TRUST_PROXY=false` for a deployment without such a proxy.

## Provider secrets
Set GEMINI_API_KEY, OPENAI_API_KEY or ANTHROPIC_API_KEY only in the private server environment. Mount a secret file read-only and configure the corresponding *_API_KEY_FILE variable when available. Credentials never enter provider settings, request bodies, run snapshots or the frontend. Docker environment variables are readable by container/host administrators; use restricted secret mounts in production. Gemini uses the fixed Google Generative Language host and API-key header. Free-tier limits and eligibility depend on the provider account; the application records configured prices, and does not purchase services.

## Backup and restore
Use pg_dump -Fc to back up PostgreSQL and pg_restore into a separate database; test schema and row counts. Never restore over a live database without a cutover plan. Redis AOF persists queued messages, while PostgreSQL active job recovery can recover lost submissions. Establish encrypted backup storage, retention and recovery objectives.

Run `pwsh -File scripts/validate_deployment.ps1` from the repo for an isolated fresh production-mode test. It uses a separate Compose project, random local password, and synthetic account on port 13001. It checks demo-account denial, migrations, pg_dump/pg_restore, container restart and database volume persistence; see the [deployment verification record](deployment-validation.json). The temporary test stack is removed by the script. HTTPS origin validation is exercised with an internal test hostname; actual TLS termination is not part of the local test.

Fault injection in `scripts/resilience.py` briefly interrupts only the local EvalForge worker, Redis and PostgreSQL services while synthetic jobs are active. Run during a maintenance window; never run against an external deployment. See the [fault verification record](resilience-results.json).
