#!/usr/bin/env bash
set -euo pipefail
# Reproduce the mock-backend results end to end.
waib run --backend mock --reps 30 --out results/raw.jsonl
waib analyze --in results/raw.jsonl --out-md results/report.md --out-csv results/summary.csv --plot results/pareto.png
