# EvalForge delivery status

## Verified local product
- Docker images and all five Compose services build and start. API/worker/database/queue health checked.
- Both Alembic migrations applied to a fresh test database, downgraded and re-applied; alembic check reports no pending operations.
- Backend: 28 tests passed in the container, 87% statement coverage. Metrics 100%, security 94%, worker 85%, API 81%. One upstream TestClient deprecation warning.
- SDK: editable package installed, 1 unit test passed; real fixture dataset list and result export exercised with a scoped API key.
- CLI: real PASS returned exit 0; FAIL returned exit 1. The temporary verification key was revoked.
- Frontend: production build, Docker image, TypeScript strict compilation, lint and Vitest pass. Browser demo smoke and independent authenticated browser workflow pass. A six-step experiment wizard supports launching multiple separate model runs.
- npm audit and pip-audit on pinned dependency sets show zero known vulnerabilities at time of verification. These scans are not penetration testing.
- Real offline demo imported 80 synthetic support cases per model; 160 case results persisted and scored. Precision fixture achieved 0.90 exact match, economy fixture 0.60. Regression report PASS and FAIL, both verified again via CLI.
- Benchmarks measured deterministic scoring and real API/worker execution. See docs/benchmark-results.json and docs/benchmark-api-results.json.

## Final acceptance audit
| Requirement | State |
|---|---|
| Fresh local installation, Compose images, infrastructure, migrations | Verified |
| Backend and frontend startup/build | Verified |
| Auth, hashed keys, workspace isolation | Verified |
| Dataset CSV/JSONL import, versions, manual edits and export | Verified backend, core import browser-tested |
| Prompt versions, preview, diff, approval | Verified backend |
| Provider abstractions | Fixture verified; OpenAI/Anthropic adapters tested with controlled HTTP responses |
| Real paid-provider inference and rubric calibration | Implemented, unverified without provider credentials |
| Deterministic metric formulas, persisted jobs, concurrency, progress | Verified |
| Cancellation, duplicate delivery, retry, request-budget behavior | Verified with actual task and PostgreSQL; crash/restart scenario not fault-injected |
| Immutable configuration and version snapshots | Verified |
| Comparison, RAG and agent tracing, regressions | Verified backend, comparison and regression browser-tested |
| SDK, CLI, result export | Verified |
| Core end-to-end browser workflow | Verified |
| Security-related tests, dependency scanning | Verified at baseline level |
| Benchmarks and actual screenshots | Verified |
| Documentation and machine-readable API contract | Present and aligned with implemented endpoints |
| No credentials committed or remote publication | Verified locally; demo-only public passwords are documented |
| Complete every advanced UX/enterprise acceptance item | Partial; see limitations below |

## Known remaining limitations
- Live model adapters and judge calibration require credentials. LLM judge prompts use versioned predefined rubrics, with a labeled calibration script; configurable arbitrary rubric management is not yet built.
- Dataset imports are bounded and atomic, with case counts and validation errors. They use synchronous requests and lack incremental import progress.
- Comparison provides paired differences, aggregated metrics, quality bars and score distributions. No significance claims are made; formal statistical tests and advanced cost scatter charts remain outside current implementation.
- Trace explorer presents expandable execution trees with timestamp-offset duration bars. Advanced span filtering and arbitrary raw tool response storage remain limited.
- Retry starts a fresh run with the same immutable configuration. It does not selectively resume only failed cases.
- Request budgets reserve potential retries; money-budget runs check accumulated cost between cases and stop on unknown cost. In-flight requests and external retry attempts can incur cost above the limit.
- Recovery sweep and late acknowledgment are implemented, but deliberate process-crash and Redis-loss fault-injection tests remain pending.
- Server-side collections use fixed default page sizes in several list endpoints. Case/result pagination is available; large-result comparison exports are buffered.
- Production hardening (TLS, quotas, retention, backups, monitoring, threat testing) and hosted CI execution are unverified. The stack is a locally demonstrated engineering application.

No remote repository or package registry publication was performed. Local stack remains running.
