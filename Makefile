.PHONY: install demo run analyze test lint fmt docker-demo clean

install:
	pip install -e ".[dev,plot,backends]"

# One command: run the mock-backend grid and produce tables + plot.
demo:
	waib demo

run:
	waib run --backend mock --reps 30 --out results/raw.jsonl

analyze:
	waib analyze --in results/raw.jsonl --out-md results/report.md \
		--out-csv results/summary.csv --plot results/pareto.png

test:
	pytest

lint:
	ruff check src tests

fmt:
	ruff check --fix src tests

docker-demo:
	docker compose up --build

clean:
	rm -f results/*.jsonl results/*.csv results/*.png results/*.md
	rm -rf .pytest_cache .ruff_cache **/__pycache__
