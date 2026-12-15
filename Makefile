.PHONY: api worker web test lint docker-up docker-down

api:
	cd apps/api && uvicorn docflow_api.main:app --reload --port 8003

worker:
	cd apps/worker && arq docflow_worker.main.WorkerSettings

web:
	cd apps/web && npm run dev

test:
	pytest -v

lint:
	ruff check packages apps

docker-up:
	docker compose up --build -d

docker-down:
	docker compose down
