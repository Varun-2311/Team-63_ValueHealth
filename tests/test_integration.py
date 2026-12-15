import os
import unittest
from concurrent.futures import ThreadPoolExecutor

import psycopg
from fastapi.testclient import TestClient

from scripts.database import isolated_store
from src.api import create_app
from tests.test_checker import claim, receipt

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")


@unittest.skipUnless(TEST_DATABASE_URL, "Set TEST_DATABASE_URL to enable PostgreSQL integration tests.")
class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.store = self.enterContext(isolated_store(TEST_DATABASE_URL, policy_version=1))
        self.store.initialize()

    def test_health_submit_read_and_audit(self):
        with TestClient(create_app(self.store)) as client:
            self.assertEqual(client.get("/health").status_code, 200)
            self.assertEqual(client.get("/version").json()["policy_version"], 1)
            request = claim().model_dump(mode="json")
            response = client.post("/claims", json=request)
            self.assertEqual(response.status_code, 201, response.text)
            self.assertEqual(response.json()["decision"], "approve")
            self.assertEqual(client.get("/claims/C-101").json(), response.json())
            audit = client.get("/claims/C-101/audit").json()
            self.assertEqual(audit["payload"]["bills"][0]["amount"], "500.00")
            self.assertEqual(client.post("/claims", json=request).status_code, 409)
            self.assertEqual(client.get("/claims/missing").status_code, 404)

    def test_invalid_pdf_returns_422(self):
        with TestClient(create_app(self.store)) as client:
            request = claim().model_dump(mode="json")
            request["bills"] = [{"pdf_base64": "not valid base64"}]
            self.assertEqual(client.post("/claims", json=request).status_code, 422)

    def test_exact_and_near_duplicates(self):
        original = self.store.submit(claim())
        exact = self.store.submit(claim("C-102", bills=[receipt(vendor="LOTUS-TABLE")]))
        near = self.store.submit(claim("C-103", bills=[receipt(amount="501.00")], employee_id="E-103"))
        self.assertEqual((original.decision, exact.decision, near.decision),
                         ("approve", "reject", "needs_more_info"))
        self.assertEqual((exact.rule_id, near.rule_id), ("R11", "R11"))
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) AS n FROM bill").fetchone()["n"], 2)

    def test_cap_checks_concurrent_claims(self):
        claims = [claim(f"C-{number}", bills=[receipt(number=f"B{number}")]) for number in range(201, 203)]
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(self.store.submit, claims))
        self.assertCountEqual([(result.decision, result.rule_id) for result in results],
                              [("approve", "R6"), ("reject", "R6")])
        successor = self.store.submit(claim("C-203", bills=[receipt(number="B203", amount="300.00")]))
        self.assertEqual(successor.decision, "approve")

    def test_failed_audit_insert_rolls_back_claim_and_decision(self):
        with self.store.connect() as db:
            db.execute("ALTER TABLE audit_log ADD CONSTRAINT fail_test CHECK (false)")
        with self.assertRaises(psycopg.errors.CheckViolation):
            self.store.submit(claim())
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) AS n FROM claim").fetchone()["n"], 0)
            self.assertEqual(db.execute("SELECT count(*) AS n FROM decision").fetchone()["n"], 0)
