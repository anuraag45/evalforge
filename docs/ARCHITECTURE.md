# Architecture

```mermaid
flowchart LR
Browser --> Next[Next.js]
SDK --> API[FastAPI]
Next --> API
API --> DB[(PostgreSQL)]
API --> Redis[(Redis)]
Redis --> Worker[Celery]
Worker --> DB
Worker --> Providers[Provider adapters]
Worker --> Metrics[Metric registry]
```

The web server proxies authenticated REST requests. FastAPI validates schemas and checks workspace membership at every project boundary. Argon2 protects passwords and opaque random bearer tokens are persisted as hashes. Project-scoped keys cannot manage workspace membership or other projects.

## Execution
```mermaid
sequenceDiagram
 participant U as API caller
 participant A as FastAPI
 participant D as PostgreSQL
 participant Q as Redis
 participant W as Worker
 U->>A: Start run
 A->>D: Commit immutable config and pending cases
 A->>Q: Schedule run
 Q->>W: Deliver task
 W->>D: Acquire session advisory lock
 loop Pending cases
 W->>D: Reserve request budget and batch
 W->>W: Generate and score up to concurrency limit
 W->>D: Commit case results and metric evidence
 end
 W->>D: Finalize durable status
 U->>A: Poll run
 A->>D: Read persisted progress
```

Workers use a database advisory lock per run and a unique run/case result constraint. Celery uses late acknowledgement and a periodic recovery sweep. Request budgets reserve potential retries before execution. A crash can incur duplicate external inference, but result rows are never duplicated. Cancellation stops new batches, allowing current in-flight generation to finish. Cost-budget execution uses one case at a time and stops when recorded cost is exhausted or unavailable. Parallelism is bounded by run and model settings.

## Relationships
```mermaid
erDiagram
 USERS ||--o{ WORKSPACE_MEMBERSHIPS : joins
 WORKSPACES ||--o{ WORKSPACE_MEMBERSHIPS : grants
 WORKSPACES ||--o{ PROJECTS : owns
 USERS ||--o{ API_KEYS : creates
 PROJECTS ||--o{ API_KEYS : scopes
 PROJECTS ||--o{ DATASETS : has
 DATASETS ||--o{ DATASET_VERSIONS : snapshots
 DATASET_VERSIONS ||--o{ EVALUATION_CASES : contains
 PROJECTS ||--o{ PROVIDER_CONFIGS : configures
 PROJECTS ||--o{ PROMPT_TEMPLATES : has
 PROMPT_TEMPLATES ||--o{ PROMPT_VERSIONS : snapshots
 DATASET_VERSIONS ||--o{ EXPERIMENT_CONFIGS : references
 PROMPT_VERSIONS ||--o{ EXPERIMENT_CONFIGS : references
 PROJECTS ||--o{ EXPERIMENT_CONFIGS : owns
 EXPERIMENT_CONFIGS ||--o{ EVALUATION_RUNS : executes
 EVALUATION_RUNS ||--o{ CASE_RESULTS : produces
 EVALUATION_CASES ||--o{ CASE_RESULTS : evaluates
 CASE_RESULTS ||--o{ METRIC_RESULTS : scores
 EVALUATION_RUNS ||--o{ BASELINES : approves
 PROJECTS ||--o{ REGRESSION_POLICIES : defines
 REGRESSION_POLICIES ||--o{ REGRESSION_RESULTS : evaluates
 BASELINES ||--o{ REGRESSION_RESULTS : anchors
 EVALUATION_RUNS ||--o{ REGRESSION_RESULTS : candidate
 PROJECTS ||--o{ AGENT_TRACES : records
 AGENT_TRACES ||--o{ TRACE_SPANS : contains
 WORKSPACES ||--o{ AUDIT_EVENTS : records
```

Provider settings and pricing are copied into experiment configurations; immutable dataset and prompt IDs reconstruct the versions. Rubric version content and separate judge provider settings are copied into the configuration. Metrics define stable identifiers and a version, with null for unavailable evidence. Results include actual provider output, duration, usage and evidence. Judge outputs require a configured live model and structured validation. API aggregation and comparison remain authoritative.

For scale, move pagination and aggregation fully into SQL, split large jobs into per-case queue tasks, add durable external-call reservations, introduce scoped concurrency across projects and a more robust ingestion pipeline.

## Import jobs and customizable rubrics
Persist import source and bounded job state in PostgreSQL, schedule with Celery, validate each record, commit progress every 50 cases, clear source on terminal state. A separate advisory lock per import protects duplicate delivery. The final database transaction creates the immutable version, publishes cases and sets terminal status. Recovery sweep also schedules queued/running imports. Rubric versions are project scoped and numbered under a project lock. A custom score is keyed by the immutable rubric ID, with a score in the 0–1 range and structured evidence.
