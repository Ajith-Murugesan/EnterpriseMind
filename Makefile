.PHONY: backend-dev backend-migrate backend-test frontend-dev frontend-test frontend-build lint compose-up compose-down

backend-dev:
	cd backend && .venv/bin/uvicorn app.main:app --reload

backend-migrate:
	cd backend && .venv/bin/alembic upgrade head

backend-test:
	cd backend && .venv/bin/pytest

frontend-dev:
	cd frontend && npm run dev

frontend-test:
	cd frontend && npm test

frontend-build:
	cd frontend && npm run build

lint:
	cd backend && .venv/bin/ruff check .
	cd frontend && npm run lint

compose-up:
	docker compose up --build

compose-down:
	docker compose down

