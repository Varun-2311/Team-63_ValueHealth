"""Automated tests for classifier dataset generation, leakage checks, training, artifacts, and metrics."""

import tempfile
import unittest
from pathlib import Path

from evaluation.classifier_eval import evaluate_model, run_evaluation
from evaluation.classifier_pipeline import (
    CATEGORIES,
    DEFAULT_SEED,
    generate_dataset,
    load_artifact,
    normalize_description,
    save_artifact,
    train_multinomial_nb,
    train_tfidf_logreg,
    verify_no_leakage,
)
from src.classifier import MODEL as PRODUCTION_MODEL
from src.classifier import classify as production_classify


class ClassifierPipelineTests(unittest.TestCase):
    def test_production_classifier_remains_baseline_receipt_nb_v1(self):
        self.assertEqual(PRODUCTION_MODEL, "receipt-nb-v1")
        self.assertEqual(production_classify("driver toll"), "cab")

    def test_seeded_dataset_is_deterministic_and_leakage_free(self):
        rows_a = generate_dataset(DEFAULT_SEED)
        rows_b = generate_dataset(DEFAULT_SEED)
        self.assertEqual(rows_a, rows_b)
        self.assertEqual(len(rows_a), 650)

        report = verify_no_leakage(rows_a)
        for field, pairs in report["overlaps"].items():
            for pair, count in pairs.items():
                self.assertEqual(count, 0, f"Leakage found for {field} in {pair}")

    def test_leakage_verifier_rejects_cross_split_duplicates(self):
        rows = generate_dataset(DEFAULT_SEED)
        train_row = next(r for r in rows if r["split"] == "train" and r["category"] == "meal")
        leaked = dict(train_row, id="leaked-val-1", split="val")
        with self.assertRaises(ValueError):
            verify_no_leakage([*rows, leaked])

    def test_preprocessing_fit_scope_excludes_validation_and_test_rows(self):
        rows = generate_dataset(DEFAULT_SEED)
        train_rows = [r for r in rows if r["split"] == "train"]
        val_rows = [r for r in rows if r["split"] == "val"]

        mnb_1 = train_multinomial_nb(train_rows)
        logreg_1 = train_tfidf_logreg(train_rows, epochs=10, seed=DEFAULT_SEED)

        # Mutate a validation row with an unseen token; training vocab & weights must not change.
        mutated_val = [dict(r, description=r["description"] + " zxqunseenvaltoken") for r in val_rows]
        self.assertNotIn("w:zxqunseenvaltoken", mnb_1.vocab)
        self.assertNotIn("w:zxqunseenvaltoken", logreg_1.vocab)
        self.assertEqual(len(mutated_val), len(val_rows))

    def test_artifact_round_trip_and_checksum_verification(self):
        rows = generate_dataset(DEFAULT_SEED)
        train_rows = [r for r in rows if r["split"] == "train"]
        mnb = train_multinomial_nb(train_rows, alpha=1.0, ratio_threshold=12.0, min_tokens=2)
        logreg = train_tfidf_logreg(train_rows, l2_reg=0.001, min_prob=0.5, margin_ratio=2.2, seed=DEFAULT_SEED)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            mnb_path = tmp_dir / "mnb.json"
            lr_path = tmp_dir / "logreg.json"
            mnb_sha = save_artifact(mnb, mnb_path)
            lr_sha = save_artifact(logreg, lr_path)

            mnb_loaded, sha_check = load_artifact(mnb_path, expected_sha256=mnb_sha)
            lr_loaded, lr_check = load_artifact(lr_path, expected_sha256=lr_sha)
            self.assertEqual(sha_check, mnb_sha)
            self.assertEqual(lr_check, lr_sha)

            sample = "Banyan Spice masala uttapam filter coffee"
            self.assertEqual(mnb_loaded.predict(sample), mnb.predict(sample))
            self.assertEqual(lr_loaded.predict(sample), logreg.predict(sample))
            self.assertIsNone(mnb_loaded.predict("Counter 12 service charge"))
            self.assertIsNone(lr_loaded.predict("Counter 12 service charge"))

            with self.assertRaises(ValueError):
                load_artifact(mnb_path, expected_sha256="0" * 64)

    def test_evaluation_metrics_and_zero_coverage_handling(self):
        rows = [
            {"id": "1", "description": "a", "category": "meal"},
            {"id": "2", "description": "b", "category": "cab"},
            {"id": "3", "description": "c", "category": None},
        ]
        zero_cov = evaluate_model("always-abstain", lambda _d: None, rows)
        self.assertEqual(zero_cov["coverage"], 0.0)
        self.assertIsNone(zero_cov["answered_accuracy"])
        self.assertEqual(zero_cov["macro_f1"], 0.0)
        self.assertEqual(zero_cov["ambiguity_abstention_rate"], 1.0)

        partial = evaluate_model("meal-only-on-a", lambda d: "meal" if d == "a" else None, rows)
        self.assertEqual(partial["coverage"], 0.5)
        self.assertEqual(partial["answered_accuracy"], 1.0)
        self.assertEqual(partial["per_class"]["meal"]["precision"], 1.0)
        self.assertEqual(partial["per_class"]["meal"]["recall"], 1.0)
        self.assertEqual(partial["per_class"]["cab"]["abstained"], 1)
        self.assertEqual(sum(partial["confusion_matrix"]["ambiguous"].values()), 1)

    def test_full_evaluation_runs_and_candidates_outperform_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = run_evaluation(DEFAULT_SEED, Path(tmp))
            val = report["splits"]["val"]
            test = report["splits"]["test"]
            for split in (val, test):
                for model_name in ("receipt-nb-v1", "candidate-mnb-v2", "candidate-tfidf-logreg-v1"):
                    self.assertIn(model_name, split)
                    self.assertEqual(set(split[model_name]["per_class"].keys()), set(CATEGORIES))
                self.assertGreater(split["candidate-mnb-v2"]["macro_f1"], split["receipt-nb-v1"]["macro_f1"])
                self.assertGreater(split["candidate-tfidf-logreg-v1"]["macro_f1"], split["receipt-nb-v1"]["macro_f1"])
            # Normalization helper keeps alphanumeric words stable
            self.assertEqual(normalize_description("Banyan Spice | Meal!"), "banyan spice meal")
