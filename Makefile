.PHONY: setup lint test api up down seed smoke

setup:
	uv sync --locked

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy .

# The tests use a database of their own
test:
	docker compose up --wait postgres
	uv run pytest

api:
	docker compose up --wait postgres
	uv run uvicorn app.main:app --reload --reload-dir app --no-access-log

up:
	docker compose up --build --wait
	docker compose exec ollama sh -c 'ollama pull "$$OLLAMA_MODEL"'

down:
	docker compose down

seed:
	docker compose exec api python -m app.db.seed

# Needs a running stack with the sample documents: make up seed
smoke:
	uv run pytest tests/smoke.py
