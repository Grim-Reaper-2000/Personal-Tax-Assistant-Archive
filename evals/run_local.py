from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from evals.engine import execute_cases_sync, load_cases
from evals.graders import grade_suite


def run(*, case_ids: set[str] | None = None) -> dict:
    cases = load_cases()
    if case_ids:
        cases = [case for case in cases if case["id"] in case_ids]
        missing = case_ids - {case["id"] for case in cases}
        if missing:
            raise ValueError(f"Unknown case ids: {sorted(missing)}")
    traces = execute_cases_sync(cases)
    report = grade_suite(cases, traces)
    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "harness": "agent-josh-shared-core",
        "report": report,
        "traces": traces,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run deterministic Agent Josh behavioural evaluations")
    parser.add_argument("--case", action="append", dest="cases", help="Case id to run; repeatable")
    parser.add_argument("--output", type=Path, help="Structured JSON result path")
    args = parser.parse_args()
    result = run(case_ids=set(args.cases or []) or None)
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    print(json.dumps(result["report"], indent=2, sort_keys=True))
    raise SystemExit(0 if result["report"]["status"] == "PASS" else 1)


if __name__ == "__main__":
    main()
