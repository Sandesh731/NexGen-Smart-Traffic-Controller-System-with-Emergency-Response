from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    from .evaluators import run_evaluation
except ImportError:  # pragma: no cover
    from evaluators import run_evaluation


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the project evaluation suite.")
    parser.add_argument(
        "--dataset",
        default=str(Path(__file__).with_name("data") / "sample_cases.json"),
        help="Path to the dataset JSON file.",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=80.0,
        help="Minimum overall score required for the evaluation to pass.",
    )
    args = parser.parse_args()

    summary = run_evaluation(args.dataset)
    print(json.dumps(summary, indent=2))

    if summary["overall_score"] < args.threshold:
        print(f"Evaluation failed: score {summary['overall_score']} < threshold {args.threshold}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
