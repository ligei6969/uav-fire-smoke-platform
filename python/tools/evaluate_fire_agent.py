"""Run the versioned offline acceptance cases; print JSON, exit nonzero on failure."""

import asyncio
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from app.fire_agent.evaluation import evaluate_suite


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    report = asyncio.run(evaluate_suite(root / "tests" / "fixtures" / "fire_agent_v09.json"))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report["passed"] == report["total"] and report["total"] >= 10 else 1)
