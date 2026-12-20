setup:
	docker compose build
dev:
	docker compose up -d --build
demo:
	python scripts/demo.py
test:
	docker compose run --rm api pytest -q
lint:
	docker compose run --rm api ruff check .
benchmark:
	PYTHONPATH=apps/api python scripts/benchmark.py
down:
	docker compose down
