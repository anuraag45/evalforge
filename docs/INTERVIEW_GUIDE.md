# Interview guide

EvalForge is an LLM evaluation workspace that treats model, prompt, rubric and dataset configuration as immutable experiment inputs. Its value is reproducibility, defensible scoring, and release decisions with explicit missing evidence. The offline fixture makes demonstrations repeatable; Gemini validates real inference separately.

## Five-minute demonstration
1. Start the stack with `docker compose up -d --build` and open http://localhost:13000. If there is no fixture demo, run `python scripts/demo.py`. Sign in with local demo credentials from README and select Evaluation lab.
2. On Overview, show the two 80-case fixture runs and 90% versus 60% exact match. Explain simulated model outputs and token prices; the same evaluation worker calculates scores.
3. On Datasets, open a version. Import two cases and show the persisted import job; inspect a failed import and the old immutable version.
4. On Experiments, show a run, scores and case evidence. Compare the two runs and inspect the paired delta and distribution. Demonstrate PASS/FAIL regression reports and export.
5. On RAG Evaluation and Agent Traces, inspect missing evidence and span timing. Switch to Gemini live validation if present. This contains two actual Gemini generations and rubric judgments. Show the measured live latency and the six-case calibration report. No external model call is required to replay the fixture demo.

## System architecture
Next.js renders the workspace and proxies authenticated requests to FastAPI. The Python SDK and CLI use the REST API directly. FastAPI validates DTOs and project membership before database access. PostgreSQL holds users, membership, projects, datasets/versions/cases, prompts/versions, provider configurations, rubric versions, experiment configurations/runs/results, metric results, baselines, policies, regression reports, traces/spans, audit records and import jobs.

Run creation commits the configuration and result placeholders before sending a Celery task through Redis. A PostgreSQL advisory lock per run serializes duplicate deliveries. The worker reserves request budget, concurrently evaluates a bounded batch, commits results per case and repeats. Celery uses late acknowledgements and a recovery sweep. A worker termination, Redis interruption or database disconnect leaves durable state for recovery; external inference itself is at least once. Import jobs validate bounded records and persist progress, then publish a version and terminal state atomically. On restart, an unfinished import reparses the stored input; it never publishes a partial version. Raw import content is cleared at completion/failure.

## Algorithms
- Exact match compares literal strings; normalized exact match applies Unicode NFKC, case folding and word tokenization. Token F1 uses multiset intersection: twice shared token count divided by total token count.
- Recall@K measures the fraction of expected relevant IDs in the first K results. Reciprocal rank uses the first relevant result. Citation precision and recall compare unique IDs against references. Tool accuracy matches expected name and applicable argument subset one-to-one.
- JSON Schema validates a parsed candidate. Invalid JSON is a measured failure, while missing content or schema is unavailable. Missing evidence yields null with a reason. Aggregation excludes null and reports sample count, mean, median and nearest-rank P95.
- Judge scoring sends untrusted candidate data as JSON, a versioned rubric as system instructions, and validates score in [0,1], nonempty evidence and explanation. A separate judge provider can evaluate fixture or live answers. Gemini requests structured JSON output; malformed responses are rejected/retried.
- Regression evaluates thresholds against snapshots. Incompatible data/metric settings or missing evidence yield INCONCLUSIVE. It never passes a gate because missing scores were treated as zero.

## Actual verification and performance
See [testing](TESTING.md), [fixture benchmark](benchmark-api-results.json), [CPU benchmark](benchmark-results.json), [Gemini calibration](gemini-calibration.json), [Gemini experiment](gemini-live-run.json) and [fault results](resilience-results.json). Six synthetic labelled calibration cases were scored correctly on this specific run, including a malicious candidate instruction; this tiny sample cannot establish general judge reliability. Two live Gemini cases achieved exact match 1.0 and custom rubric 1.0, with generation latency approximately 906 ms mean and 925 ms P95 (n=2). Configured free-tier prices produce zero estimated cost. The updated fixture benchmark ran 1,000 cases at 90.9 cases/s, two simultaneous 1,000-case runs at 147.5 cases/s combined, and measured API summary p95 at 152.4 ms. The fixture benchmark excludes internet-inference latency.

Challenges actually encountered: dependency audit found outdated Starlette/pytest and Vitest versions during initial implementation, requiring upgrades. Celery beat needed a writable schedule location under the non-root container user. The browser's select accessibility names exposed brittle locators. Database interruption produced an operational error, and the periodic sweep successfully resumed persisted work. User-facing provider errors are sanitized and classified. Tests found that terminal cancellation/budget runs retained PENDING cases; these now become SKIPPED and are excluded from scoring.

## 30 technical interview questions

1. **What problem does EvalForge solve?** It makes changes to prompts and models measurable with reproducible datasets, recorded configuration, score evidence and explicit regression thresholds.
2. **Why a modular monolith?** FastAPI modules and a separate worker cover API and execution isolation without network overhead or distributed schema ownership.
3. **What is PostgreSQL responsible for?** Durable authoritative state, snapshots, access scope, results, uniqueness and transaction boundaries; Redis is a broker, not the result authority.
4. **How do you ensure reproducibility?** Immutable dataset/prompt/rubric versions and a copied provider/pricing settings snapshot. External model behavior remains stochastic and can change.
5. **How are dataset edits handled?** A new version is created with copied cases and changes. Prior version IDs and case IDs used by existing runs are retained.
6. **How is rubric versioning implemented?** Each project/name gets a monotonically numbered immutable definition; run settings copy rubric criteria/guidance and identify the independent judge.
7. **How does asynchronous import work?** Store the bounded payload and job record, parse and persist incremental counts, then lock the parent dataset and atomically publish a new version and terminal job state.
8. **What if import validation fails?** The job records a row-specific sanitized error and clears its payload. No new partial dataset version is published.
9. **How do you ensure idempotency?** A unique run/case constraint and session advisory lock prevent duplicate result rows; terminal tasks exit immediately.
10. **Can a provider call happen twice?** Yes. A process could die after an external response but before commit. Results are deduplicated locally, but external billing cannot be guaranteed exactly once.
11. **How does the worker recover after restart?** Late acknowledgement requests redelivery; periodic Celery beat queries active PostgreSQL records and schedules them if messages were lost.
12. **What happened when Redis was interrupted?** The measured 450-case run completed with 450 unique results after the broker restored; the recovery sweep provides an independent requeue mechanism.
13. **What happened when PostgreSQL went offline?** The worker encountered a connection failure; after restart the recovery sweep resumed durable pending work. The verified run completed without duplicate records.
14. **How do you handle cancellation?** Lock the run and mark CANCEL_REQUESTED; the worker finishes in-flight batch, skips new cases, and finalizes CANCELLED.
15. **How is request budgeting implemented?** Reserve worst-case attempts per generation and judge before scheduling a case. Stop and mark remaining cases SKIPPED when insufficient.
16. **Can monetary cost exceed a budget?** In-flight external calls and retry charges can exceed the remaining estimated amount. Monetary-budget runs use one concurrent case and stop on unavailable cost.
17. **How do you benchmark throughput?** Use synthetic offline cases with actual database and Celery execution, separately measure CPU scoring and API response percentiles, and record the environment.
18. **How is token F1 calculated?** Multiset overlap with normalized tokens, handling both empty inputs as equal and one empty input as zero.
19. **What does null mean?** Required evidence is unavailable, a metric is inapplicable, or a judge failed. A genuine incorrect measured answer can score zero.
20. **How are latency statistics computed?** Provider wall-clock duration and nearest-rank P95 across available scored cases; reported sample count exposes missing measurements.
21. **How do you distinguish RAG retrieval and generation?** Recall/MRR measure document IDs and ranks; citation precision/recall and answer rubrics evaluate grounding and response correctness.
22. **How do you score tool calls?** Match expected name and applicable argument subset to actual calls one-to-one, penalizing missing and extra calls.
23. **What prevents prompt injection against the judge?** System rubric instructions separate untrusted JSON evidence, with structured output validation and a calibration case. That reduces risk rather than proving immunity.
24. **How did you validate a live judge?** Six labelled synthetic categories, actual Gemini calls, recorded evidence and exact agreement. The sample is small and requires future broader calibration.
25. **Why use bearer tokens?** Opaque random sessions/project keys are hashed at rest; explicit Authorization headers avoid ambient-cookie CSRF. XSS/token theft still needs mitigation.
26. **How are tenants isolated?** Every scoped object lookup checks project/workspace membership server-side, including versions, run IDs, keys, rubric versions and imports.
27. **How do you prevent SSRF?** Provider hosts are fixed, model identifiers are validated, redirects disabled, and external JSON Schema references rejected. No arbitrary user-provided endpoint request is made.
28. **What makes production mode safer?** Explicit non-demo DB credentials, HTTPS origin, private service ports, demo account disabled, bounded bodies, rate limiting, non-root API/web processes and secret-free images.
29. **How would you scale to large workloads?** Add SQL-side aggregates/pagination, per-project quotas, durable per-case reservations and dedicated worker scaling. Current per-run batches are intentionally simpler.
30. **What remains unverified?** External TLS, hosted deployment, extensive threat testing and large-scale multi-tenant operations. Judge calibration is too small for broad accuracy claims. OpenAI and Anthropic live calls are out of scope: owner has no budget for paid APIs. Gemini free tier is the supported live provider.

## Trade-offs and limitations
The fixture is deterministic by design and uses synthetic data. Token costs depend on configured pricing rather than a provider invoice. Real-provider latency varies. PostgreSQL transactions guarantee consistent records, not exactly-once external execution. Demo secrets are public local fixtures and production mode rejects the demo account and requires explicit private configuration. Browser authentication currently uses sessionStorage; XSS risk, retention, quotas and external TLS need deployment-specific controls. See [acceptance matrix](ACCEPTANCE.md) for the audited status.
