#!/usr/bin/env bash
set -euo pipefail

export PYTHONPATH="$(pwd)"
echo "[1/4] Running automated verification tests..."
pytest -v tests/test_control_tower.py

echo "[2/4] Running 400-shift multi-scenario benchmark (20 seeds)..."
python -m src.benchmark

echo "[3/4] Running governance threshold sweep (20 seeds)..."
python -m src.threshold_sweep

echo "[4/4] Regenerating engineering visuals from measured outputs..."
python -m src.visualize

echo "Done. Results in results/ and visuals in docs/assets/."
