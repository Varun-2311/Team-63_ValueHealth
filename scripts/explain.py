"""Capture actual query plans on an isolated, seeded database.

History comes from the generated history file. Live claims, bills, decisions and the employee
register are synthetic bulk rows (generate_series), so every index has enough rows to matter.
"""

import argparse
from pathlib import Path

from scripts.database import isolated_store, load_history
from src.store import ROOT, database_url

QUERIES = {
    "claims_by_employee": (
        "SELECT category, amount FROM claim_history WHERE employee_id=%s AND bill_date BETWEEN %s AND %s",
        ("H-0001", "2026-02-01", "2026-02-28"),
    ),
    "daily_meal_total": (
        "SELECT bill_date, sum(amount) FROM claim_history WHERE employee_id=%s AND bill_date=%s "
        "AND category='meal' GROUP BY bill_date", ("E-C09-01", "2026-12-02"),
    ),
    "duplicate_identity": (
        "SELECT history_id FROM claim_history WHERE (vendor_key, bill_key, bill_date, amount)=(%s,%s,%s,%s)",
        ("canopytable1", "c15011", "2026-12-02", "500.00"),
    ),
    # The live-claims half of the meal-cap query (src/store.py MEAL_TOTALS):
    # served by ix_claim_employee (claims of one employee) and ix_bill_claim_day (their meal bills).
    "live_meal_total": (
        "SELECT b.bill_date, sum(b.amount) FROM bill b JOIN claim c USING (claim_id) "
        "LEFT JOIN decision d USING (claim_id) WHERE c.employee_id=%s AND b.category='meal' "
        "AND b.bill_date = ANY(%s::date[]) AND (b.claim_id=%s OR d.decision='approve') GROUP BY b.bill_date",
        ("L-0042", ["2026-11-03"], "LC-000042"),
    ),
    # Primary-key lookups: no extra index is needed, and the plans show why.
    "employee_grade": ("SELECT grade FROM employee WHERE employee_id=%s", ("L-0042",)),
    "policy_rule": ("SELECT body FROM policy_rule WHERE version=%s AND rule_id=%s", (1, "R6")),
}

LIVE_ROWS = """
INSERT INTO policy_rule (version, rule_id, body) VALUES (1, 'R6', 'Meal cap.') ON CONFLICT DO NOTHING;
INSERT INTO employee (employee_id, grade, manager_id)
SELECT format('L-%s', lpad(e::text, 4, '0')), 'G2', 'M-1' FROM generate_series(1, 2000) e;
INSERT INTO claim (claim_id, employee_id, grade, submitted_at)
SELECT format('LC-%s', lpad(n::text, 6, '0')), format('L-%s', lpad((n % 2000)::text, 4, '0')), 'G2',
       timestamptz '2026-01-01' + n * interval '10 minutes'
FROM generate_series(1, 50000) n;
INSERT INTO bill (claim_id, ordinal, vendor, bill_number, bill_date, amount, category, extracted)
SELECT format('LC-%s', lpad(n::text, 6, '0')), o, format('Vendor %s', n % 300), format('B-%s-%s', n, o),
       date '2026-01-01' + (n % 330), 100 + (n * 7 + o) % 900, CASE o WHEN 1 THEN 'meal' ELSE 'cab' END, '{}'
FROM generate_series(1, 50000) n, generate_series(1, 2) o;
INSERT INTO decision (claim_id, decision, rule_id, policy_version, reason, model_version)
SELECT claim_id, 'approve', 'R6', 1, 'synthetic', 'synthetic' FROM claim WHERE claim_id LIKE 'LC-%%';
"""
TABLES = ("claim_history", "claim", "bill", "decision", "employee", "policy_rule")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", type=Path, default=Path(".data/history.csv"))
    parser.add_argument("--output", type=Path, default=Path(".data/query-plans"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with isolated_store(database_url()) as store:
        with store.connect() as db:
            db.execute((ROOT / "db/schema.sql").read_text(encoding="utf-8"))
            db.execute((ROOT / "db/migrations/002_policy_v2.sql").read_text(encoding="utf-8"))
            db.execute(LIVE_ROWS.replace("%%", "%"))
        load_history(store, args.history)
        with store.connect(autocommit=True) as db:
            version = db.execute("SHOW server_version").fetchone()["server_version"]
            count = db.execute("SELECT count(*) AS count FROM claim_history").fetchone()["count"]
            bills = db.execute("SELECT count(*) AS count FROM bill").fetchone()["count"]
            for phase in ("before", "after"):
                if phase == "after":
                    db.execute((ROOT / "db/indexes.sql").read_text(encoding="utf-8"))
                for table in TABLES:
                    db.execute(f"VACUUM ANALYZE {table}")
                for name, (query, params) in QUERIES.items():
                    rows = db.execute(f"EXPLAIN (ANALYZE, BUFFERS) {query}", params).fetchall()
                    plan = "\n".join(row["QUERY PLAN"] for row in rows)
                    header = f"PostgreSQL {version}; {count} history rows, {bills} live bills; {phase} indexes\n"
                    report = args.output / f"{name}_{phase}.txt"
                    report.write_text(header + plan + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
