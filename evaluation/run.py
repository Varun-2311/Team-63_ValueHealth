"""Generate predictions in an isolated database schema or score an existing CSV."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

from scripts.database import isolated_store, load_seed
from src.extract import EXTRACTOR_VERSION, extract_bill
from src.llm import configured_extractor
from src.models import ClaimInput
from src.store import database_url

COLUMNS = ("claim_id", "decision", "rule_id")
OUTCOMES = ("approve", "reject", "needs_more_info")
SPLITS = ("dev", "test", "hard-dev", "hard-test", "v2-dev", "v2-test", "layout-test")
SEALED_LABELS = {"test": Path("data/sealed/test_labels.csv"), "hard-test": Path("data/sealed/hard_test_labels.csv"),
                 "layout-test": Path("data/sealed/layout_test_labels.csv"),
                 "v2-test": Path("data/sealed/v2_test_labels.csv")}
BASELINE_RULE = {"meal": "R6", "cab": "R8", "hotel": "R9", "train": "R10", "other": "R12"}


def baseline(bills) -> tuple[str, str]:
    if any(value is None for bill in bills for value in (bill.vendor, bill.bill_date, bill.bill_number, bill.amount)):
        return "needs_more_info", "R1"
    if any(bill.amount > Decimal("1000") for bill in bills):
        return "reject", "R4"
    return "approve", BASELINE_RULE.get(bills[0].category, "R12")


def evaluate(labels: dict, predictions: dict) -> dict:
    if not labels or labels.keys() != predictions.keys():
        raise ValueError("Predictions must contain exactly one row per labelled claim.")
    confusion = {expected: Counter() for expected in OUTCOMES}
    exact, rules, errors, by_scenario = 0, 0, [], defaultdict(Counter)
    by_slice = defaultdict(Counter)  # hard set only: layout familiarity and messy-case tags
    for claim_id, label in labels.items():
        expected = (label["decision"], label["rule_id"])
        actual = predictions[claim_id]
        confusion[expected[0]][actual[0]] += 1
        exact += expected == actual
        rules += expected[1] == actual[1]
        bucket = by_scenario[label["scenario"]]
        bucket["total"] += 1
        bucket["decision_correct"] += expected[0] == actual[0]
        slices = ([f"layout:{label['layout']}"] if label.get("layout") else []) + \
            [f"tag:{tag}" for tag in (label.get("tags") or "").split(";") if tag]
        for key in slices:
            by_slice[key]["total"] += 1
            by_slice[key]["decision_correct"] += expected[0] == actual[0]
        if expected != actual:
            errors.append({"claim_id": claim_id, "scenario": label["scenario"],
                           "expected": expected, "predicted": actual})
    count = len(labels)
    return {
        "claims": count,
        "decision_accuracy": sum(confusion[key][key] for key in OUTCOMES) / count,
        "rule_accuracy": rules / count, "both_correct": exact / count,
        "confusion_matrix": {key: {other: confusion[key][other] for other in OUTCOMES} for key in OUTCOMES},
        "by_scenario": by_scenario, "by_slice": by_slice, "errors": errors,
    }


def write_predictions(path: Path, rows: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(COLUMNS)
        writer.writerows((claim_id, *result) for claim_id, result in sorted(rows.items()))


def read_predictions(path: Path) -> dict:
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError(f"Expected predictions columns {COLUMNS}.")
        rows = {}
        for row in reader:
            claim_id, outcome, rule = (row[key] for key in COLUMNS)
            if not claim_id or claim_id in rows or outcome not in OUTCOMES or not rule:
                raise ValueError(f"Invalid or duplicate prediction for {claim_id}.")
            rows[claim_id] = (outcome, rule)
        return rows


def label_policy(split: str) -> int:
    """Labels were written under policy v1 for the v1 and hard sets, and under v2 for the v2 set."""
    return 2 if split.startswith("v2-") else 1


def predict(data: Path, split: str, policy_version: int | None = None, provider=None) -> dict:
    claims = [ClaimInput.model_validate_json(line) for line in (data / f"{split}.jsonl")
              .read_text(encoding="utf-8").splitlines() if line]
    claims.sort(key=lambda item: (item.submitted_at, item.claim_id))
    predictions = {"checker": {}, "majority": {}, "heuristic": {}}
    with isolated_store(database_url(), policy_version or label_policy(split)) as store:
        store.initialize()
        load_seed(store, data)
        for claim in claims:
            bills = [extract_bill(source, provider) for source in claim.bills]
            result = store.record(claim, bills, provider.model_version if provider else EXTRACTOR_VERSION)
            predictions["checker"][claim.claim_id] = (result.decision, result.rule_id)
            predictions["majority"][claim.claim_id] = ("reject", "R6")
            predictions["heuristic"][claim.claim_id] = baseline(bills)
    return predictions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=SPLITS, default="dev")
    parser.add_argument("--data", type=Path, default=Path(".data"))
    parser.add_argument("--policy", type=int, choices=(1, 2),
                        help="Override the policy version (default: the version the split was labelled under).")
    parser.add_argument("--llm", action="store_true",
                        help="Add the configured LLM to extraction (LLM_BASE_URL, LLM_API_KEY, LLM_MODEL).")
    parser.add_argument("--predictions", type=Path, help="Score a saved CSV without database or model calls.")
    parser.add_argument("--output", type=Path, default=Path(".data/results"))
    args = parser.parse_args()
    if args.predictions:
        predictions = {"checker": read_predictions(args.predictions)}
    else:
        provider = None
        if args.llm:
            provider = configured_extractor()
            if provider is None:
                parser.error("--llm needs LLM_BASE_URL, LLM_API_KEY and LLM_MODEL.")
        predictions = predict(args.data, args.split, args.policy, provider)
        for name, rows in predictions.items():
            suffix = "_llm" if args.llm and name == "checker" else ""
            write_predictions(args.output / f"{args.split}_{name}{suffix}.csv", rows)

    # Inference above never reads outcomes. Labels enter only in the scoring phase.
    label_file = SEALED_LABELS.get(args.split, args.data / f"{args.split}_labels.csv")
    with label_file.open(newline="", encoding="utf-8") as stream:
        labels = {row["claim_id"]: row for row in csv.DictReader(stream)}
    metrics = {name: evaluate(labels, rows) for name, rows in predictions.items()}
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / f"{args.split}{'_llm' if args.llm else ''}_metrics.json").write_text(
        json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    for name, summary in metrics.items():
        print(f"{name:10} decision accuracy {summary['decision_accuracy']:.1%}, "
              f"rule accuracy {summary['rule_accuracy']:.1%} ({summary['claims']} claims)")
    for key, counts in sorted(metrics["checker"]["by_slice"].items()):
        print(f"  checker {key:28} {counts['decision_correct']}/{counts['total']}")


if __name__ == "__main__":
    main()
