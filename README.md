# EvalForge
Measure, compare and improve AI systems before deployment.

EvalForge is a local-first evaluation workspace for model and prompt experiments, deterministic scoring, RAG and agent trace inspection, and regression gates. It includes a FastAPI backend, PostgreSQL, Redis/Celery, Next.js, and an installable Python SDK and CLI.

## Quick start
Requires Docker Compose and Python 3.11+.

```powershell
docker compose up -d --build
py -m venv .venv
.venv\Scripts\python -m pip install -r apps/api/requirements.txt -e packages/sdk-python
.venv\Scripts\python scripts/demo.py
```

Open http://localhost:13000. Sign in as demo@evalforge.local with password EvalForge-demo-local-2026. The public demo credentials are only for the local fixture environment. OpenAPI is at http://localhost:18090/docs.

The demo imports 80 synthetic evaluation cases, creates immutable dataset and prompt versions, runs two fixture models, records PASS and FAIL gates, and imports RAG and agent traces. Model output, token counts and configured prices are simulated; evaluations, scoring and persistence are executed by the same real pipeline used for live adapters.

## Screenshots

![Overview](docs/overview.png)

![Regression center](docs/regressions.png)

![Live Gemini evaluation](docs/gemini-live.png)

[RAG evidence](docs/rag-evidence.png) · [Agent trace](docs/agent-trace.png) · [Mobile dark theme](docs/mobile-dark.png)

## Production-mode verification

See [acceptance matrix](docs/ACCEPTANCE.md) and [deployment guide](docs/DEPLOYMENT.md). A production overlay, isolated backup/restore test, controlled worker/broker/database fault tests and four browser workflows are included.

## Gemini

Set GEMINI_API_KEY privately in the shell before Compose startup. In Models, add a Gemini provider using model gemini-3.5-flash-lite, configured free-tier token prices, and a small request budget. Custom rubrics are created in Prompts and selected during the experiment wizard; an independent judge provider can be chosen. Use `python scripts/live_gemini_demo.py` for a small synthetic worker-backed validation. The existing local demo has a Gemini live validation project with real results.

## Architecture
See [Architecture](docs/ARCHITECTURE.md), [Decision log](docs/DECISIONS.md), and [Metric definitions](docs/EVALUATION_METRICS.md).

## SDK and CLI
Create a project API key in Settings, then set EVALFORGE_API_KEY and EVALFORGE_PROJECT_ID in your shell. Never commit or print a live key.

```powershell
.venv\Scripts\evalforge datasets list
.venv\Scripts\evalforge experiments status RUN_ID
.venv\Scripts\evalforge regression check BASELINE_ID POLICY_ID CANDIDATE_ID
```

A failing or inconclusive regression returns exit code 1. A request or configuration error returns exit code 2.
See [SDK example](examples/sdk_example.py), [API guide](docs/API.md), [Testing](docs/TESTING.md), [Deployment](docs/DEPLOYMENT.md) and [Interview guide](docs/INTERVIEW_GUIDE.md).

## Verification and limitations
See [Status](STATUS.md) for the current acceptance audit. Runs use bounded concurrent case batches and a dedicated database lock per run. Request budgets reserve worst-case retry attempts. Monetary budget checks are made between cases, so individual in-flight requests may exceed the remaining budget. Live provider output cannot be made fully reproducible. Gemini live inference and custom rubric scoring were verified with the supplied free-tier key. OpenAI/Anthropic live calls remain unverified without keys. Some frontend workflows use raw evidence views. Production security and performance require further validation.

## License
MIT.
