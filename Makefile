.PHONY: up down logs seed test test-backend test-frontend e2e lint build local-demo backup

up:            ## Lance la pile complète (PostgreSQL, API, worker, web) sur http://localhost:8080
	@test -f .env || cp .env.example .env
	docker compose -f infra/compose.yaml --env-file .env up --build -d
down:
	docker compose -f infra/compose.yaml down
logs:
	docker compose -f infra/compose.yaml logs -f --tail=100
seed:          ## Charge les données de démonstration synthétiques
	docker compose -f infra/compose.yaml exec api python -m app.cli seed-demo
test: test-backend test-frontend
test-backend:  ## Tests backend (PostgreSQL éphémère via pgserver, ou PAYTRACK_TEST_DATABASE_URL)
	cd backend && python -m pytest --cov=app --cov-report=term-missing
test-frontend:
	cd frontend && npm test && npm run typecheck
e2e:           ## Parcours complet dans Chromium (API :8000 et frontend :5173 démarrés)
	python -m pytest e2e -q
lint:
	cd backend && ruff check app tests scripts
local-demo:    ## Sans Docker : PostgreSQL embarqué + données de démo + API sur :8000
	cd backend && python scripts/run_local_demo.py
backup:
	bash ops/backup.sh
