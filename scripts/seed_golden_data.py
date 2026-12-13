"""
scripts/seed_golden_data.py — Populates the golden dataset for regression evals.
Run with: python scripts/seed_golden_data.py
"""
import json
from pathlib import Path

GOLDEN_DIR = Path("evals/golden_data")
GOLDEN_DIR.mkdir(parents=True, exist_ok=True)

# Already seeded in evals/golden_data/queries.json
print(f"Golden dataset at: {GOLDEN_DIR}/queries.json")
print(f"Cases: {len(json.loads((GOLDEN_DIR / 'queries.json').read_text()))}")
print("Done. Run: pytest evals/regression_suite.py -v")
