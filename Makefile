setup:
	docker compose build
dev:
	docker compose up -d --build
demo:
	python scripts/demo.py
test:
	docker compose run --rm --volume .:/workspace:ro --workdir /workspace/apps/api --env PYTHONPATH=/workspace/apps/api api pytest -q -o cache_dir=/tmp/evalforge-pytest-cache
lint:
	docker compose run --rm api ruff check .
benchmark:
	PYTHONPATH=apps/api python scripts/benchmark.py
down:
	docker compose down
