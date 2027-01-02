COMPOSE := docker compose
TOOLS := $(COMPOSE) --profile tools run --rm --no-deps validator
PYTHON := /app/.venv/bin/python
WEB_IMAGE := node:24.22.3-bookworm-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530
OPENSPEC_VERSION := 1.13.1
WEB := docker run --rm -v "$(CURDIR)/web:/app" -w /app $(WEB_IMAGE)
TRIVY_IMAGE := aquasec/trivy@sha256:8f6bb947dbc528902e11f2f5be52f7b519f6a39d5d148f41166f2040499768fb
TRIVY_CACHE_DIR ?= $(HOME)/.cache/trivy

.PHONY: setup up down status spec format lint typecheck security unit integration build web docs validate

setup:
	@set -eu; \
	if [ ! -f .env ]; then cp .env.example .env; fi; \
	for key in DB_ADMIN_PASSWORD DB_API_PASSWORD DB_SEARCH_PASSWORD DB_PROJECTOR_PASSWORD DB_MODEL_PASSWORD DB_MIGRATION_PASSWORD DB_FIXTURE_PASSWORD; do \
	  if ! grep -q "^$$key=." .env; then \
	    secret=$$(python3 -c 'import secrets; print(secrets.token_hex(32))'); \
	    if grep -q "^$$key=" .env; then \
	      sed -i "s/^$$key=$$/$$key=$$secret/" .env; \
	    else \
	      printf '%s=%s\n' "$$key" "$$secret" >> .env; \
	    fi; \
	  fi; \
	done
	@$(COMPOSE) config --quiet
	@$(COMPOSE) --profile tools build validator
	@$(COMPOSE) build api worker migrate web

up:
	@$(COMPOSE) up -d --wait --wait-timeout 90 db api worker web

down:
	@$(COMPOSE) down

status:
	@$(COMPOSE) ps

spec:
	@if command -v node >/dev/null 2>&1 && command -v openspec >/dev/null 2>&1; then \
	  openspec validate --specs --strict && openspec validate --changes --strict; \
	elif command -v docker >/dev/null 2>&1; then \
	  docker run --rm --mount type=bind,src="$(CURDIR)",dst=/work,readonly -w /work -e OPENSPEC_TELEMETRY=0 $(WEB_IMAGE) \
	    sh -lc 'npm install --global @fission-ai/openspec@$(OPENSPEC_VERSION) >/dev/null && openspec validate --specs --strict && openspec validate --changes --strict'; \
	elif command -v cmd.exe >/dev/null 2>&1; then \
	  cmd.exe /c "openspec validate --specs --strict && openspec validate --changes --strict"; \
	else \
	  echo 'Install Node.js and OpenSpec CLI, or expose Windows OpenSpec through cmd.exe.' >&2; exit 127; \
	fi

format:
	@$(TOOLS) /app/.venv/bin/ruff format /workspace/backend/src /workspace/backend/tests /workspace/scripts /workspace/backend/prepare_history.py
	@$(WEB) sh -c 'npm ci && npm run format'

lint:
	@$(TOOLS) /app/.venv/bin/ruff check --cache-dir /tmp/ruff-cache /workspace/backend/src /workspace/backend/sec_news /workspace/backend/tests /workspace/scripts /workspace/backend/prepare_history.py
	@$(TOOLS) /app/.venv/bin/ruff format --check --cache-dir /tmp/ruff-cache /workspace/backend/src /workspace/backend/sec_news /workspace/backend/tests /workspace/scripts /workspace/backend/prepare_history.py
	@$(TOOLS) /app/.venv/bin/lint-imports --cache-dir /tmp/import-linter-cache
	@$(COMPOSE) build web

typecheck:
	@$(TOOLS) /app/.venv/bin/mypy --cache-dir /tmp/mypy-cache /workspace/backend/src /workspace/backend/sec_news /workspace/scripts /workspace/backend/prepare_history.py
	@$(COMPOSE) build web

security:
	@mkdir -p "$(TRIVY_CACHE_DIR)"
	@docker run --rm -v "$(CURDIR):/work:ro" -v "$(TRIVY_CACHE_DIR):/root/.cache/trivy" -w /work $(TRIVY_IMAGE) fs --config /work/trivy.yaml --scanners vuln,secret --ignore-unfixed --severity HIGH,CRITICAL --exit-code 1 --quiet /work

unit:
	@$(TOOLS) $(PYTHON) -m pytest tests/unit -q -p no:cacheprovider

integration:
	@$(COMPOSE) --profile tools run --rm validator /app/.venv/bin/python -m pytest tests/integration -q -p no:cacheprovider

build:
	@$(COMPOSE) --profile sentiment build api worker migrate web sentiment model-worker

web:
	@$(COMPOSE) up -d --build --wait --wait-timeout 90 web
	@curl -fsS "$${WEB_SMOKE_URL:-http://$${HOST_BIND_IP:-127.0.0.1}:4173/}" > /dev/null

docs:
	@$(COMPOSE) --profile tools run --rm --no-deps \
	  --volume "$(CURDIR)/web:/workspace/web:ro" \
	  validator $(PYTHON) /workspace/scripts/check_docs.py --root /workspace

validate:
	@$(MAKE) spec
	@$(MAKE) lint
	@$(MAKE) typecheck
	@$(MAKE) security
	@$(MAKE) unit
	@$(MAKE) integration
	@$(MAKE) build
	@$(MAKE) web
	@$(MAKE) docs
