.PHONY: install test quality baseline candidate demo dashboard up

install:
	uv sync --extra dev --extra dashboard

test:
	uv run pytest --cov=model_guard --cov-report=term-missing

quality:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy src

baseline:
	uv run model-guard run --prompt prompts/v1.yaml

candidate:
	uv run model-guard run --prompt prompts/v2_candidate.yaml --fail-on-critical

demo:
	uv run python scripts/demo_runs.py

dashboard:
	uv run streamlit run dashboard/app.py --server.port 8502

up:
	docker compose up --build -d
