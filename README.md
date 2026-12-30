# EvalForge

Run `python -m pip install -r apps/api/requirements.txt` in a Python 3.12+ virtual environment, then `python apps/api/offline_demo.py`. Three constructed answers exercise the real exact-match scorer. Inspect the Lima mismatch and the expected failing five-point regression gate. This example needs no database, API key or model. The separate distributed fixture provider deliberately selects hits by case ID. Its throughput, estimated tokens and simulated costs cannot predict live model performance.


EvalForge is a developer-first workspace for LLM evaluation, RAG benchmarking, AI-agent tracing, and automated regression gates. It runs locally with a deterministic fixture provider. Gemini free tier is the supported live provider.

[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[GitHub Actions](https://github.com/anuraag45/evalforge/actions) · [Architecture](docs/ARCHITECTURE.md) · [Portfolio context](PORTFOLIO_CONTEXT.md)

## Why EvalForge

Prompt and model changes can improve average quality while breaking particular cases, increasing latency, or weakening grounding. EvalForge records the inputs, outputs, and scoring evidence behind each run so a team can reproduce the comparison and decide whether to release.

**Who it’s for.** LLM application engineers, RAG developers, and platform or QA teams.

- Compare two prompts or model configurations on the same dataset and inspect the cases behind the aggregate change.
- Diagnose a support answer by checking retrieval, citations, and the reference answer separately.
- Follow an agent’s spans and compare observed tool calls with expected names and arguments.
- Gate releases on exact match, quality drop, schema validity, P95 latency, or estimated cost.

## Product walkthrough

![Evaluation overview with seeded fixture results](docs/overview.png)

[Regression center](docs/regressions.png) · [RAG evidence](docs/rag-evidence.png) · [Agent trace](docs/agent-trace.png) · [Mobile dark theme](docs/mobile-dark.png) · [Live Gemini run](docs/gemini-live.png)

## Implemented capabilities

| Area | Capabilities |
|---|---|
| Workspace | Authentication, memberships and roles, project isolation, scoped API keys, audit records |
| Datasets | CSV and JSONL import, durable import history and progress, row-specific errors, search, tags, case editing, versioned export |
| Prompts and judges | Template variables, preview, diff, approval, immutable prompt and rubric versions, separate judge provider |
| Experiments | Multi-step setup, concurrent runs, request and estimated cost limits, notes, per-case evidence, cancellation, export, retry as a new run |
| Analysis | Paired case comparison, score distributions, RAG retrieval and citation metrics, agent spans and tool-call analysis |
| Release gates | Approved baselines, regression policies, PASS/FAIL/INCONCLUSIVE, downloadable reports, CI-compatible exit codes |
| Developer tools | OpenAPI, generated TypeScript contract, Python SDK and CLI, Docker Compose, Alembic migrations, local fault and benchmark scripts |

### Technical differentiators

- **Reconstructable experiments.** Runs retain immutable dataset and prompt versions and copy provider, pricing, and judge configuration. Paired comparisons retain case evidence behind the deltas.
- **Explicit missing evidence.** A measured zero, missing score, failed generation, and skipped case are represented separately.
- **Repeatable offline execution.** The fixture adapter uses the same worker, persistence, scoring, and release-gate path as live inference. Fixture answers, token counts, and prices are simulated.

## Architecture and execution

**Stack:** Next.js, React, TypeScript, Tailwind CSS, TanStack Query and Recharts. FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL, Redis and Celery. Python HTTPX SDK and CLI. Docker Compose, GitHub Actions, pytest, Vitest, Playwright and Ruff.

```mermaid
flowchart LR
  Browser --> Web[Next.js]
  Web --> API[FastAPI REST]
  SDK[Python SDK and CLI] --> API
  API --> PG[(PostgreSQL)]
  API --> R[(Redis broker)]
  R --> W[Celery worker]
  W --> PG
  W --> P[Fixture or live provider]
  W --> M[Deterministic evaluator and judge]
```

### Database model

Workspaces and memberships control project access. Projects contain datasets and case versions, prompt templates and versions, model configurations, and numbered judge rubrics. An experiment configuration links immutable inputs to runs, case results, and metric evidence. Foreign keys and uniqueness constraints preserve that lineage. PostgreSQL also records imports, traces and spans, audit events, policies, and regression results.

### Evaluation execution

The five Compose services are web, API, PostgreSQL, Redis, and the Celery worker. Redis transports work. PostgreSQL holds durable state.

1. The API checks project access and commits an immutable configuration and pending cases before dispatch.
2. A worker takes a PostgreSQL advisory lock for the run, reserves request budget, and executes a bounded batch.
3. Provider responses and metric evidence commit per case. The UI polls persisted progress.
4. Cancellation halts new batches. In-flight work can finish, and unexecuted cases become skipped.
5. Late acknowledgements and a periodic database sweep recover interrupted runs. Unique case-result constraints and conditional writes protect recorded results. External inference can repeat after a crash.

### Dataset and prompt versioning

Dataset edits and imports publish new versions. Prompt edits produce immutable versions with preview, diff, and approval workflows. Imports persist progress during validation and publish the dataset version atomically. Runs retain dataset and prompt version IDs and copy provider, pricing, and judge settings. See the [schema and execution diagrams](docs/ARCHITECTURE.md) and [design decisions](docs/DECISIONS.md).

## Evaluation methodology

| Provider | Verification |
|---|---|
| Deterministic fixture | Full offline runs, scoring, release gates, and fault tests |
| Gemini | Live generation and structured judging with Gemini 3.5 Flash-Lite |
| OpenAI and Anthropic | Out of scope: owner has no budget for paid APIs. Gemini free tier is the supported live provider. Controlled adapter responses are covered by tests. |

| Deterministic metric | Calculation |
|---|---|
| Exact match | 1 for equal strings, else 0 |
| Normalized exact match | Exact match after Unicode NFKC, case folding and word tokenization |
| Token F1 | Twice the multiset token intersection divided by the sum of token counts |
| JSON Schema | 1 for valid parsed output satisfying Draft 2020-12, 0 for invalid output |
| Recall@K | Unique relevant retrieved IDs in the first K divided by expected relevant IDs |
| Reciprocal rank | Inverse rank of the first relevant result, 0 if none is retrieved |
| Citation precision | Unique valid cited IDs divided by unique cited IDs |
| Citation recall | Unique expected citations found divided by unique expected citations |
| Tool accuracy | Maximum bipartite matching by tool name and expected argument subset (every expected key must exist, including keys with null values), divided by the larger call count. Two empty lists score 1 |
| Latency | Provider adapter wall-clock duration |
| Tokens | Reported input plus output tokens when available |
| Estimated cost | Weighted token counts using the snapshotted per-million-token prices |

### RAG and agent traces

Submit ranked document IDs, expected IDs, contexts, citations, and reference answers where available. Recall and reciprocal rank score retrieval. Citation and answer metrics evaluate the corresponding supplied evidence. Groundedness judging can score generated answers against context. Agent traces show parent/child spans and timestamp-offset duration bars, with token counts, errors, retries and expected tool-call checks. See [metric edge cases](docs/EVALUATION_METRICS.md).

### LLM-assisted evaluation

The six built-in judge rubrics cover answer relevance, groundedness, reference consistency, context utilization, response completeness, and task completion. Custom rubrics combine criteria and scoring guidance in immutable numbered versions. Candidate content is passed as untrusted data. Responses are validated for a score in [0, 1], evidence and explanation. Structured output and instruction isolation reduce some risks, and judge results remain probabilistic.

## Run locally

Requires Docker Compose and Python 3.12+ for scripts. Node.js 24 is used for local frontend development and tests.

```sh
git clone https://github.com/anuraag45/evalforge.git
cd evalforge
docker compose up -d --build --wait
python -m venv .venv
```

Activate with `source .venv/bin/activate` on POSIX or `.\.venv\Scripts\Activate.ps1` in PowerShell, then seed the offline demo.

```sh
python -m pip install -r apps/api/requirements.txt -e packages/sdk-python
python scripts/demo.py
```

Open [localhost:13000](http://localhost:13000). Sign in as `demo@evalforge.local` with `EvalForge-demo-local-2026`. This synthetic local demo creates two 80-case fixture runs with 90% and 60% exact match and both passing and failing gates. The [five-minute interview guide](docs/INTERVIEW_GUIDE.md) covers datasets, results, release decisions and traces.

### Live Gemini evaluation

Start with the seeded stack. Supply `GEMINI_API_KEY` privately in the server environment and recreate the API and worker with `docker compose up -d --wait api worker`. Run `python scripts/live_gemini_demo.py` to submit two synthetic cases to Gemini 3.5 Flash-Lite. Select the **Gemini live validation** project and open **Experiments** to inspect model responses and custom rubric evidence. You can also configure a Gemini provider and start a small evaluation in the UI. Provider eligibility and rates depend on your account. EvalForge reports estimates from configured prices.

### Docker deployment

For private deployment, use `docker compose -f compose.yml -f compose.production.yml up -d --build --wait` after setting strong database credentials and an HTTPS origin. See [deployment, backups and configuration](docs/DEPLOYMENT.md). Per-IP login limits behind a reverse proxy need `EVALFORGE_TRUSTED_PROXY_HOPS` and `EVALFORGE_TRUSTED_PROXY_CIDRS`, which must match your real proxy chain. Both default to trusting nothing.

## API, SDK and CI

The local API reference is at [localhost:18090/docs](http://localhost:18090/docs). Read the [API guide](docs/API.md) or use the [OpenAPI schema](docs/openapi.json).

Create a project API key and set `EVALFORGE_API_KEY` and `EVALFORGE_PROJECT_ID` privately:

```python
import os
from evalforge import EvalForgeClient

with EvalForgeClient("http://localhost:18090", os.environ["EVALFORGE_API_KEY"],
                     os.environ["EVALFORGE_PROJECT_ID"]) as client:
    dataset = client.datasets.create("Support smoke test")
    version = client.datasets.upload(
        dataset.id,
        '{"id":"refund","input":"What is the refund window?","expected_output":"30 days"}',
    )
    print(version["id"])
```

```sh
evalforge datasets list
evalforge experiments status RUN_ID
evalforge export RUN_ID --output results.json
evalforge regression check BASELINE_ID POLICY_ID CANDIDATE_ID
```

Regression checks use an approved baseline and threshold policy. Missing measurements or incompatible configurations can yield INCONCLUSIVE. The CLI exits 0 for PASS and 1 for FAIL or INCONCLUSIVE. Request or configuration errors exit 2. See the [CI workflow](.github/workflows/ci.yml) and [deliberately failing release gate](.github/workflows/regression-example.yml).

### Without Docker

Docker is the documented path and the only one the repository configures. The audit ran the same services without it: PostgreSQL 17 (the Compose version; others untested) and **Redis 7 or later** (Redis 6 fails because the API rate limiter uses `EXPIRE ... NX`). Run `pip install -r apps/api/requirements.txt -e packages/sdk-python`, export `DATABASE_URL` and `REDIS_URL` for those services (see `.env.example`), and from `apps/api` run `alembic upgrade head`, `uvicorn evalforge_api.main:app --port 18090` and `celery -A evalforge_api.worker worker -B`. Then run `python scripts/demo.py`. Start the web app with `cd apps/web && npm ci && npm run build`, then `API_URL` set to the API address and `npm start`.

## Recorded verification

Historical measurements from one local Docker environment use synthetic inputs. Throughput, latency and coverage figures below were not reproduced by the later audit, which ran on different hardware without Docker; see [AUDIT.md](AUDIT.md) for what was re-run. Fixture outcomes are assigned by case ID. They measure pipeline throughput and cannot establish model quality. External model calls can repeat after a worker crash. The counts below predate the matcher revision and are not current CI status.

| Check | Observed result |
|---|---|
| Backend | 32 passing tests, 87% statement coverage on the publication build (not re-measured). The audit of 2026-12-29 measured 102 passing tests in the CI layout (101 in `apps/api`), without a coverage run |
| Browser, SDK and frontend | Publication build: four Playwright workflows, one SDK test and one frontend unit test. The audit measured 14 Playwright tests, 1 SDK test and 9 frontend unit tests, with lint, strict typecheck and production build passing |
| Single fixture run | 1,000 cases at concurrency 4 in 11.0 s, 90.9 cases/s |
| Parallel fixture runs | Two 1,000-case runs, 147.5 cases/s combined |
| Run summary | 152.4 ms P95 over 20 requests for a 1,000-case run |
| Async import | 1,000 cases published in 284 ms |
| Fault recovery | Worker termination, Redis interruption and PostgreSQL interruption each recovered to 450 unique case records |
| Live Gemini | Two generation cases, about 906 ms mean generation latency. Two custom judgments and 100% exact match in this run |
| Judge calibration | Six of six synthetic labels matched, including one instruction-injection example |
| Local production mode | Fresh startup, health checks, migration, database backup/restore and restart persistence passed |

[Testing and performance](docs/TESTING.md) · [Benchmark data](docs/benchmark-api-results.json) · [Import data](docs/benchmark-import-job.json) · [Fault results](docs/resilience-results.json) · [Live results](docs/gemini-live-run.json) · [Calibration](docs/gemini-calibration.json)

## Security, trade-offs and roadmap

Passwords use Argon2. Session and scoped key values are hashed at rest. Access is checked server-side. The API applies request bounds and throttling, provider hosts are fixed, and credentials are injected server-side. Production mode rejects demo credentials and closes registration by default. See [security policy](SECURITY.md).

### Engineering decisions and trade-offs

| Challenge | Implementation and trade-off |
|---|---|
| Recover work after an interruption | PostgreSQL records work before dispatch. Redis delivery, late acknowledgements, and a periodic recovery sweep resume incomplete work. Advisory locks and guarded writes protect case records. External model calls may repeat. |
| Show import progress without publishing partial inputs | Imports commit validated case counts and publish the finished version atomically. A retry reparses its bounded source. |
| Compare runs with incomplete evidence | Compatible runs pair cases by identity. Missing scores are excluded from aggregates and may make release gates inconclusive. |
| Control spend | Request budgets reserve possible attempts up front. Monetary budgets depend on recorded estimates and can be exceeded by an in-flight call. |

### Known limitations and roadmap

External TLS and production-scale testing remain unverified. Browser bearer sessions use session storage, provider secrets are operator-scoped, and comparisons are buffered. Possible next steps include SQL-side reporting at higher volumes, tenant quotas and secret isolation, retention controls, and broader judge calibration. [Acceptance matrix](docs/ACCEPTANCE.md)

## Repository map

| Path | Contents |
|---|---|
| `apps/api` | REST API, workers, scoring, migrations and backend tests |
| `apps/web` | Workspace UI, generated API types and browser tests |
| `packages/sdk-python` | Python client, CLI and tests |
| `scripts`, `examples` | Offline demo, live validation, benchmark and fault scripts |
| `docs` | Architecture, verification evidence and screenshots |

[Portfolio context](PORTFOLIO_CONTEXT.md) · [Acceptance matrix](docs/ACCEPTANCE.md) · [Current status](STATUS.md) · [MIT license](LICENSE)
