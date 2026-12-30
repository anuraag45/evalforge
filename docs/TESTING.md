# Testing and measured performance

## Commands
```powershell
docker compose exec -T -e COVERAGE_FILE=/tmp/evalforge-coverage api pytest --cov=evalforge_api -q -o cache_dir=/tmp/pytest-cache
.venv\Scripts\python -m pytest packages/sdk-python/tests -q
cd apps/web
npm run lint
npm run typecheck
npm run test
$env:EVALFORGE_BROWSER='chrome'
npm run e2e
```
With the fixture already seeded the browser suite covers all 11 sections, dark and mobile light/dark controls, login/logout/revocation, invalid login and unauthorized access, imports and versioning, rubric creation, prompt versions, provider setup, execution, cancellation, comparison, regression gates and export, RAG and agent trace inspection. It calls the running API/database/queue without mocked whole-app workflows.

Backend integration tests exercise real PostgreSQL/Redis and controlled provider HTTP calls. Live Gemini generation and judging were performed separately with user-supplied credentials. OpenAI and Anthropic live calls are out of scope: owner has no budget for paid APIs. Gemini free tier is the supported live provider. The suite tests both adapters with controlled responses.

On the publication build, 32 backend tests passed at 87% statement coverage (not re-measured). The 2026-12-29 audit (see [AUDIT.md](../AUDIT.md)) measured 102 backend tests in the CI layout (101 in `apps/api`), 1 SDK test, 9 frontend unit tests and 14 Playwright tests (`workflow`, `demo`, `cancel`, `audit` and `ui` specs). The browser suite on the publication build contained four workflows. The backend build emitted a Starlette TestClient deprecation warning.

## Historical local performance (publication build)
Historical, not reproduced: these figures come from a Windows 11 host with Linux Docker containers and were not re-run on that setup. The audit ran the benchmark scripts on a Linux sandbox without Docker and did not compare their numbers with this table. Fixture responses, persisted results, polling included.

| Cases | Per-run concurrency | Import | Worker/API elapsed | Cases/s |
|---:|---:|---:|---:|---:|
|100|1|0.124 s|1.703 s|58.7|
|100|4|0.029 s|0.870 s|114.9|
|1000|4|0.191 s|10.998 s|90.9|

1,000-case summary (20 observations) P50 136.7 ms, P95 152.4 ms, P99 156.4 ms. Self-comparison 0.783 s; mean trace ingestion 13.4 ms. Two concurrent 1,000-case runs completed in 13.563 s, 147.5 cases/s combined. PostgreSQL grouped result status query for 1,000 rows: 0.648 ms execution, 0.568 ms planning. Async import 1,000 cases: accepted in 25 ms, published in 284 ms, with observed progress 300 then 1000.

Single-process token F1 for 10,000 cases: 28,301 cases/s. Live Gemini generation (n=2) mean 905.9 ms, P95 925.1 ms, 87 generation tokens; exact match and separate custom judge both mean 1.0. Six additional labelled calibration examples agreed 6/6; small sample. Real-provider latency is separate from fixture throughput.

Repeat with scripts/benchmark.py (PYTHONPATH=apps/api), scripts/benchmark_api.py, scripts/benchmark_import.py. Run scripts/resilience.py locally to reproduce controlled faults and pass --graceful-only for a warm shutdown scenario. JSON observations are in benchmark-results.json, benchmark-api-results.json, benchmark-import-job.json, gemini-live-run.json, gemini-calibration.json and resilience-results.json.
