"""Smoke and API integration tests for the FastAPI expense claim dashboard."""

import os
import unittest

from fastapi.testclient import TestClient

from scripts.database import isolated_store
from src.api import create_app
from tests.test_checker import claim, receipt

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")


class FrontendSmokeTests(unittest.TestCase):
    def test_dashboard_html_and_static_assets_served(self):
        class DummyStore:
            policy_version = 2

            def health(self):
                return True

        with TestClient(create_app(DummyStore())) as client:
            home = client.get("/")
            self.assertEqual(home.status_code, 200)
            self.assertIn("Team 63", home.text)
            self.assertIn("/static/app.js", home.text)
            self.assertIn("/static/styles.css", home.text)
            self.assertIn("/docs", home.text)

            css = client.get("/static/styles.css")
            self.assertEqual(css.status_code, 200)
            self.assertIn(".decision-banner", css.text)

            js = client.get("/static/app.js")
            self.assertEqual(js.status_code, 200)
            self.assertIn("fetchJson(\"/claims\"", js.text)
            self.assertNotIn("LLM_API_KEY", js.text)


@unittest.skipUnless(TEST_DATABASE_URL, "Set TEST_DATABASE_URL to enable PostgreSQL integration tests.")
class FrontendApiIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.store = self.enterContext(isolated_store(TEST_DATABASE_URL, policy_version=2))
        self.store.initialize()
        with self.store.connect() as db:
            db.execute("INSERT INTO employee VALUES ('example-employee', 'G2', 'M-001')")

    def test_dashboard_end_to_end_claim_flows(self):
        with TestClient(create_app(self.store)) as client:
            self.assertEqual(client.get("/").status_code, 200)
            self.assertEqual(client.get("/health").json(), {"status": "ok"})
            self.assertEqual(client.get("/version").json()["policy_version"], 2)

            # 1. Approved meal claim
            ok_req = claim("FE-OK-1", employee_id="example-employee", grade="G2").model_dump(mode="json")
            ok_res = client.post("/claims", json=ok_req)
            self.assertEqual(ok_res.status_code, 201)
            self.assertEqual(ok_res.json()["decision"], "approve")
            self.assertEqual(client.get("/claims/FE-OK-1/audit").status_code, 200)
            self.assertEqual(client.get("/claims/FE-OK-1/explanation").status_code, 200)

            # 2. Weekend without manager note -> needs_more_info R13
            wk_bill = receipt(number="WK-1").replace("03/12/2026", "05/12/2026")
            wk_req = claim(
                "FE-WK-1", employee_id="example-employee", grade="G2",
                travel_start="2026-12-05", travel_end="2026-12-06",
                submitted_at="2026-12-07T10:00:00+05:30", bills=[wk_bill],
            ).model_dump(mode="json")
            wk_res = client.post("/claims", json=wk_req)
            self.assertEqual((wk_res.json()["decision"], wk_res.json()["rule_id"]), ("needs_more_info", "R13"))

            # 3. Unregistered employee -> needs_more_info R14
            unreg_req = claim("FE-UNR-1", employee_id="NO-SUCH-EMP", bills=[receipt(number="UNR-1")]).model_dump(mode="json")
            unreg_res = client.post("/claims", json=unreg_req)
            self.assertEqual((unreg_res.json()["decision"], unreg_res.json()["rule_id"]), ("needs_more_info", "R14"))

            # 4. G2 meal over 800 cap -> reject R6
            over_req = claim(
                "FE-OVER-1", employee_id="example-employee", grade="G2",
                bills=[receipt(number="OVR-1", amount="800.01")],
            ).model_dump(mode="json")
            over_res = client.post("/claims", json=over_req)
            self.assertEqual((over_res.json()["decision"], over_res.json()["rule_id"]), ("reject", "R6"))
