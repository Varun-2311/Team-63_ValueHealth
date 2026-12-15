"""Initialize, seed, and create isolated evaluation schemas."""

import argparse
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from psycopg import sql

from src.rules import LATEST_POLICY_VERSION
from src.store import LOCK_KEY, Store, database_url


def load_history(store: Store, path: Path, *, if_empty=False) -> None:
    with store.connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
        present = db.execute("SELECT EXISTS (SELECT 1 FROM claim_history) AS found").fetchone()["found"]
        if present:
            if if_empty:
                return
            raise ValueError("History is already loaded. Use a fresh evaluation schema or --if-empty.")
        with path.open("rb") as history, db.cursor() as cursor:
            with cursor.copy("""
                COPY claim_history (employee_id, bill_date, vendor, bill_number, amount, category)
                FROM STDIN WITH (FORMAT CSV, HEADER MATCH)
            """) as copy:
                while block := history.read(128 * 1024):
                    copy.write(block)


def load_register(store: Store, path: Path) -> int:
    """Add register rows for employees not yet registered (R14, grade-based caps).

    Existing entries are never overwritten, so a running database picks up new employees safely.
    """
    with store.connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
        db.execute("CREATE TEMP TABLE register_load (LIKE employee) ON COMMIT DROP")
        with path.open("rb") as register, db.cursor() as cursor:
            with cursor.copy("""
                COPY register_load (employee_id, grade, manager_id) FROM STDIN WITH (FORMAT CSV, HEADER MATCH)
            """) as copy:
                while block := register.read(128 * 1024):
                    copy.write(block)
        return db.execute("INSERT INTO employee SELECT * FROM register_load ON CONFLICT DO NOTHING").rowcount


def load_seed(store: Store, data: Path, *, if_empty=False) -> None:
    load_history(store, data / "history.csv", if_empty=if_empty)
    load_register(store, data / "employees.csv")


@contextmanager
def isolated_store(dsn: str, policy_version: int = LATEST_POLICY_VERSION):
    public = Store(dsn)
    schema = f"eval_{uuid4().hex}"
    with public.connect() as db:
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    try:
        yield Store(dsn, schema, policy_version)
    finally:
        with public.connect() as db:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path(".data"))
    parser.add_argument("--if-empty", action="store_true")
    args = parser.parse_args()
    store = Store(database_url())
    store.initialize()
    load_seed(store, args.data, if_empty=args.if_empty)


if __name__ == "__main__":
    main()
