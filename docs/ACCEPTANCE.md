# Acceptance matrix — final hardening

Audited original directive, implementation, documentation, database schema, UI and tests. Priority P0 means security/data integrity, P1 means core function, P2 polish/operability. The results below refer to local verification on 2026-12-20.

| Priority | Original requirement / issue | Status | Evidence |
|---|---|---|---|
| P0 | Authentication, sessions, project key hashing, role and workspace isolation | Verified | API permission tests, browser failure/login/logout, revoked-token rejection |
| P0 | Production demo credentials, secret handling, SSRF, bounded input | Improved/verified | Production mode, HTTPS origin, fixed provider hosts, secret files or environment, no external schema refs, chunked body cap, rate limits; no penetration test |
| P0 | Recover interrupted run and prevent duplicate result records | Verified local | Worker kill/restart, Redis loss, PostgreSQL loss, duplicate delivery, graceful stop; 450 unique cases each |
| P0 | Cancellation and budgets | Verified | 13 completed + 437 skipped on cancel, 10 completed + 440 skipped at request limit; browser active cancellation |
| P0 | Missing metric evidence distinct from zero, failed candidates | Verified | Nullable score, count, null aggregate, JSON schema missing output test; terminal SKIPPED rows |
| P1 | Provider adapters and real inference | Gemini free-tier live verification; controlled OpenAI/Anthropic | Real 2-case Gemini experiment, 2 custom rubric judgments; HTTP timeout/rate limit/malformed response tests. OpenAI and Anthropic live calls are out of scope |
| P1 | Custom LLM rubrics, immutable versions, structured score | Verified | Scoped rubric versions, independent judge provider, snapshots, 2 real judgments, controlled tests |
| P1 | Labelled judge behavior and injection | Verified small sample | 6/6 exact matches on supplied human labels, including unsupported claim, invalid citation, injection. No statistical generalization |
| P1 | Dataset creation, CSV/JSONL, versioning, query, export, async progress | Verified | Persisted jobs, row-specific errors, duplicate delivery, atomic publish, 1,000-case job benchmark |
| P1 | Prompt templates/preview, diff, approval and historical snapshots | Verified | API workflow and browser version creation; changed dataset/prompt/rubric leave original run snapshot intact |
| P1 | Experiment listing, notes, status, results and retry | Verified core | Real queue/task, browser wizard/export; retry is a fresh full run using same snapshot |
| P1 | Model comparison, RAG, agent trace evidence and regression | Verified core | Paired deltas, aggregate/distribution charts, trace trees, PASS/FAIL gates; SDK CLI exit codes |
| P1 | Browser accessibility, loading/empty/errors, long text, dark and responsive | Verified sampled | All 11 sections inspected at desktop and 390px; keyboard modal Escape, no page overflow, auth errors, invalid import, screenshots |
| P1 | Clean deployment, migrations, persistence, backups, restore, restart | Verified local | Separate production-mode Compose project, all health checks, backup/restore and volume persistence |
| P2 | SDK/CLI, API contract, docs, CI examples | Verified locally | SDK/CLI tests, generated OpenAPI and TS, docs. [Current hosted CI status](https://github.com/anuraag45/evalforge/actions) |
| P2 | Benchmark API percentile, throughput, DB, concurrent runs, import, trace | Verified local | Measurements in benchmark JSON files; fixture and live model timing separate |
| P2 | Interview readiness, screenshots | Verified | Five-minute guide, 30 grounded Q&A, real screenshots |
| P2 | Large-scale production/advanced visualization | Partial | Full SQL-side pagination/aggregation, per-tenant quotas, large-scale fault/traffic tests, more trace filtering and formal significance testing remain |

## Remaining limitations and external blockers
- OpenAI and Anthropic live calls are out of scope: owner has no budget for paid APIs. Gemini free tier is the supported live provider. Both controlled adapters are tested. Live Gemini generation and judging passed in a small synthetic evaluation. Configured free-tier prices are estimates, not billing verification.
- External TLS termination, public application deployment, penetration testing and an operational disaster recovery environment are outside the local verification. The production-mode simulation used an HTTPS-origin setting with local HTTP transport.
- In-flight/replayed external calls can incur provider charges even when records remain idempotent. Request budgets reserve attempts; monetary budgets are based on recorded usage, not pre-authorized spending.
- Imports resume by reparsing persisted content; progress is record counts with a precomputed total when parsing succeeds. Source data is held temporarily in the job row, not logs.
- Provider credentials remain global server-operator configuration, shared across authorized local users. Full enterprise secrets isolation, distributed per-user quotas and retention controls require deployment-specific configuration.
- Browser token storage remains sessionStorage, which is vulnerable to script compromise. Production registration is disabled unless explicitly enabled; public deployments also require TLS/reverse-proxy enforcement and security review.
- LLM judgments remain probabilistic and adversarially fallible. The six labelled examples are a focused calibration, not a broad benchmark.
