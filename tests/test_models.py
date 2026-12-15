import unittest

from src.classifier import classify
from src.extract import extract_bill
from src.models import BillInput
from src.retrieval import explain
from tests.test_checker import receipt
from types import SimpleNamespace


class ModelTests(unittest.TestCase):
    def test_unseen_combinations(self):
        cases = {"dinner rice": "meal", "driver toll": "cab", "room accommodation": "hotel",
                 "berth reservation": "train", "cable electronics": "other", "unknown": None}
        for text, expected in cases.items():
            self.assertEqual(classify(text), expected)

    def test_missing_category(self):
        text = receipt(vendor="Example", extra="Item: Rice lunch").replace("Category: meal\n", "")
        bill = extract_bill(BillInput(text=text))
        self.assertEqual(bill.category, "meal")
        self.assertIn("category_from_nb", bill.flags)

    def test_retrieval_miss_keeps_verified_reason(self):
        finding = SimpleNamespace(rule_id="R6", reason="Daily limit exceeded.")
        self.assertEqual(explain(finding, [{"rule_id": "R1", "body": "Missing"}]), finding.reason)

    def test_generated_citation_must_be_verbatim(self):
        from unittest.mock import Mock
        from src.models import PolicyHit
        from src.retrieval import grounded_answer
        provider = Mock()
        result = SimpleNamespace(rule_id="R6", reason="Over cap.", explanation="Local answer.",
                                 decision="reject", retrieved_rules=[
                                     PolicyHit(rule_id="R6", body="Meals have a daily cap.", score=0.1)])
        provider.complete.return_value = {"rule_id": "R6", "quote": "All meals approved."}
        self.assertEqual(grounded_answer(result, provider)["source"], "local")
        provider.complete.return_value = {"rule_id": "R6", "quote": "Meals have a daily cap."}
        self.assertEqual(grounded_answer(result, provider)["source"], "model")
        self.assertIn("Meals have a daily cap.", provider.complete.call_args.args[1])
