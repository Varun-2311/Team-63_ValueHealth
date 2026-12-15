"""Capture actual query plans on an isolated, seeded history table."""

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
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", type=Path, default=Path(".data/history.csv"))
    parser.add_argument("--output", type=Path, default=Path(".data/query-plans"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with isolated_store(database_url()) as store:
        with store.connect() as db:
            db.execute((ROOT / "db/schema.sql").read_text(encoding="utf-8"))
        load_history(store, args.history)
        with store.connect(autocommit=True) as db:
            version = db.execute("SHOW server_version").fetchone()["server_version"]
            count = db.execute("SELECT count(*) AS count FROM claim_history").fetchone()["count"]
            for phase in ("before", "after"):
                if phase == "after":
                    db.execute((ROOT / "db/indexes.sql").read_text(encoding="utf-8"))
                db.execute("VACUUM ANALYZE claim_history")
                for name, (query, params) in QUERIES.items():
                    rows = db.execute(f"EXPLAIN (ANALYZE, BUFFERS) {query}", params).fetchall()
                    plan = "\n".join(row["QUERY PLAN"] for row in rows)
                    header = f"PostgreSQL {version}; {count} rows; {phase} indexes\n"
                    report = args.output / f"{name}_{phase}.txt"
                    report.write_text(header + plan + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
