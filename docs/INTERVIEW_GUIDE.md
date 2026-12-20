# Interview demonstration
EvalForge addresses quality regressions when changing model or prompt settings. It persists immutable evaluation snapshots, executes requests via Celery, and scores actual responses using registered metrics. PostgreSQL owns authoritative scores and progress.

Five-minute demo
1. Sign in with local demo credentials after running scripts/demo.py.
2. Open Overview, then Datasets and inspect the version of 80 support cases.
3. Inspect precision and economy fixture experiments. The fixture responses are simulated; scoring and persistence are real.
4. Inspect per-case evidence and compare runs. The demo has 90% and 60% exact match.
5. Open Regressions to see the passing and failing release gates; export a report.
6. Inspect RAG and agent trace records.

Technical discussion: Why immutable snapshots? Why null for missing evidence? How does PostgreSQL advisory locking interact with late acknowledgment? How do request reservations prevent retry oversubscription? How do cross-project checks prevent BOLA? How does a worker resume after a crash? How would case-level distributed work improve throughput? What limits remain for judge evaluation and leakage protection?

Measured local fixture run: 1,000 cases, concurrency four, about 7.78 seconds overall and 128.5 cases/second. The deterministic token-F1 benchmark reached 58,145 cases/second for 10,000 cases; these results measure different scopes and cannot be compared directly. See the benchmark JSON files.
