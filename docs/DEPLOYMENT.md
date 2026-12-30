# Deployment

EvalForge's current operating scope is local Docker Compose with the offline fixture provider. The production overlay is used for local verification. The VM runbook below is retained as a configuration reference.

## Local development
Run `docker compose up -d --build --wait`. All five services have health checks (PostgreSQL, Redis, API readiness, Celery worker ping and web HTTP). API startup invokes Alembic. /health is liveness; /ready checks DB and Redis. The worker has 90-second Compose shutdown grace. Volumes persist database and Redis AOF.

## Private production-mode baseline
The overlay disables public DB, Redis and API ports. The web port binds loopback; configure TLS with a trusted reverse proxy. No external deployment has been performed. See the runbook below.

```powershell
# Set strong, URL-safe PostgreSQL password and your actual HTTPS origin securely.
$env:POSTGRES_PASSWORD = '<secret supplied privately>'
$env:WEB_ORIGIN = 'https://your-evalforge.example'
docker compose -f compose.yml -f compose.production.yml up -d --build --wait
```

Production startup rejects missing/demo DB credentials and non-HTTPS origins. The demo reserved email and public demo password are rejected. Registration is disabled by default; enable EVALFORGE_ALLOW_REGISTRATION=true only while privately provisioning users, then remove it and recreate API. Production live requests are capped per run (EVALFORGE_LIVE_REQUEST_LIMIT default 200), with additional authentication and write rate limits. Use an authenticated reverse proxy with TLS, request limits, quotas, and a private network. Account provisioning and organization-specific retention policies remain operator responsibilities.

## Runbook: single VM with Compose and a TLS reverse proxy

Hosted deployment is out of scope. These steps describe the configuration for an operator-managed VM and remain unverified on a public host. See [AUDIT.md](../AUDIT.md#16-deployment) for the scope decision and historical hosting research.

1. **Prerequisites.** A Linux VM with Docker Engine and the Compose plugin, a DNS name pointing at it, and ports 80 and 443 open. Keep 3000, 8000, 5432 and 6379 closed to the internet. Clone the repository.
2. **Generate secrets on the server. Never commit them.**

   ```bash
   umask 077
   printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 24)" > .env.production
   printf 'WEB_ORIGIN=https://your-evalforge.example\n' >> .env.production
   ```

   `openssl rand -hex` output is URL-safe, as the database URL requires. Keep `.env.production` out of git and readable only by the deploy user. Supply `GEMINI_API_KEY` privately through the server environment (see Provider secrets).
3. **Set the proxy variables to match your chain** (see Client IP and login rate limit). For one reverse proxy on the same host in front of the web container:

   ```bash
   printf 'EVALFORGE_TRUSTED_PROXY_HOPS=1\n' >> .env.production
   docker compose --env-file .env.production -f compose.yml -f compose.production.yml up -d db
   docker network inspect "$(basename "$PWD")_default" --format '{{range .IPAM.Config}}{{.Subnet}}{{end}}'
   ```

   Put that subnet in `EVALFORGE_TRUSTED_PROXY_CIDRS` in `.env.production`, because the API's TCP peer is the web container. With a CDN in front of the proxy use `EVALFORGE_TRUSTED_PROXY_HOPS=2`. The proxy must append to `X-Forwarded-For` and not pass through a caller's value. A wrong value shares one login bucket among all users or lets a caller choose its bucket.
4. **Keep registration closed.** `EVALFORGE_ALLOW_REGISTRATION` defaults to `false` in `compose.production.yml`. Do not set it. Create accounts with the provisioning script in step 8.
5. **Start the stack.** The API container runs `alembic upgrade head` before `uvicorn`, so migrations are applied on every start.

   ```bash
   docker compose --env-file .env.production -f compose.yml -f compose.production.yml up -d --build --wait
   ```

   The processes are the ones in `compose.yml`:

   - API: `sh -c "alembic upgrade head && uvicorn evalforge_api.main:app --host 0.0.0.0 --port 8000"`
   - Worker with beat: `celery -A evalforge_api.worker worker -B --loglevel=INFO --concurrency=2`

   Run exactly one worker with `-B`, because a second one would run the beat schedule twice. If you run the worker outside Compose (for example on Fly.io), keep it a persistent process with no HTTP port and the same `DATABASE_URL`, `REDIS_URL` and `EVALFORGE_ENV=production` as the API.
6. **TLS reverse proxy.** Terminate HTTPS on the host (Caddy, nginx or Traefik) and forward to `127.0.0.1:13000`, the loopback port of the web service. Redirect HTTP to HTTPS and add request size and rate limits. Caddy's `reverse_proxy` replaces an incoming `X-Forwarded-For` from an untrusted client with the client address it saw (it keeps the incoming value only for peers listed in `trusted_proxies`, so leave that unset on the edge proxy; see the Caddy documentation for your version). The web service reads only `X-Forwarded-For`, never `X-Real-IP`:

   ```
   your-evalforge.example {
       reverse_proxy 127.0.0.1:13000
   }
   ```
7. **Health checks.** Compose checks PostgreSQL (`pg_isready`), Redis (`redis-cli ping`), the API (`/ready`, which checks database and Redis), the web service (HTTP on port 3000) and the worker (`celery -A evalforge_api.worker inspect ping --destination celery@$HOSTNAME`). `docker compose ps` should show every service healthy. From outside, `curl -fsS https://your-evalforge.example/` must succeed. The API port is not published, so `/health` and `/ready` are reachable only from the host network or through `docker compose exec`.
8. **Create a private account.** The script `scripts/create_private_user.py` writes the user, workspace, owner membership and first project straight to the database, so it works while registration is closed. It reads the password only from `EVALFORGE_NEW_PASSWORD` or a hidden `getpass` prompt (12 to 200 characters), never prints or logs it, and is idempotent: an existing email is left unchanged. The exported variable stays in the shell's environment until `unset`, so on a shared host skip the export and let the script prompt instead. The script does not validate email syntax beyond a simple pattern. Run it from a checkout with the API virtualenv active and `DATABASE_URL` pointing at the production database (for example through an SSH tunnel or on the VM with the database port briefly bound to loopback):

   ```bash
   cd apps/api
   read -r -s -p 'New password: ' EVALFORGE_NEW_PASSWORD && echo
   export EVALFORGE_NEW_PASSWORD
   python ../../scripts/create_private_user.py --email you@example.com
   unset EVALFORGE_NEW_PASSWORD
   ```

   Without the variable the script prompts twice and compares. Typing at the prompt keeps the password out of the shell environment entirely.
9. **Backups.** Schedule `docker compose exec -T db pg_dump -U evalforge -Fc evalforge > backup.dump` to encrypted storage and test `pg_restore` into a separate database. See Backup and restore.

### Fly.io variant (not tested, needs a credit card)

Three Fly apps (web, API, worker with beat), Fly Postgres and a Redis 7 source. The worker app has no `[http_service]` and runs the Celery command from step 5 as its process. Set secrets with `fly secrets set` (typed at your terminal, never stored in `fly.toml`). Work out the real hop count and the API's peer range before setting `EVALFORGE_TRUSTED_PROXY_HOPS` and `EVALFORGE_TRUSTED_PROXY_CIDRS`. Costs are in AUDIT.md section 16.

## Client IP and login rate limit
Login and registration are limited to 30 requests per minute per client address. Browser traffic reaches the API through the web service's `/api/*` proxy, so by default the API sees one address (the web service) for every user.

Two variables let the API recover the real client address. **Both values must match your real proxy chain.** A wrong value either shares one bucket among all users or lets a caller choose its own bucket, so check them after any change to the proxy setup.

- `EVALFORGE_TRUSTED_PROXY_CIDRS`: comma separated networks (for example `172.18.0.0/16`). The API reads `X-Forwarded-For` only when the TCP peer is inside one of them. In Compose the peer is the web service, so use the subnet of the Compose network (`docker network inspect`). Default empty: trust nothing.
- `EVALFORGE_TRUSTED_PROXY_HOPS`: integer of 0 or more. The number of reverse proxies in front of the web service that each append the address they received the request from. The web service passes the `X-Forwarded-For` chain on unchanged and does not append to it. Default `0`: trust nothing.

The client is the entry at position `HOPS` counting from the right of `X-Forwarded-For`. Entries further left are supplied by the caller and are never read. If the peer is outside the CIDRs, the header has fewer entries than `HOPS`, or the selected entry is not a valid IP address, the API uses the TCP peer address. This holds only while `HOPS` equals the real number of proxies in front of the web service and every one of them appends to or overwrites `X-Forwarded-For`. If either is wrong, a caller can choose its own bucket. IPv6 clients are limited per /64 prefix and IPv4-mapped IPv6 addresses (`::ffff:a.b.c.d`) count as the IPv4 address, so rotating addresses inside one prefix does not give a new bucket.

| Setup | `X-Forwarded-For` at the API | `HOPS` |
| --- | --- | --- |
| Browser, one reverse proxy, web, API | `203.0.113.9` | 1 |
| Browser, CDN, reverse proxy, web, API | `203.0.113.9, 172.70.0.1` | 2 |
| Same as one proxy, but the caller sent `X-Forwarded-For: 1.1.1.1` | `1.1.1.1, 203.0.113.9` | 1, result `203.0.113.9` |
| No reverse proxy in front of web (local Compose) | empty | 0 |

Every proxy in the chain must append to or overwrite `X-Forwarded-For`, never pass a caller's value through as the only entry. nginx: `proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;` appends and is correct, while `$http_x_forwarded_for` passes the caller's value through and is wrong (use `$remote_addr` to overwrite at the outermost proxy). Traefik: do not add the proxy's entrypoint to `forwardedHeaders.trustedIPs` or `insecure` on the edge, so it replaces incoming values. A proxy that sets only `X-Real-IP` is not enough, because the web service ignores that header and would forward the caller's `X-Forwarded-For`. Configure the proxy to set `X-Forwarded-For`, or leave `HOPS` at `0`. A local Docker check verified one-hop login attribution through nginx, Traefik and Caddy. See [AUDIT.md](../AUDIT.md#17-docker-completion-follow-up-2026-12-30). After `docker compose down` and `up`, Compose can assign a different subnet to the default network, so re-run `docker network inspect` and update `EVALFORGE_TRUSTED_PROXY_CIDRS`. If the peer falls outside the CIDRs, every user shares one login bucket and one caller can lock out all logins. `compose.production.yml` and `compose.yml` default to `0` and an empty CIDR list, so every browser user shares one bucket until you set both values. The earlier `EVALFORGE_TRUST_PROXY` boolean and `X-EvalForge-Client-IP` header are removed. The old setting is ignored, because trusting the header from any peer cannot be made safe. Invalid values (negative or non-numeric hops, malformed CIDRs) stop the API at startup with an error.

## Provider secrets
Gemini free tier is the supported live provider. OpenAI and Anthropic live calls are out of scope because the owner has no budget for paid APIs. Set `GEMINI_API_KEY` only in the private server environment for live inference. Credentials never enter provider settings, request bodies, run snapshots or the frontend. Docker environment variables are readable by container/host administrators; use restricted secret mounts in production. Gemini uses the fixed Google Generative Language host and API-key header. Free-tier limits and eligibility depend on the provider account; the application records configured prices, and does not purchase services.

## Backup and restore
Use pg_dump -Fc to back up PostgreSQL and pg_restore into a separate database; test schema and row counts. Never restore over a live database without a cutover plan. Redis AOF persists queued messages, while PostgreSQL active job recovery can recover lost submissions. Establish encrypted backup storage, retention and recovery objectives.

Run `pwsh -File scripts/validate_deployment.ps1` from the repo for an isolated fresh production-mode test. It uses a separate Compose project, random local password, and synthetic account on port 13001. It checks demo-account denial, migrations, pg_dump/pg_restore, container restart and database volume persistence; see the [deployment verification record](deployment-validation.json). The temporary test stack is removed by the script. HTTPS origin validation is exercised with an internal test hostname; actual TLS termination is not part of the local test.

Fault injection in `scripts/resilience.py` briefly interrupts only the local EvalForge worker, Redis and PostgreSQL services while synthetic jobs are active. Run during a maintenance window; never run against an external deployment. See the [fault verification record](resilience-results.json).
