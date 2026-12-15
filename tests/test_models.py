import unittest
from decimal import Decimal
from types import SimpleNamespace

from src.classifier import classify
from src.extract import extract_bill, money, regex_extract
from src.models import BillInput
from src.retrieval import explain
from tests.test_checker import receipt


class EncodingTests(unittest.TestCase):
    """Guards against a mis-encoded save of src/extract.py, which silently broke these symbols once."""

    def test_rupee_amount(self):
        self.assertEqual(money("₹1,250.00"), Decimal("1250.00"))

    def test_multiplication_sign_line_items(self):
        text = receipt(amount="120.00", extra="Item: Tea × 40.00\nItem: Dosa × 60.00")
        self.assertEqual(regex_extract(text).line_amounts, [Decimal("40.00"), Decimal("60.00")])

    def test_accented_vendor_category(self):
        self.assertEqual(regex_extract("Café Mocha\nBill No: A1").category, "meal")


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

    def test_classifier_abstention_and_normalization_cases(self):
        cases = {
            "": None,
            "--- !!! 12345": None,
            "dinner": None,
            "dinner dinner": None,
            "foobar bazqux": None,
            "dinner driver": None,
            "Counter 12 service charge": None,
            "DINNER RICE": "meal",
            "DrIvEr ToLl": "cab",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(classify(text), expected)

    def test_unrecognized_explicit_category_skips_classifier_and_other_fallback(self):
        explicit = receipt(vendor="Sundry Point", category="flight", extra="Item: Dinner rice")
        bill_explicit = extract_bill(BillInput(text=explicit))
        self.assertIsNone(bill_explicit.category)
        self.assertNotIn("category_from_nb", bill_explicit.flags)

        other_text = receipt(vendor="Sundry Point", extra="Item: Stationery notebook").replace("Category: meal\n", "")
        bill_other = extract_bill(BillInput(text=other_text))
        self.assertEqual(bill_other.category, "other")
        self.assertIn("category_from_nb", bill_other.flags)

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
