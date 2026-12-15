"""Policy v2 rule checks, written from data/policy_v2.md."""

import os
import unittest
from datetime import date
from decimal import Decimal

from scripts.database import isolated_store
from src.extract import extract_bill
from src.rules import POLICIES, DatabaseFindings, decide
from tests.test_checker import claim, receipt

V2 = POLICIES[2]
SATURDAY = "05/12/2026"
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")


def weekend(text: str) -> str:
    return text.replace("Date: 03/12/2026", f"Date: {SATURDAY}")


class PolicyV2Tests(unittest.TestCase):
    def decision(self, text, registered="G2", meal_total=None, **form):
        form.setdefault("travel_start", "2026-12-03")
        form.setdefault("travel_end", "2026-12-06")
        form.setdefault("submitted_at", "2026-12-07T12:00:00+05:30")
        request = claim(bills=[text], **form)
        bill = extract_bill(request.bills[0])
        totals = {bill.bill_date: Decimal(meal_total)} if meal_total else {}
        result, _ = decide(request, [bill], DatabaseFindings(meal_totals=totals, registered_grade=registered), V2)
        return result.decision, result.rule_id

    def test_weekend_bill_needs_manager_note(self):
        self.assertEqual(self.decision(weekend(receipt())), ("needs_more_info", "R13"))
        self.assertEqual(self.decision(weekend(receipt()), manager_note="Saturday workshop"), ("approve", "R6"))
        self.assertEqual(self.decision(receipt()), ("approve", "R6"))  # Thursday: no note needed

    def test_register_must_know_employee_and_match_grade(self):
        self.assertEqual(self.decision(receipt(), registered=None), ("needs_more_info", "R14"))
        self.assertEqual(self.decision(receipt(), registered="G1", grade="G5"), ("needs_more_info", "R14"))
        self.assertEqual(self.decision(receipt(), registered="G4", grade=None), ("approve", "R6"))

    def test_grade_meal_caps_inclusive(self):
        for grade, at_cap, over in (("G2", "800.00", "800.01"), ("G3", "1000.00", "1000.01"),
                                    ("G5", "1500.00", "1500.01")):
            with self.subTest(grade=grade):
                self.assertEqual(self.decision(receipt(), registered=grade, grade=grade, meal_total=at_cap),
                                 ("approve", "R6"))
                self.assertEqual(self.decision(receipt(), registered=grade, grade=grade, meal_total=over),
                                 ("reject", "R6"))

    def test_grade_hotel_caps_inclusive(self):
        for grade, at_cap, over in (("G1", "4000.00", "4000.01"), ("G3", "5500.00", "5500.01"),
                                    ("G4", "7500.00", "7500.01")):
            with self.subTest(grade=grade):
                for amount, expected in ((at_cap, "approve"), (over, "reject")):
                    text = receipt(category="hotel", amount=amount, extra="Nights: 1")
                    self.assertEqual(self.decision(text, registered=grade, grade=grade), (expected, "R9"))

    def test_register_grade_sets_rail_entitlement(self):
        text = receipt(category="train", amount="900.00", extra="Class: 1A")
        self.assertEqual(self.decision(text, registered="G4", grade=None), ("approve", "R10"))
        self.assertEqual(self.decision(text, registered="G2", grade=None), ("reject", "R10"))

    def test_precedence(self):
        # Both needs-more-info: the lower rule number (R13) is cited.
        self.assertEqual(self.decision(weekend(receipt()), registered="G1", grade="G5"), ("needs_more_info", "R13"))
        # A reject outranks a missing weekend note.
        cab = weekend(receipt(category="cab", extra="Pickup: 15:45"))
        self.assertEqual(self.decision(cab), ("reject", "R8"))

    def test_policy_v1_is_unchanged(self):
        request = claim(bills=[weekend(receipt())], travel_end="2026-12-06", submitted_at="2026-12-07T12:00:00+05:30")
        bill = extract_bill(request.bills[0])
        result, _ = decide(request, [bill], DatabaseFindings(), POLICIES[1])
        self.assertEqual((result.decision, result.rule_id), ("approve", "R6"))


@unittest.skipUnless(TEST_DATABASE_URL, "Set TEST_DATABASE_URL to enable PostgreSQL integration tests.")
class PolicyV2DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.store = self.enterContext(isolated_store(TEST_DATABASE_URL, policy_version=2))
        self.store.initialize()
        with self.store.connect() as db:
            db.execute("INSERT INTO employee VALUES ('E-101', 'G3', 'M-001')")

    def test_register_grade_and_manager_note_are_stored_and_used(self):
        note = self.store.submit(claim(bills=[weekend(receipt())], travel_end="2026-12-06", grade="G3",
                                       submitted_at="2026-12-07T12:00:00+05:30", manager_note="Weekend audit"))
        self.assertEqual((note.decision, note.rule_id, note.policy_version), ("approve", "R6", 2))
        mismatch = self.store.submit(claim("C-102", bills=[receipt(number="C102")], grade="G5"))
        self.assertEqual((mismatch.decision, mismatch.rule_id), ("needs_more_info", "R14"))
        with self.store.connect() as db:
            stored = db.execute("SELECT manager_note FROM claim WHERE claim_id = 'C-101'").fetchone()
        self.assertEqual(stored["manager_note"], "Weekend audit")

    def test_g3_meal_cap_counts_across_claims_in_sql(self):
        first = self.store.submit(claim(bills=[receipt(amount="600.00")], grade="G3"))
        second = self.store.submit(claim("C-102", bills=[receipt(number="C102", amount="400.00")], grade="G3"))
        third = self.store.submit(claim("C-103", bills=[receipt(number="C103", amount="20.01")], grade="G3"))
        self.assertEqual([r.decision for r in (first, second, third)], ["approve", "approve", "reject"])
        self.assertEqual(date(2026, 12, 3).weekday(), 3)  # the shared receipt date is a Thursday
