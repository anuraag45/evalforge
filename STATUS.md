## v1.0.0 release

EvalForge's GitHub release covers the local Docker Compose workflow with the offline fixture provider. The repository tag versions the application release. The API contract and Python SDK retain their existing versions.

Release verification from a clean checkout brought all five services to healthy, passed 101 API tests, and found no pending Alembic upgrade operations. The two 80-case fixture runs reproduced 90% and 60% exact match. The SDK and regression CLI reproduced PASS (exit 0) and FAIL (exit 1). See [AUDIT.md](AUDIT.md#19-v100-release-verification) and the [GitHub release](https://github.com/anuraag45/evalforge/releases/tag/v1.0.0).

## Current operating scope

EvalForge will stay local with Docker Compose and the offline fixture provider. Hosted deployment, hosted account provisioning, and live browser verification on a hosted URL are out of scope.

The local closeout verified startup from fresh Compose volumes, fixture evaluations through the worker, the SDK and regression CLI, and the full 14-test browser suite. The browser suite covered project creation and evaluation, cancellation and export, plus responsive checks at 375, 768 and 1440 px. Follow the [local quickstart](README.md#run-locally) to reproduce the demo.

## Docker verification, 2026-12-30

The Docker follow-up verified development and production Compose startup, 101 backend tests via `make test`, all six local deployment validation checks, seven resilience scenarios, and one-hop client IP attribution through nginx, Traefik and Caddy. See [AUDIT.md](AUDIT.md#17-docker-completion-follow-up-2026-12-30).

## Audit update, 2026-12-29 (branch audit/evalforge-fixes)

Verified in a Linux sandbox without Docker, from a freshly initialised PostgreSQL 17 database, with Redis 7.2.5, the API and a Celery worker. Final run: backend 101 passed in `apps/api` (102 in the CI layout including the SDK path), SDK 1 passed, ruff, `alembic check`, web lint, typecheck, vitest (9 tests in 3 files) and production build passed, Playwright 14 passed (measured on the final commit of the branch; earlier audit-stage counts of 71, 72 and 4 are historical). The demo, README SDK example, CLI exit codes 0/1/2, benchmarks, cancellation and a live Gemini 3.5 Flash-Lite run (2 cases, exact match and rubric 1.0, mean latency 2,942 ms) passed. Fixed: NaN/Infinity values causing HTTP 500 and stuck import jobs, unvalidated Gemini model IDs, an unchecked `EVALFORGE_LIVE_REQUEST_LIMIT`, web accessibility and mobile navigation issues, a login rate-limit bucket shared by all browser users behind the web proxy (opt-in `EVALFORGE_TRUSTED_PROXY_HOPS` and `EVALFORGE_TRUSTED_PROXY_CIDRS`), login timing for unknown emails, and `scripts/live_gemini_demo.py` overwriting results on failure. Not verified: Docker Compose, production overlay, fault injection and coverage percentage. See [AUDIT.md](AUDIT.md) for commands, results and unsupported README claims.

## Offline verification update

On the local review branch the API suite passed 42 tests against disposable PostgreSQL and Redis 7. Added controlled failures for missing credentials, HTTP 400/429/503, connection errors, timeout, malformed JSON, empty output and truncation. One SDK mock test passed separately. The offline demo reproduced a one-in-three mismatch and a failed quality gate. The historical throughput and live samples below were not rerun.

# EvalForge final hardening status — 2026-12-20 (historical; counts and timings were not re-measured by the 2026-12-29 audit above)

The existing FastAPI/PostgreSQL/Celery/Redis/Next.js architecture remains in place. The development stack was exercised locally. The deployment verification is local. There is no hosted application or package registry release.

## Completed
- Gemini Flash-Lite adapter: actual real worker-backed generation and rubric scoring on two synthetic evaluation cases. Mean exact match and rubric 1.0, mean generation latency 905.9 ms, P95 925.1 ms, 87 generation tokens. Configured price zero; billing not independently verified. Separate six-case live calibration matched six human labels. See docs/gemini-live-run.json and docs/gemini-calibration.json.
- Added immutable project-scoped rubric versions, separate judge-provider selection, structured validation and frozen rubric snapshots. Added Gemini to model setup and the experiment wizard.
- Added durable async CSV/JSONL import jobs, incremental persisted counts, terminal validation errors, atomic publication, recovery and import history. Older synchronous API remains compatible.
- Hardened run cancellation/budget execution to mark unexecuted work SKIPPED, prevent old tasks overwriting already terminal result rows, classify upstream errors and keep unavailable data null.
- Added production configuration validation, demo account/password rejection, default registration closure, authenticated write quotas, actual ASGI body-size limit, sanitized validation errors, fixed provider hosts and optional read-only provider secret files. PostgreSQL, Redis, API, worker and web health checks are defined.
- Added browser accessibility fixes, responsive navigation and themes, modal keyboard Escape and focus retention, long-text wrapping and display improvements.
- Updated generated API contract, documentation, acceptance matrix, 30-question interview guide and screenshots.

## Measured verification
- Worker kill/restart, Redis interruption, PostgreSQL interruption, duplicate delivery and graceful stop all verified against real Docker services with 450 unique case results in each scenario. Cancellation had 13 success and 437 skipped; budget limit had 10 success and 440 skipped. Controlled HTTP tests verified timeout, 429 retry, malformed responses and unavailable metrics.
- Clean isolated production-mode startup, database migrations, default demo denial, pg_dump/pg_restore, persistent volume and service restarts verified. See docs/deployment-validation.json. Actual external TLS is unverified.
- Latest fixture benchmark: 1,000 cases at concurrency four in 10.998s (90.9 cases/s); two concurrent 1,000-case runs at 147.5 cases/s. Summary API P95 152.4ms (20 samples). PostgreSQL grouped status query 0.648ms execution. Async import 1,000 cases accepted in 25ms/published in 284ms. See docs/TESTING.md.
- Final suite: 32 backend tests passed with 87% statement coverage, one SDK test and one frontend unit test passed, and all four Playwright scenarios passed together. Production images built, strict typecheck and lint passed, and all five services reported healthy. Python and npm dependency scans reported no known vulnerabilities. Starlette emitted one TestClient deprecation warning.

## External and remaining limits
OpenAI and Anthropic live calls are out of scope: owner has no budget for paid APIs. Gemini free tier is the supported live provider. Controlled-response adapter tests passed. Gemini is tested with the supplied user credential and limited synthetic requests. User key is injected only at runtime and excluded from the repository. The calibration set is tiny and cannot prove judge reliability or injection immunity.

External TLS, hosted application deployment, external security testing, enterprise per-project secret isolation, persistent quotas, full retention and large-scale load testing are not verified. Provider calls can repeat on worker recovery and incur costs; monetary limits stop after recorded usage, allowing in-flight costs. Browser sessions are bearer tokens in sessionStorage. Several collections still have bounded fixed-size listing; comparison is buffered. All scoped core workflows are operational. See docs/ACCEPTANCE.md for the detailed audit and docs/DEPLOYMENT.md for configuration.

## Portfolio publication
The README and portfolio context document the verified local implementation. The full local Git history and tracked files were screened for provider keys, API tokens, private keys, database credentials, non-example environment files, personal identifiers, absolute local paths, and sensitive logs. The local development defaults and synthetic fixture credentials are intentional. See [GitHub Actions](https://github.com/anuraag45/evalforge/actions) for hosted CI status.
