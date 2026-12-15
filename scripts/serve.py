import os
import sys
from pathlib import Path

import uvicorn

from scripts import generate
from scripts.database import load_history
from scripts.run import git_sha
from src.store import Store, database_url


def main():
    os.environ.setdefault("GIT_SHA", git_sha())
    sys.argv[1:] = []
    generate.main()
    store = Store(database_url())
    store.initialize()
    load_history(store, Path(".data/history.csv"), if_empty=True)
    uvicorn.run("src.api:app", host="0.0.0.0" if os.getenv("PGHOST") == "database" else "127.0.0.1",
                port=8000)


if __name__ == "__main__":
    main()
