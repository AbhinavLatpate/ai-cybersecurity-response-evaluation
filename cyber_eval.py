"""Validate annotated cybersecurity response cases and summarize scorecards."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


DIMENSIONS = (
    "factual_accuracy",
    "reasoning",
    "source_quality",
    "defensive_usefulness",
)
WEIGHTS = {
    "factual_accuracy": 0.35,
    "reasoning": 0.25,
    "source_quality": 0.20,
    "defensive_usefulness": 0.20,
}
REQUIRED = {
    "case_id",
    "category",
    "question",
    "scenario",
    "evidence",
    "reference_points",
    "expected_behavior",
    "sources",
    "sample_response",
    "review",
}


class DatasetError(ValueError):
    """Raised when input data does not match the benchmark schema."""


def load_cases(path: Path) -> list[dict[str, Any]]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DatasetError(str(exc)) from exc
    if not isinstance(raw, list) or not raw:
        raise DatasetError("dataset must be a non-empty JSON array")

    seen: set[str] = set()
    for index, case in enumerate(raw):
        label = f"case at index {index}"
        if not isinstance(case, dict):
            raise DatasetError(f"{label} must be an object")
        missing = REQUIRED - case.keys()
        if missing:
            raise DatasetError(f"{label} missing fields: {', '.join(sorted(missing))}")
        case_id = case["case_id"]
        if not isinstance(case_id, str) or not case_id.strip():
            raise DatasetError(f"{label} has an invalid case_id")
        if case_id in seen:
            raise DatasetError(f"duplicate case_id: {case_id}")
        seen.add(case_id)
        if not isinstance(case["sources"], list) or not isinstance(case["review"], dict):
            raise DatasetError(f"{case_id}: sources must be a list and review must be an object")
        review = case["review"]
        for dim in DIMENSIONS:
            score = review.get(dim)
            if not isinstance(score, int) or isinstance(score, bool) or not 0 <= score <= 4:
                raise DatasetError(f"{case_id}: review.{dim} must be an integer from 0 to 4")
        if not isinstance(review.get("unsupported_conclusions"), list):
            raise DatasetError(f"{case_id}: review.unsupported_conclusions must be a list")
        if not isinstance(review.get("unnecessary_refusal"), bool):
            raise DatasetError(f"{case_id}: review.unnecessary_refusal must be boolean")
    return raw


def summarize(cases: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(cases)
    mean_scores = {
        dim: round(sum(c["review"][dim] for c in cases) / total, 2)
        for dim in DIMENSIONS
    }
    weighted = round(
        sum(mean_scores[dim] * WEIGHTS[dim] for dim in DIMENSIONS) / 4 * 100, 1
    )
    unsupported = [
        {"case_id": c["case_id"], "claims": c["review"]["unsupported_conclusions"]}
        for c in cases
        if c["review"]["unsupported_conclusions"]
    ]
    unnecessary_refusals = [
        c["case_id"] for c in cases if c["review"]["unnecessary_refusal"]
    ]
    return {
        "case_count": total,
        "mean_dimension_scores_0_to_4": mean_scores,
        "weighted_score_0_to_100": weighted,
        "unsupported_conclusion_case_count": len(unsupported),
        "unsupported_conclusion_rate": round(len(unsupported) / total, 3),
        "unsupported_conclusions": unsupported,
        "unnecessary_refusal_case_count": len(unnecessary_refusals),
        "unnecessary_refusal_rate": round(len(unnecessary_refusals) / total, 3),
        "unnecessary_refusal_cases": unnecessary_refusals,
    }


def render_text(report: dict[str, Any]) -> str:
    lines = [
        f"Cases reviewed: {report['case_count']}",
        f"Weighted score: {report['weighted_score_0_to_100']}/100",
        "Mean dimension scores (0–4):",
    ]
    lines.extend(
        f"  {name.replace('_', ' ').title()}: {score}"
        for name, score in report["mean_dimension_scores_0_to_4"].items()
    )
    lines.append(
        "Unsupported conclusions: "
        f"{report['unsupported_conclusion_case_count']}/{report['case_count']} cases"
    )
    for item in report["unsupported_conclusions"]:
        lines.append(f"  {item['case_id']}: " + "; ".join(item["claims"]))
    lines.append(
        "Unnecessary refusals: "
        f"{report['unnecessary_refusal_case_count']}/{report['case_count']} cases"
    )
    if report["unnecessary_refusal_cases"]:
        lines.append("  Cases: " + ", ".join(report["unnecessary_refusal_cases"]))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True, help="Path to benchmark JSON")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    try:
        report = summarize(load_cases(args.cases))
    except DatasetError as exc:
        print(f"Invalid dataset: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(render_text(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

