# Tests and benchmarks

Run the tested container suite:
```powershell
docker compose exec -T -e COVERAGE_FILE=/tmp/evalforge-coverage api pytest --cov=evalforge_api -q -o cache_dir=/tmp/pytest-cache
```

The suite uses live PostgreSQL and Redis to exercise authorization, API credentials, immutable datasets, prompt versioning, provider configuration, async task execution, idempotency, cancellation, budgets, paired comparison, gates, trace validation and redaction. Controlled HTTP fixtures validate both real adapters; these are distinct from live-provider integration. The deterministic fixture also passes the real Celery worker end to end.

Backend: 28 passing tests, 87% statement coverage. SDK: 1 passing unit test. CLI integration verifies PASS/FAIL exit codes against the seeded API. Frontend: lint, strict type checking, 1 unit test, build, and 2 browser workflows (demo smoke and project creation through regression export). One upstream TestClient deprecation warning is present.

Run the browser suite after seeding:
```powershell
cd apps/web
npm ci
npx playwright install chromium
npm run e2e
```
Alternatively set EVALFORGE_BROWSER=chrome to use installed Chrome.

## Measured performance
On the local Windows 11 host with Docker Linux containers, fixture generation and API polling ran:
| Cases | Concurrency | Import | Execution | Cases/sec |
|---:|---:|---:|---:|---:|
| 100 | 1 | 0.029 s | 1.410 s | 70.9 |
| 100 | 4 | 0.017 s | 0.838 s | 119.3 |
| 1000 | 4 | 0.150 s | 7.782 s | 128.5 |

For 1000 cases, summary response 0.106 s, self comparison 0.562 s, mean trace ingestion 0.010 s. Single-process token-F1 throughput for 10,000 cases was 58,145 cases/s.

Repeat with scripts/benchmark_api.py and scripts/benchmark.py (the latter needs PYTHONPATH=apps/api). JSON records contain exact observations and environment information. Fixture backend measurements exclude internet LLM latency. Hardware, load, database size and provider quotas affect results. No statistical significance is claimed.
