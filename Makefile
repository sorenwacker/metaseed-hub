.PHONY: dev test lint docs clean up down db-migrate db-wait setup-keycloak reset

up:
	docker compose up -d
	@$(MAKE) db-wait
	@$(MAKE) setup-keycloak

down:
	docker compose down

reset:
	docker compose down -v
	@echo "Volumes cleared. Run 'make dev' to restart with fresh data."

db-wait:
	@echo "Waiting for PostgreSQL..."
	@until docker exec metaseed-postgres-dev pg_isready -U metaseed -d metaseed_hub > /dev/null 2>&1; do sleep 1; done
	@echo "PostgreSQL is ready"

setup-keycloak:
	@echo "Waiting for Keycloak..."
	@until curl -s http://localhost:7080/health/ready > /dev/null 2>&1; do sleep 2; done
	@echo "Keycloak is ready"
	uv run python scripts/setup_keycloak.py

db-migrate: db-wait
	uv run alembic upgrade head
	uv run alembic check

dev: up db-migrate
	# --reload-dir scopes the watcher to the source: a restart on a test edit
	# cut a running background job short mid-test. 127.0.0.1 because the
	# development SECRET_KEY is public (docs/developer/architecture.md).
	uv run uvicorn metaseed_hub.main:app --reload --reload-dir src --host 127.0.0.1 --port 7001

test:
	uv run pytest -m "not selenium"

lint:
	uv run ruff check src tests
	uv run mypy src

docs:
	uv run mkdocs serve

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
