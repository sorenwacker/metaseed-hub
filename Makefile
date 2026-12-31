.PHONY: dev next test lint stylesheet docs clean up down db-migrate db-wait setup-keycloak reset tutorial-screenshots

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

# The tutorial walks against a throwaway stack of their own (Docker, ports
# 17432/17379/17080, the hub on :7001), saving their screenshots into
# docs/images/tutorials; the stack is removed afterwards. Stop `make dev`
# first (docs/developer/contributing.md, Tutorial screenshots).
tutorial-screenshots:
	uv run --all-extras python scripts/tutorial_stack.py

# The hub on :7001 with metaseed's unreleased main from METASEED_DIR, in a
# container, against the running development stack (`make up` first). The
# metaseed wheels are built as a release builds them; the browser tests then
# run against it as against `make dev` (docs/developer/contributing.md).
METASEED_DIR ?= ../metaseed
next: db-wait
	WHEELS=$$(mktemp -d) && cd $(METASEED_DIR) && uv build --all-packages --wheel -o $$WHEELS \
		&& cd $(CURDIR) && docker build -f docker/hub-next.Dockerfile -t metaseed-hub-next \
		--build-context wheels=$$WHEELS \
		--build-arg HUB_VERSION=$$(uvx --from setuptools-scm python -m setuptools_scm) .
	docker run --rm --name metaseed-hub-next --env-file .env \
		--add-host host.docker.internal:host-gateway -p 127.0.0.1:7001:7001 metaseed-hub-next

test:
	uv run pytest -m "not selenium"

lint:
	uv run ruff check src tests
	uv run mypy src

stylesheet: ## Write each hub.css part's content hash into its import in hub.css
	uv run python scripts/stamp_stylesheet.py || true

docs:
	uv run mkdocs serve

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
