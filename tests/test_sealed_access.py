"""The service must never read the sealed test labels.

Only evaluation/run.py may open data/sealed/, and only for the one final test run.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEALED = re.compile(r"sealed|test_labels|split(_hard|_v2)?\.json", re.IGNORECASE)


class SealedAccessTests(unittest.TestCase):
    def test_service_code_never_mentions_sealed_data(self):
        offenders = [
            f"{path.relative_to(ROOT)}:{number}"
            for path in sorted((ROOT / "src").rglob("*"))
            if path.is_file() and path.suffix in {".py", ".js", ".html", ".sql"}
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
            if SEALED.search(line)
        ]
        self.assertEqual(offenders, [], "service code must not reach the sealed test labels")


if __name__ == "__main__":
    unittest.main()
