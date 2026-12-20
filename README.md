# EvalForge

EvalForge is a developer-first workspace for LLM evaluation, RAG benchmarking, AI-agent tracing, and automated regression gates. It runs locally with a deterministic fixture provider and supports live Gemini, OpenAI, and Anthropic adapters.

**License:** MIT · **Verification:** local Docker and browser workflows · **Hosted CI:** unverified

## Why EvalForge

Prompt and model changes can improve average quality while breaking particular cases, increasing latency, or weakening grounding. EvalForge records the inputs, outputs, and scoring evidence behind each run so a team can reproduce the comparison and decide whether to release.

It’s designed for LLM application engineers, RAG developers, and platform or QA teams. Use it to evaluate prompt changes against a fixed dataset, compare model configurations, investigate retrieval and citation failures, inspect agent tool calls, or enforce a baseline in CI.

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

EvalForge preserves configurations and scoring evidence with each run. An unavailable score stays null, and a skipped case remains distinguishable from a failed or scored case. The offline fixture exercises the same worker and persistence path as live inference.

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

PostgreSQL owns workspaces, projects, immutable dataset and prompt versions, rubric versions, experiment configurations, case and metric results, import state, traces, and release gates. Redis transports work. The five Compose services are web, API, database, Redis, and worker.

1. The API checks project access and commits an immutable configuration and pending cases before dispatch.
2. A worker takes a PostgreSQL advisory lock for the run, reserves request budget, and executes a bounded batch.
3. Provider responses and metric evidence commit per case. The UI polls persisted progress.
4. Cancellation halts new batches. In-flight work can finish, and unexecuted cases become skipped.
5. Late acknowledgements and a periodic database sweep recover interrupted runs. Unique case-result constraints and conditional writes protect recorded results. External inference can repeat after a crash.

Dataset edits publish new versions. Imports persist progress during validation and publish the dataset version atomically. Runs retain dataset and prompt version IDs and copy provider, pricing, and judge settings. See the [schema and execution diagrams](docs/ARCHITECTURE.md) and [design decisions](docs/DECISIONS.md).

## Evaluation methodology

| Provider | Verification |
|---|---|
| Deterministic fixture | Full offline runs, scoring, release gates, and fault tests |
| Gemini | Live generation and structured judging with Gemini 3.5 Flash-Lite |
| OpenAI and Anthropic | Controlled adapter responses. Live calls require credentials |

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
| Tool accuracy | One-to-one name and argument matches divided by the larger of expected and observed call counts |
| Latency | Provider adapter wall-clock duration |
| Tokens | Reported input plus output tokens when available |
| Estimated cost | Weighted token counts using the snapshotted per-million-token prices |

RAG evaluation separates retrieval quality (recall and reciprocal rank) from answer grounding and citation quality. Agent traces show parent/child spans and timestamp-offset duration bars, with token counts, errors, retries and expected tool-call checks. See [metric edge cases](docs/EVALUATION_METRICS.md).

The six built-in judge rubrics cover answer relevance, groundedness, reference consistency, context utilization, response completeness, and task completion. Custom rubrics combine criteria and scoring guidance in immutable numbered versions. Candidate content is passed as untrusted data. Responses are validated for a score in [0, 1], evidence and explanation. Structured output and instruction isolation reduce some risks, and judge results remain probabilistic.

## Run locally

Requires Docker Compose and Python 3.12+ for scripts. Node.js 24 is used for local frontend development and tests.

```sh
docker compose up -d --build --wait
python -m venv .venv
# Activate .venv using your shell, then:
python -m pip install -r apps/api/requirements.txt -e packages/sdk-python
python scripts/demo.py
```

Open [localhost:13000](http://localhost:13000). Sign in as `demo@evalforge.local` with `EvalForge-demo-local-2026`. This synthetic local demo creates two 80-case fixture runs with 90% and 60% exact match and both passing and failing gates. The [five-minute interview guide](docs/INTERVIEW_GUIDE.md) covers datasets, results, release decisions and traces.

For Gemini, set `GEMINI_API_KEY` privately on the server before recreating the API and worker. Add a Gemini model configuration, choose a small request budget, and use synthetic cases. Run `python scripts/live_gemini_demo.py` to reproduce the local validation. Provider eligibility and rates depend on the account and model. The app records configured prices, while billing is handled by the provider.

For private deployment, use `docker compose -f compose.yml -f compose.production.yml up -d --build --wait` after setting strong database credentials and an HTTPS origin. See [deployment, backups and configuration](docs/DEPLOYMENT.md).

## API, SDK and CI

The local API reference is at [localhost:18090/docs](http://localhost:18090/docs). Read the [API guide](docs/API.md) or use the [OpenAPI schema](docs/openapi.json).

Create a project API key and set `EVALFORGE_API_KEY` and `EVALFORGE_PROJECT_ID` privately:

```python
import os
from evalforge import EvalForgeClient

with EvalForgeClient("http://localhost:18090", os.environ["EVALFORGE_API_KEY"],
                     os.environ["EVALFORGE_PROJECT_ID"]) as client:
    for dataset in client.datasets.list():
        print(dataset["name"], dataset["id"])
```

```sh
evalforge datasets list
evalforge experiments status RUN_ID
evalforge regression check BASELINE_ID POLICY_ID CANDIDATE_ID
```

Regression checks use an approved baseline and threshold policy. Missing measurements or incompatible configurations can yield INCONCLUSIVE. The CLI exits 0 for PASS and 1 for FAIL or INCONCLUSIVE. Request or configuration errors exit 2. See the [CI workflow](.github/workflows/ci.yml) and [deliberately failing release gate](.github/workflows/regression-example.yml).

## Recorded verification

These measurements use synthetic cases on one local Docker environment.

| Check | Observed result |
|---|---|
| Backend | 32 passing tests, 87% statement coverage |
| Browser, SDK and frontend | Four Playwright workflows, one SDK test and one frontend unit test passed. Lint, strict typecheck and production build passed |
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

The engineering challenges were recovering queue work without duplicating results, publishing imports atomically, and preserving the distinction between failed, skipped and unavailable evidence. Advisory locks and database constraints favor a simple deployment model. Budgets and database writes do not provide exactly-once external billing. The product uses browser session storage, operator-level provider secrets, and buffered comparisons. Larger-scale pagination, tenant quotas, retention, and broader judge calibration remain useful next steps. Hosted CI, external TLS, production-scale testing and live OpenAI/Anthropic inference remain unverified.

## Repository map

| Path | Contents |
|---|---|
| `apps/api` | REST API, workers, scoring, migrations and backend tests |
| `apps/web` | Workspace UI, generated API types and browser tests |
| `packages/sdk-python` | Python client, CLI and tests |
| `scripts`, `examples` | Offline demo, live validation, benchmark and fault scripts |
| `docs` | Architecture, verification evidence and screenshots |

[Portfolio context](PORTFOLIO_CONTEXT.md) · [Acceptance matrix](docs/ACCEPTANCE.md) · [Current status](STATUS.md) · [MIT license](LICENSE)
