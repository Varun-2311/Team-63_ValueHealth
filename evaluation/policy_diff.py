"""Re-decide development claims under policy v1 and v2 and list every decision that changes.

Development splits only: the sealed test labels are never read here.
"""

import argparse
import json
from pathlib import Path

from evaluation.run import predict


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path(".data"))
    parser.add_argument("--splits", nargs="+", default=["dev", "hard-dev"], choices=("dev", "hard-dev"))
    args = parser.parse_args()
    report = {}
    for split in args.splits:
        before = predict(args.data, split, 1)["checker"]
        after = predict(args.data, split, 2)["checker"]
        changed = {claim: {"v1": before[claim], "v2": after[claim]} for claim in sorted(before)
                   if before[claim] != after[claim]}
        report[split] = {"claims": len(before), "changed": len(changed), "changes": changed}
        print(f"{split}: {len(changed)} of {len(before)} decisions change under policy v2")
        for claim, change in changed.items():
            print(f"  {claim}: {change['v1'][0]} {change['v1'][1]} -> {change['v2'][0]} {change['v2'][1]}")
    output = args.data / "results" / "policy_diff.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
