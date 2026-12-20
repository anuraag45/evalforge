# Deployment
Docker Compose defines PostgreSQL 17, Redis 7, API, Celery worker and Next.js. Ports are bound to loopback for local use. Run docker compose up -d --build. API startup invokes alembic upgrade head. The worker periodically discovers active runs to recover a lost queue submission.

Use POSTGRES_PASSWORD for the Compose database and OPENAI_API_KEY/ANTHROPIC_API_KEY for optional providers. Local defaults are public demo values. Use a private environment file and random credentials in deployment. API authentication, database and Redis should be behind private networks. Terminate TLS at a reverse proxy, set exact web origin, enforce body and rate limits, and restrict registration.

/health is liveness; /ready checks database and Redis. Use docker compose logs for operations. Back up PostgreSQL with pg_dump and restore into a separate test database using pg_restore before upgrades. Back up Redis append-only state or allow active run recovery from PostgreSQL. Scale workers across runs; each run processes bounded concurrent batches. Monitor provider request costs and worker queues. Establish retention and deletion policies before collecting sensitive traces.
