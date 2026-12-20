# EvalForge engineering conventions
- Python 3.12+ and TypeScript strict. PostgreSQL is authoritative; use Alembic migrations.
- Scope protected resources by project membership. Never persist raw credentials. Validate inputs.
- Runs store immutable version references and settings. Null denotes unavailable metrics.
- Test changes, record verified results in STATUS.md, and use local fixture demos. Do not publish or push without authorization.