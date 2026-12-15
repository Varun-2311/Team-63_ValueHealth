"""Initialize, seed, and create isolated evaluation schemas."""

import argparse
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from psycopg import sql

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


@contextmanager
def isolated_store(dsn: str):
    public = Store(dsn)
    schema = f"eval_{uuid4().hex}"
    with public.connect() as db:
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    try:
        yield Store(dsn, schema)
    finally:
        with public.connect() as db:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", type=Path, default=Path(".data/history.csv"))
    parser.add_argument("--if-empty", action="store_true")
    args = parser.parse_args()
    store = Store(database_url())
    store.initialize()
    load_history(store, args.history, if_empty=args.if_empty)


if __name__ == "__main__":
    main()
