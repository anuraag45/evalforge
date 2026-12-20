# Architectural decisions
- A modular FastAPI service and Celery worker share PostgreSQL schemas. This limits operational overhead.
- Server-side environment variables or mounted secret files supply provider credentials. The browser receives model configuration and evaluation results.
- Fixture providers exercise the identical worker and scoring path as live providers.
- PostgreSQL row locks and durable result identifiers control duplicate tasks. External inference is at-least-once if a worker dies during a request.
## Dependency compatibility
Pinned dependencies were resolved using pip and npm tooling and verified with container builds. References consulted: FastAPI release notes (https://fastapi.tiangolo.com/release-notes/), SQLAlchemy PostgreSQL dialect (https://docs.sqlalchemy.org/en/20/dialects/postgresql.html), Celery task acknowledgment behavior (https://docs.celeryq.dev/en/stable/userguide/tasks.html), and Next.js installation/runtime requirements (https://nextjs.org/docs/app/getting-started/installation).
