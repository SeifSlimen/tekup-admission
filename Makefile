.PHONY: help up down logs clean test lint build push

# Default target
help:
	@echo "TEKUP Admission System - Development Commands"
	@echo ""
	@echo "Usage: make [target]"
	@echo ""
	@echo "Targets:"
	@echo "  up          Start all services in detached mode"
	@echo "  up-build    Start all services and rebuild images"
	@echo "  down        Stop all services"
	@echo "  restart     Restart all services"
	@echo "  logs        Follow logs for all services"
	@echo "  logs-api    Follow logs for API service"
	@echo "  logs-ai     Follow logs for AI Worker service"
	@echo "  logs-front  Follow logs for Frontend service"
	@echo "  ps          Show running containers"
	@echo "  clean       Stop and remove all containers, volumes, and images"
	@echo "  test        Run all tests"
	@echo "  test-api    Run API tests"
	@echo "  test-front  Run Frontend tests"
	@echo "  lint        Run linters on all code"
	@echo "  lint-fix    Run linters and fix issues"
	@echo "  build       Build all Docker images"
	@echo "  shell-api   Open shell in API container"
	@echo "  shell-ai    Open shell in AI Worker container"
	@echo "  db          Open PostgreSQL shell"
	@echo "  redis       Open Redis CLI"
	@echo "  migrate     Run database migrations"
	@echo "  seed        Seed database with sample data"

# Docker Compose commands
up:
	docker compose up -d
	@echo ""
	@echo "Services started! Access them at:"
	@echo "  Frontend:      http://localhost:3000"
	@echo "  API Docs:      http://localhost:8000/docs"
	@echo "  Keycloak:      http://localhost:8080"
	@echo "  MinIO Console: http://localhost:9001"

up-build:
	docker compose up -d --build

down:
	docker compose down

restart:
	docker compose restart

logs:
	docker compose logs -f

logs-api:
	docker compose logs -f api

logs-ai:
	docker compose logs -f ai-worker

logs-front:
	docker compose logs -f frontend

ps:
	docker compose ps

# Cleanup
clean:
	docker compose down -v --rmi local --remove-orphans
	@echo "Cleaned up all containers, volumes, and local images"

# Testing
test: test-api test-front
	@echo "All tests completed!"

test-api:
	docker compose exec api pytest -v --cov=app --cov-report=term-missing

test-front:
	docker compose exec frontend npm test

# Linting
lint:
	@echo "Linting Python code..."
	docker compose exec api ruff check .
	@echo ""
	@echo "Linting TypeScript code..."
	docker compose exec frontend npm run lint

lint-fix:
	@echo "Fixing Python code..."
	docker compose exec api ruff check --fix .
	docker compose exec api ruff format .
	@echo ""
	@echo "Fixing TypeScript code..."
	docker compose exec frontend npm run lint:fix

# Building
build:
	docker compose build

# Shell access
shell-api:
	docker compose exec api /bin/bash

shell-ai:
	docker compose exec ai-worker /bin/bash

# Database
db:
	docker compose exec postgres psql -U tekup -d tekup_admission

redis:
	docker compose exec redis redis-cli

migrate:
	docker compose exec api alembic upgrade head

migrate-new:
	@read -p "Migration name: " name; \
	docker compose exec api alembic revision --autogenerate -m "$$name"

seed:
	docker compose exec api python -m app.db.seed

# Development utilities
format:
	@echo "Formatting Python code..."
	cd apps/api && ruff format .
	cd apps/ai-worker && ruff format .
	@echo ""
	@echo "Formatting TypeScript code..."
	cd apps/frontend && npm run format

install-deps:
	@echo "Installing Python dependencies..."
	pip install -r apps/api/requirements.txt
	pip install -r apps/ai-worker/requirements.txt
	@echo ""
	@echo "Installing Node.js dependencies..."
	cd apps/frontend && npm install

# Health checks
health:
	@echo "Checking service health..."
	@curl -s http://localhost:8000/health | jq . || echo "API: Not responding"
	@curl -s http://localhost:8001/health | jq . || echo "AI Worker: Not responding"
	@curl -s http://localhost:8080/health/ready | jq . || echo "Keycloak: Not responding"
