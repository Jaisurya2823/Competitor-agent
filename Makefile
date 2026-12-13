.PHONY: dev dev-build stop test test-unit test-integration eval eval-regression load-test migrate seed-evals trace logs clean install lint

# ── Development ──
install:
	pip install uv && uv pip install -e ".[dev]"
	playwright install chromium

dev:
	cd infra && docker compose up

dev-build:
	cd infra && docker compose up --build

stop:
	cd infra && docker compose down

logs:
	cd infra && docker compose logs -f api worker

# ── Database ──
migrate:
	alembic upgrade head

migrate-down:
	alembic downgrade -1

migrate-create:
	alembic revision --autogenerate -m "$(msg)"

# ── Testing ──
test:
	pytest tests/ -v --cov=. --cov-report=term-missing --cov-report=html

test-unit:
	pytest tests/unit/ -v

test-integration:
	pytest tests/integration/ -v --timeout=120

# ── Evaluation ──
eval:
	python evals/eval_runner.py --company "$(company)" --depth $(or $(depth),standard)

eval-regression:
	pytest evals/regression_suite.py -v --timeout=300

seed-evals:
	python scripts/seed_golden_data.py

load-test:
	locust -f evals/load_test.py --headless -u 10 -r 2 --run-time 60s --host http://localhost:8000

# ── Observability ──
trace:
	@echo "Opening LangSmith..."
	open https://smith.langchain.com/projects

metrics:
	open http://localhost:3000  # Grafana

flower:
	open http://localhost:5555  # Celery Flower

# ── Code quality ──
lint:
	ruff check . --fix
	mypy . --ignore-missing-imports

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null; \
	find . -type f -name "*.pyc" -delete 2>/dev/null; \
	rm -rf .coverage htmlcov/ .mypy_cache/ .ruff_cache/ dist/ build/
	echo "Clean done"

# ── Quick run (no docker) ──
run-api:
	uvicorn api.main:app --reload --host 0.0.0.0 --port 8000

run-worker:
	celery -A workers.celery_app worker --loglevel=info --concurrency=2
