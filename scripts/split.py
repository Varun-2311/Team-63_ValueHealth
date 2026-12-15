"""Reproduce the checked-in, stratified split from a public seed."""

import argparse
import json
import random
from pathlib import Path

from data.scenarios import SCENARIOS

SEED = 63


def make_split(seed: int) -> dict:
    rng = random.Random(seed)
    splits = {"dev": [], "test": []}
    for index, _ in enumerate(SCENARIOS, start=1):
        test_variants = set(rng.sample(range(1, 9), 2))
        for variant in range(1, 9):
            split = "test" if variant in test_variants else "dev"
            splits[split].append(f"C{index:02d}-{variant:02d}")
    return {"seed": seed, **splits}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--output", type=Path, default=Path("data/split.json"))
    args = parser.parse_args()
    args.output.write_text(json.dumps(make_split(args.seed), indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
