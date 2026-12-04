# FILE:                  Makefile
# PURPOSE:               Developer command shortcuts for starting local Docker stack, migrating, seeding, testing, linting, and exporting OpenAPI.
# FEATURES:              Platform local-first DX, OpenAPI export for Web App
# TECH:                  GNU Make wrapping `docker compose`, `alembic`, `pytest`, `ruff`, and Python CLI scripts.
# CONTENTS TO IMPLEMENT:
#   - `.PHONY` declaration for all targets
#   - `up`: run `docker compose up --build -d`
#   - `down`: run `docker compose down`
#   - `logs`: stream logs via `docker compose logs -f backend`
#   - `migrate`: run `docker compose exec backend alembic upgrade head`
#   - `seed`: run `docker compose exec backend python -m scripts.seed_db`
#   - `test`: run `docker compose exec backend pytest`
#   - `lint`: run `docker compose exec backend ruff check .`
#   - `openapi`: run `docker compose exec backend python -m scripts.export_openapi`
# INPUTS:                Local `.env` and `docker-compose.yml`.
# OUTPUTS:               Standardized local container lifecycle, DB setup, quality checks, and `backend/openapi.yaml`.
# CONNECTS TO:           docker-compose.yml, backend/pyproject.toml, backend/scripts/seed_db.py, backend/scripts/export_openapi.py.
# DATA NOTES:            All commands assume zero paid cloud dependencies are required for local boot.
# GOTCHAS:               Use tab indentation (not spaces) for Makefile recipe lines; ensure `migrate` runs after DB healthcheck passes.
# TODO:                  1) Define `.PHONY` targets `up`, `down`, `logs`, `migrate`, `seed`, `test`, `lint`, `openapi`
#                        2) Ensure `up` waits cleanly or documents checking `logs` for Alembic completion.

.PHONY: up down logs migrate seed test lint openapi

up:
	docker compose up --build -d
	@echo "Stack started. Run 'make logs' to verify Alembic migrations and backend startup."

down:
	docker compose down

logs:
	docker compose logs -f backend

migrate:
	docker compose exec backend alembic upgrade head

seed:
	docker compose exec backend python -m scripts.seed_db

test:
	docker compose exec backend pytest

lint:
	docker compose exec backend ruff check .

openapi:
	docker compose exec backend python -m scripts.export_openapi

