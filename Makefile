.PHONY: help up down logs backend frontend worker test lint migrate

help:
	@echo "AI EvalOps - Unified LLM Evaluation and Reliability Platform"
	@echo "  make up        - Start base Docker Compose stack"
	@echo "  make down      - Stop Docker Compose stack"
	@echo "  make backend   - Run FastAPI backend locally"
	@echo "  make frontend  - Run Next.js frontend locally"
	@echo "  make worker    - Run Celery worker locally"
	@echo "  make migrate   - Run Alembic database migrations"
	@echo "  make test      - Run Pytest suite"
	@echo "  make lint      - Run Ruff and ESLint"

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f

backend:
	.venv/Scripts/uvicorn app.main:app --app-dir apps/backend --reload --host 0.0.0.0 --port 8000

frontend:
	cd apps/frontend && pnpm dev

worker:
	celery -A workers.celery_app worker --loglevel=info

migrate:
	cd apps/backend && ../../.venv/Scripts/alembic upgrade head

test:
	.venv/Scripts/pytest tests/unit tests/integration -v

lint:
	.venv/Scripts/ruff check apps/backend packages workers tests
	cd apps/frontend && pnpm lint
