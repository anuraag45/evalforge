# EvalForge | AI evaluation infrastructure

**One sentence:** EvalForge is a local-first LLM evaluation workspace for reproducible experiments, RAG benchmarking, agent traces, and automated regression gates.

**Short portfolio copy:** Built a full-stack evaluation system with immutable experiment inputs, durable Python workers, evidence-aware metrics, and a CI gate. Demonstrated the same execution pipeline with deterministic fixtures and a small live Gemini run.

**Detailed case study:** Teams changing models and prompts need to identify where quality moved and whether latency, cost, grounding, or tool use regressed. EvalForge versions datasets and prompts, snapshots provider pricing and custom judge criteria, and records per-case results so engineers can compare compatible runs and enforce an approved baseline. Its audience is LLM app engineers, RAG developers, QA teams, and platform teams. It is a technical portfolio project with synthetic workloads. There is no evidence of commercial use, customer adoption, employment attribution, or production scale.

## Architecture and skills

Next.js, React, TypeScript, Tailwind CSS, TanStack Query, Recharts, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL, Redis, Celery, HTTPX, Docker Compose and GitHub Actions. Testing uses pytest, Vitest, Playwright, controlled provider responses, and real local infrastructure faults. Engineering complexity is substantial across end-to-end application design, data modeling, asynchronous execution, concurrency control, tenant isolation, evaluation design, and reproducible benchmarking.

- **Workspace and data:** Login, roles, workspace and project isolation, scoped hashed API keys, audit records, CSV/JSONL import, persisted progress and validation, case search/tagging, immutable case and prompt versions, prompt preview/diff/approval.
- **Evaluation:** Wizard, provider snapshots, fixture/Gemini/OpenAI/Anthropic adapters, case evidence, notes, retry, cancellation, request/cost budgets, exports, six built-in judge rubrics and immutable custom rubrics with separate judge selection. Twelve deterministic measurements include normalized match, multiset token F1, JSON Schema, recall@K, reciprocal rank, citation metrics, tool-call accuracy, latency, tokens and cost.
- **Analysis and delivery:** Paired comparison, aggregate scores and distributions, RAG evidence, timestamp-offset agent spans, policy gates, REST/OpenAPI, generated TS types, Python SDK/CLI, local Compose and private production-mode overlay.
- **Security and resilience:** Argon2 passwords, hashed session/key records, project-scoped authorization, production demo denial, disabled-by-default production registration, request bounds/rate limits, fixed provider endpoints, and server-side secret injection. PostgreSQL owns state. Celery late acknowledgements and a recovery sweep requeue incomplete work. Advisory locks, unique constraints and guarded writes preserve result integrity. In-flight provider requests can repeat.

## Milestones and decisions

1. Built the API, storage schema, durable worker and browser workspace.
2. Added fixture evaluation, paired evidence, tracing, and release gates.
3. Hardened atomic imports, rubric snapshots, production configuration and local recovery. Validated real Gemini generation and scoring.
4. Packaged verification evidence, screenshots and a reproducible interview walkthrough.

Three interview-ready engineering stories are making results durable across queue and worker loss, atomically publishing imports while reporting progress, and distinguishing null evidence and skipped work from measured failures. Discuss the trade-off between database-owned recovery and exactly-once billing, which external model calls do not guarantee.

## Evidence to cite precisely

- 32 backend tests, 87% statement coverage, four browser workflows, and passing SDK/frontend unit tests. [Verification](docs/TESTING.md)
- 90.9 local fixture cases/s for 1,000 cases, 147.5 cases/s combined for two concurrent runs, 152.4 ms P95 run summary, and 284 ms publication for a 1,000-case async import. These are synthetic Docker results. [Benchmark](docs/benchmark-api-results.json) · [Import](docs/benchmark-import-job.json)
- Local worker, Redis and PostgreSQL interruption each recovered to 450 unique case results. [Evidence](docs/resilience-results.json)
- Gemini averaged roughly 906 ms generation latency across two cases. A separate synthetic six-label calibration matched all six. This sample has no statistical significance claim. OpenAI and Anthropic were tested with controlled HTTP responses. Their live calls are out of scope because the owner has no budget for paid APIs. Gemini free tier is the supported live provider. [Gemini](docs/gemini-live-run.json) · [Calibration](docs/gemini-calibration.json)
- Local production-mode build, startup and backup/restore passed. Hosted operation and production-scale performance remain unverified. [Acceptance](docs/ACCEPTANCE.md)

## Assets and presentation

- Screenshots: `docs/overview.png`, `docs/regressions.png`, `docs/rag-evidence.png`, `docs/agent-trace.png`, `docs/mobile-dark.png`, `docs/gemini-live.png`.
- GitHub source: [anuraag45/evalforge](https://github.com/anuraag45/evalforge). No hosted application is recorded.
- Five-minute demo: show the offline 90% and 60% fixture runs, import an immutable dataset version, inspect paired case evidence, export PASS/FAIL gate reports, and show a trace and the separately recorded Gemini evidence. [Walkthrough](docs/INTERVIEW_GUIDE.md)
- Case study structure: problem → immutable experiment design → failure recovery and missing-data semantics → screenshots → measured local results → limits.
- Resume bullet: Built an LLM evaluation platform with FastAPI, Next.js, PostgreSQL and Celery, including versioned experiments, per-case evidence, and automated regression gates.
- Resume bullet: Verified recovery from worker, Redis and PostgreSQL interruptions with 450 unique synthetic case results per scenario. Recorded 147.5 fixture cases/s across two simultaneous runs.
- GitHub description: Developer-first LLM evaluation, RAG benchmarking, AI agent tracing and automated regression testing infrastructure.
- Topics: `llmops`, `ai-evaluation`, `rag`, `ai-agents`, `machine-learning`, `fastapi`, `nextjs`, `postgresql`, `redis`, `celery`, `docker`, `developer-tools`, `observability`, `regression-testing`, `python`.

**Limits to preserve in portfolio copy:** Synthetic workloads, small-sample live calibration, scoped local security review, no hosted deployment or penetration test, operator-level provider secrets, and further work on large-scale reporting, quotas, and retention.
