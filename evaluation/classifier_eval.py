"""Evaluate receipt-nb-v1 baseline against trained MNB and TF-IDF+LogReg candidates."""

from __future__ import annotations

import argparse
import json
import statistics
import time
from collections import Counter
from pathlib import Path

from evaluation.classifier_pipeline import (
    CATEGORIES,
    DEFAULT_ARTIFACT_DIR,
    DEFAULT_SEED,
    generate_dataset,
    load_artifact,
    save_artifact,
    save_dataset_jsonl,
    select_best_logreg,
    select_best_mnb,
    verify_no_leakage,
)
from src.classifier import MODEL as BASELINE_MODEL
from src.classifier import classify as baseline_classify


def _percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = (len(sorted_values) - 1) * pct
    low = int(rank)
    high = min(low + 1, len(sorted_values) - 1)
    frac = rank - low
    return sorted_values[low] * (1.0 - frac) + sorted_values[high] * frac


def evaluate_model(name: str, predict_fn, rows: list[dict]) -> dict:
    """Compute model-card metrics, confusion matrix, per-class scores, latency, and representative examples."""
    matrix: dict[str, dict[str, int]] = {
        row_label: {col_label: 0 for col_label in (*CATEGORIES, "abstain")}
        for row_label in (*CATEGORIES, "ambiguous")
    }
    latencies_ms: list[float] = []
    known_total = 0
    known_answered = 0
    known_correct = 0
    ambiguous_total = 0
    ambiguous_abstained = 0

    wrong_examples: list[dict] = []
    useful_abstentions: list[dict] = []
    missed_known: list[dict] = []

    for row in rows:
        truth = row["category"]
        start = time.perf_counter_ns()
        pred = predict_fn(row["description"])
        elapsed_ms = (time.perf_counter_ns() - start) / 1_000_000.0
        latencies_ms.append(elapsed_ms)

        row_key = truth if truth is not None else "ambiguous"
        col_key = pred if pred is not None else "abstain"
        matrix[row_key][col_key] += 1

        if truth is None:
            ambiguous_total += 1
            if pred is None:
                ambiguous_abstained += 1
                if len(useful_abstentions) < 3:
                    useful_abstentions.append({"id": row["id"], "description": row["description"], "predicted": None})
            elif len(wrong_examples) < 3:
                wrong_examples.append({
                    "id": row["id"], "description": row["description"], "truth": None, "predicted": pred,
                })
        else:
            known_total += 1
            if pred is None:
                if len(missed_known) < 3:
                    missed_known.append({
                        "id": row["id"], "description": row["description"], "truth": truth, "predicted": None,
                    })
            else:
                known_answered += 1
                if pred == truth:
                    known_correct += 1
                elif len(wrong_examples) < 3:
                    wrong_examples.append({
                        "id": row["id"], "description": row["description"], "truth": truth, "predicted": pred,
                    })

    per_class = {}
    f1_scores = []
    for cat in CATEGORIES:
        support = sum(matrix[cat].values())
        tp = matrix[cat][cat]
        # Abstentions count as FN for recall, and are excluded from predicted class totals for precision.
        fp = sum(matrix[other][cat] for other in CATEGORIES if other != cat)
        abstained = matrix[cat]["abstain"]
        precision = (tp / (tp + fp)) if (tp + fp) > 0 else 0.0
        recall = (tp / support) if support > 0 else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
        f1_scores.append(f1)
        per_class[cat] = {
            "support": support,
            "tp": tp,
            "fp": fp,
            "abstained": abstained,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
        }

    coverage = (known_answered / known_total) if known_total > 0 else 0.0
    answered_accuracy = (known_correct / known_answered) if known_answered > 0 else None
    overall_accuracy = (known_correct / known_total) if known_total > 0 else 0.0
    amb_abstention = (ambiguous_abstained / ambiguous_total) if ambiguous_total > 0 else None
    sorted_lat = sorted(latencies_ms)

    return {
        "model": name,
        "known_total": known_total,
        "known_answered": known_answered,
        "known_correct": known_correct,
        "ambiguous_total": ambiguous_total,
        "ambiguous_abstained": ambiguous_abstained,
        "macro_f1": round(sum(f1_scores) / len(CATEGORIES), 4),
        "coverage": round(coverage, 4),
        "answered_accuracy": round(answered_accuracy, 4) if answered_accuracy is not None else None,
        "overall_accuracy": round(overall_accuracy, 4),
        "ambiguity_abstention_rate": round(amb_abstention, 4) if amb_abstention is not None else None,
        "latency_ms": {
            "median": round(statistics.median(sorted_lat), 4) if sorted_lat else 0.0,
            "p95": round(_percentile(sorted_lat, 0.95), 4),
        },
        "per_class": per_class,
        "confusion_matrix": matrix,
        "examples": {
            "wrong": wrong_examples,
            "useful_abstention": useful_abstentions,
            "missed_known": missed_known,
        },
    }


def run_evaluation(seed: int = DEFAULT_SEED, output_dir: Path = DEFAULT_ARTIFACT_DIR) -> dict:
    rows = generate_dataset(seed)
    leakage = verify_no_leakage(rows)
    save_dataset_jsonl(rows, output_dir)

    train_rows = [r for r in rows if r["split"] == "train"]
    val_rows = [r for r in rows if r["split"] == "val"]
    test_rows = [r for r in rows if r["split"] == "test"]

    mnb, mnb_cfg = select_best_mnb(train_rows, val_rows)
    logreg, logreg_cfg = select_best_logreg(train_rows, val_rows, seed=seed)

    mnb_sha = save_artifact(mnb, output_dir / "mnb_v2.json")
    logreg_sha = save_artifact(logreg, output_dir / "tfidf_logreg_v1.json")
    mnb_loaded, _ = load_artifact(output_dir / "mnb_v2.json", expected_sha256=mnb_sha)
    logreg_loaded, _ = load_artifact(output_dir / "tfidf_logreg_v1.json", expected_sha256=logreg_sha)

    models = {
        BASELINE_MODEL: baseline_classify,
        mnb_loaded.model_version: mnb_loaded.predict,
        logreg_loaded.model_version: logreg_loaded.predict,
    }

    report = {
        "seed": seed,
        "leakage": leakage,
        "models": {
            mnb_loaded.model_version: {"sha256": mnb_sha, "vocab_size": len(mnb_loaded.vocab), "params": mnb_cfg},
            logreg_loaded.model_version: {"sha256": logreg_sha, "vocab_size": len(logreg_loaded.vocab), "params": logreg_cfg},
        },
        "splits": {
            split_name: {
                model_name: evaluate_model(model_name, fn, split_rows)
                for model_name, fn in models.items()
            }
            for split_name, split_rows in (("val", val_rows), ("test", test_rows))
        },
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "eval_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--output", type=Path, default=DEFAULT_ARTIFACT_DIR)
    args = parser.parse_args()
    report = run_evaluation(args.seed, args.output)
    for split_name in ("val", "test"):
        print(f"=== {split_name.upper()} SPLIT ===")
        for model_name, metrics in report["splits"][split_name].items():
            ans_acc = "undefined" if metrics["answered_accuracy"] is None else f"{metrics['answered_accuracy']:.1%}"
            print(
                f"  {model_name:24s} macro_f1={metrics['macro_f1']:.4f} "
                f"coverage={metrics['coverage']:.1%} answered_acc={ans_acc} "
                f"amb_abstain={metrics['ambiguity_abstention_rate']:.1%} "
                f"p50={metrics['latency_ms']['median']:.3f}ms p95={metrics['latency_ms']['p95']:.3f}ms"
            )


if __name__ == "__main__":
    main()
