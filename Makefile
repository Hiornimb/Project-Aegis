.PHONY: help install migrate migrate-rev seed run docker-up docker-down docker-logs deploy-k8s deploy-k8s-dry sdk-install sdk-build sdk-check demo-agent test test-integration test-week3 dashboard-install dashboard-dev dashboard-build dashboard-check lint clean

PYTHON ?= python
PIP ?= pip

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-18s\033[0m %s\n", $$1, $$2}'

install: ## Install Python + Node dependencies (backend + sdk-wrapper + demo-agents + dashboard-ui)
	$(PIP) install -r backend/requirements.txt
	cd sdk-wrapper && npm install
	cd demo-agents && npm install
	cd dashboard-ui && npm install

migrate: ## Run Alembic migrations
	cd backend && alembic upgrade head

migrate-rev: ## Create a new Alembic revision (usage: make migrate-rev MSG="init")
	cd backend && alembic revision --autogenerate -m "$(MSG)"

seed: ## Seed default governance policies
	cd backend && python -m scripts.seed_policies

run: ## Start backend with uvicorn
	cd backend && uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

docker-up: ## Start docker-compose stack (postgres + backend + dashboard-ui)
	docker-compose up -d --build

docker-down: ## Stop docker-compose stack
	docker-compose down

docker-logs: ## Tail docker-compose logs
	docker-compose logs -f

deploy-k8s: ## Apply Kubernetes manifests
	kubectl apply -f kubernetes/postgres/
	kubectl apply -f kubernetes/backend/
	kubectl apply -f kubernetes/k8s-aibom/

deploy-k8s-dry: ## Dry-run apply Kubernetes manifests
	kubectl apply --dry-run=client -f kubernetes/postgres/
	kubectl apply --dry-run=client -f kubernetes/backend/
	kubectl apply --dry-run=client -f kubernetes/k8s-aibom/

sdk-install: ## Install SDK wrapper dependencies
	cd sdk-wrapper && npm install
	cd demo-agents && npm install

sdk-build: ## Compile TypeScript SDK wrapper
	cd sdk-wrapper && npm run build

sdk-check: ## Type-check TypeScript (no emit)
	cd sdk-wrapper && npx tsc --noEmit
	cd demo-agents && npx tsc --noEmit

demo-agent: ## Run the demo LangChain agent (requires backend at AEGIS_BACKEND_URL)
	cd demo-agents && npm start

dashboard-install: ## Install dashboard-ui dependencies
	cd dashboard-ui && npm install

dashboard-dev: ## Start the dashboard-ui Vite dev server (port 5173)
	cd dashboard-ui && npm run dev

dashboard-build: ## Build the dashboard-ui production bundle
	cd dashboard-ui && npm run build

dashboard-check: ## Type-check the dashboard-ui
	cd dashboard-ui && npm run check

test: ## Run all backend tests
	cd backend && pytest -v

test-integration: ## Run Week 2 integration tests
	cd backend && pytest tests/test_integration.py -v

test-week3: ## Run Week 3 integration tests (audit chain, WS sync, dashboard, alerts)
	cd backend && pytest tests/test_week3.py -v

lint: ## Lint backend
	cd backend && ruff check src scripts tests

clean: ## Remove build artifacts
	rm -rf sdk-wrapper/dist sdk-wrapper/node_modules
	rm -rf demo-agents/node_modules
	rm -rf dashboard-ui/dist dashboard-ui/node_modules
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
