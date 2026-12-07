import argparse
import json
from pathlib import Path
from typing import Any


def evaluate_rag(
    cases: list[dict[str, Any]],
    predictions: list[dict[str, Any]],
) -> dict[str, float | int]:
    predictions_by_id = {item["id"]: item for item in predictions}
    precision: list[float] = []
    recall: list[float] = []
    faithfulness: list[float] = []
    citation_correctness: list[float] = []
    answered = 0
    retrieval_failures = 0
    generation_failures = 0

    for case in cases:
        prediction = predictions_by_id.get(case["id"], {})
        expected = set(case["expected_documents"])
        retrieved = set(prediction.get("retrieved_documents", []))
        cited = set(prediction.get("cited_documents", []))
        precision.append(len(expected & retrieved) / len(retrieved) if retrieved else 0)
        recall.append(len(expected & retrieved) / len(expected) if expected else 1)
        citation_correctness.append(
            len(expected & cited) / len(cited) if cited else (1 if not expected else 0)
        )
        faithfulness.append(1 if cited.issubset(retrieved) else 0)
        outcome = prediction.get("outcome")
        answered += outcome == "answered"
        retrieval_failures += outcome == "retrieval_failed"
        generation_failures += outcome in {"generation_failed", "citation_invalid"}

    count = len(cases)
    return {
        "case_count": count,
        "retrieval_precision": _average(precision),
        "retrieval_recall": _average(recall),
        "answer_coverage": answered / count if count else 0,
        "context_relevance": _average(precision),
        "faithfulness": _average(faithfulness),
        "citation_correctness": _average(citation_correctness),
        "retrieval_failures": retrieval_failures,
        "generation_failures": generation_failures,
    }


def markdown_report(metrics: dict[str, float | int]) -> str:
    rows = ["# Grounded RAG evaluation", "", "| Metric | Value |", "| --- | ---: |"]
    rows.extend(
        f"| {key.replace('_', ' ').title()} | {value:.3f} |"
        for key, value in metrics.items()
    )
    return "\n".join(rows) + "\n"


def passes_thresholds(
    metrics: dict[str, float | int],
    thresholds: dict[str, float],
) -> bool:
    return all(float(metrics.get(name, 0)) >= minimum for name, minimum in thresholds.items())


def _average(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate deterministic RAG predictions.")
    parser.add_argument("dataset", type=Path)
    parser.add_argument("predictions", type=Path)
    parser.add_argument("--json-output", type=Path)
    parser.add_argument("--markdown-output", type=Path)
    parser.add_argument("--enforce-thresholds", action="store_true")
    args = parser.parse_args()
    dataset = json.loads(args.dataset.read_text())
    predictions = json.loads(args.predictions.read_text())
    metrics = evaluate_rag(dataset["cases"], predictions)
    rendered = json.dumps(metrics, indent=2)
    if args.json_output:
        args.json_output.write_text(rendered + "\n")
    if args.markdown_output:
        args.markdown_output.write_text(markdown_report(metrics))
    print(rendered)
    if args.enforce_thresholds and not passes_thresholds(
        metrics,
        dataset.get("thresholds", {}),
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
