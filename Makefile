.PHONY: up down dev test lint
up:
	docker compose up --build
down:
	docker compose down
dev:
	uvicorn app.main:app --reload --port 8090
test:
	pytest -q
lint:
	ruff check .
