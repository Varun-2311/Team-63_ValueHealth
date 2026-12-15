import os
import re
from datetime import date
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from src.extract import EXTRACTOR_VERSION, ExtractionProvider, extract_bill
from src.models import ClaimInput, Decision, ExtractedBill
from src.retrieval import explain, retrieve, search_terms
from src.rules import LATEST_POLICY_VERSION, POLICIES, DatabaseFindings, decide

ROOT = Path(__file__).resolve().parent.parent
# Serialize the read/decide/write sequence in the starter. The index independently enforces uniqueness.
LOCK_KEY = 63012026
POLICY_RULE_COUNTS = {1: 12, 2: 14}
DEFAULT_DATABASE_URL = "postgresql://expense:expense@localhost:5433/expense"
DUPLICATE_PREDICATE = "vendor_key <> '' AND bill_key <> '' AND bill_date IS NOT NULL AND amount IS NOT NULL"


def database_url() -> str:
    return os.getenv("DATABASE_URL") or ("" if os.getenv("PGHOST") else DEFAULT_DATABASE_URL)

MEAL_TOTALS = """
    SELECT bill_date, sum(amount) AS total
    FROM (
        SELECT bill_date, amount FROM claim_history
        WHERE employee_id = %s AND category = 'meal' AND bill_date = ANY(%s::date[])
        UNION ALL
        SELECT b.bill_date, b.amount
        FROM bill b JOIN claim c USING (claim_id) LEFT JOIN decision d USING (claim_id)
        WHERE c.employee_id = %s AND b.category = 'meal' AND b.bill_date = ANY(%s::date[])
          AND (b.claim_id = %s OR d.decision = 'approve')
    ) meals
    GROUP BY bill_date
"""


class ClaimExists(ValueError):
    pass


def normalize(value: str | None) -> str:
    return re.sub("[^a-zA-Z0-9]", "", value or "").lower()


class Store:
    def __init__(self, dsn: str, schema: str = "public", policy_version: int = LATEST_POLICY_VERSION):
        if not re.fullmatch("[a-z_][a-z_0-9]{0,62}", schema):
            raise ValueError("Invalid database schema name.")
        if policy_version not in POLICIES:
            raise ValueError(f"Unknown policy version {policy_version}.")
        self.dsn = dsn
        self.schema = schema
        self.policy_version = policy_version

    def connect(self, *, autocommit=False):
        return psycopg.connect(self.dsn, row_factory=dict_row, connect_timeout=4,
                               options=f"-c search_path={self.schema}", autocommit=autocommit)

    def initialize(self) -> None:
        with self.connect() as db:
            db.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
            db.execute((ROOT / "db/schema.sql").read_text(encoding="utf-8"))
            db.execute((ROOT / "db/indexes.sql").read_text(encoding="utf-8"))
            for migration in sorted((ROOT / "db/migrations").glob("*.sql")):
                db.execute(migration.read_text(encoding="utf-8"))
            for version, expected in POLICY_RULE_COUNTS.items():
                policy = (ROOT / f"data/policy_v{version}.md").read_text(encoding="utf-8")
                rows = re.findall(r"^\| (R\d+) \| (.+?) \|", policy, re.M)
                if len(rows) != expected:
                    raise ValueError(f"Expected {expected} rules in policy v{version}.")
                with db.cursor() as cursor:
                    cursor.executemany("INSERT INTO policy_rule VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                                       [(version, rule_id, text) for rule_id, text in rows])

    def health(self) -> bool:
        with self.connect() as db:
            return db.execute("SELECT EXISTS (SELECT 1 FROM policy_rule LIMIT 1) AS ready").fetchone()["ready"]

    def submit(self, claim: ClaimInput, provider: ExtractionProvider | None = None) -> Decision:
        bills = [extract_bill(source, provider) for source in claim.bills]
        model_version = provider.model_version if provider else EXTRACTOR_VERSION
        return self.record(claim, bills, model_version)

    def record(self, claim: ClaimInput, bills: list[ExtractedBill], model_version: str) -> Decision:
        with self.connect() as db:
            db.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
            start, end = claim.travel_start, claim.travel_end
            if start and end and start > end:
                start = end = None
            row = db.execute("""
                INSERT INTO claim (claim_id, employee_id, grade, trip_purpose, travel_start, travel_end,
                                   submitted_at, prior_approval_ref, manager_note)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (claim_id) DO NOTHING RETURNING claim_id
            """, (claim.claim_id, claim.employee_id, claim.grade, claim.trip_purpose, start, end,
                  claim.submitted_at, claim.prior_approval_ref, claim.manager_note)).fetchone()
            if row is None:
                raise ClaimExists(claim.claim_id)
            registered = db.execute("SELECT grade FROM employee WHERE employee_id = %s",
                                    (claim.employee_id,)).fetchone()
            context = DatabaseFindings(registered_grade=registered["grade"] if registered else None)
            dates: set[date] = set()
            for ordinal, bill in enumerate(bills, 1):
                duplicate = self._save_bill(db, claim.claim_id, ordinal, bill)
                if duplicate:
                    context.duplicates[ordinal] = duplicate
                if bill.category == "meal" and bill.bill_date:
                    dates.add(bill.bill_date)
            if dates:
                date_list = sorted(dates)
                totals = db.execute(MEAL_TOTALS, (claim.employee_id, date_list, claim.employee_id,
                                                date_list, claim.claim_id)).fetchall()
                context.meal_totals = {item["bill_date"]: item["total"] for item in totals}
            terms = search_terms(claim, bills, context)
            hits = retrieve(db, self.policy_version, terms)
            primary, findings = decide(claim, bills, context, POLICIES[self.policy_version])
            explanation = explain(primary, hits)
            rule = db.execute("SELECT body FROM policy_rule WHERE version = %s AND rule_id = %s",
                              (self.policy_version, primary.rule_id)).fetchone()
            decided = db.execute("""
                INSERT INTO decision (claim_id, decision, rule_id, policy_version, reason, model_version)
                VALUES (%s, %s, %s, %s, %s, %s) RETURNING *
            """, (claim.claim_id, primary.decision, primary.rule_id, self.policy_version, primary.reason,
                  model_version)).fetchone()
            payload = {
                "retrieved_rules": hits, "explanation": explanation, "search_terms": terms,
                "citation_hit": any(hit["rule_id"] == primary.rule_id for hit in hits),
                "findings": [finding.model_dump(mode="json") for finding in findings],
                "bills": [bill.model_dump(mode="json") for bill in bills], "policy_text": rule["body"],
                "model_version": model_version, "policy_version": self.policy_version,
                "degraded": any(bill.degraded for bill in bills),
            }
            db.execute("INSERT INTO audit_log (claim_id, event, payload) VALUES (%s, 'decision', %s)",
                       (claim.claim_id, Jsonb(payload)))
            return Decision(**decided, retrieved_rules=hits, explanation=explanation, findings=findings, policy_text=rule["body"])

    @staticmethod
    def _save_bill(db, claim_id: str, ordinal: int, bill: ExtractedBill) -> str | None:
        vendor, number = normalize(bill.vendor), normalize(bill.bill_number)
        duplicate = None
        if vendor and number and bill.bill_date and bill.amount is not None:
            settled = db.execute("""
                SELECT EXISTS (
                    SELECT 1 FROM claim_history
                    WHERE (vendor_key, bill_key, bill_date, amount) = (%s, %s, %s, %s)
                ) AS exact
            """, (vendor, number, bill.bill_date, bill.amount)).fetchone()
            if settled["exact"]:
                return "exact"
            similar = db.execute(f"""
                SELECT EXISTS (
                    SELECT 1 FROM claim_history WHERE vendor_key = %s AND bill_key = %s
                    UNION ALL
                    SELECT 1 FROM bill WHERE vendor_key = %s AND bill_key = %s
                    AND {DUPLICATE_PREDICATE}
                ) AS matched
            """, (vendor, number, vendor, number)).fetchone()
            if similar["matched"]:
                duplicate = "near"
        inserted = db.execute(f"""
            INSERT INTO bill (claim_id, ordinal, vendor, bill_number, bill_date, amount, category, extracted)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (vendor_key, bill_key, bill_date, amount) WHERE {DUPLICATE_PREDICATE}
            DO NOTHING RETURNING ordinal
        """, (claim_id, ordinal, bill.vendor, bill.bill_number, bill.bill_date, bill.amount, bill.category,
              Jsonb(bill.model_dump(mode="json")))).fetchone()
        return "exact" if inserted is None else duplicate

    def get_decision(self, claim_id: str) -> Decision | None:
        with self.connect() as db:
            row = db.execute("""
                SELECT d.*, COALESCE(a.payload->'retrieved_rules', '[]'::jsonb) AS retrieved_rules,
                       a.payload->>'explanation' AS explanation, a.payload->'findings' AS findings, p.body AS policy_text
                FROM decision d JOIN policy_rule p ON (p.version, p.rule_id) = (d.policy_version, d.rule_id)
                JOIN audit_log a USING (claim_id) WHERE d.claim_id = %s AND a.event = 'decision'
            """, (claim_id,)).fetchone()
            return Decision(**row) if row else None

    def get_audit(self, claim_id: str) -> dict | None:
        with self.connect() as db:
            return db.execute("SELECT event, payload, created_at FROM audit_log WHERE claim_id = %s",
                              (claim_id,)).fetchone()
