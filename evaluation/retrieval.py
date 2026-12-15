"""Compare exact keywords and PostgreSQL stemming on identical synthetic dev inputs."""
import csv
import json
import re
from pathlib import Path

from scripts.database import isolated_store, load_history
from src.models import ClaimInput
from src.store import database_url


def keywords(terms, rules):
    words = set(word.lower() for word in terms)
    scores = []
    for rule in rules:
        overlap = words.intersection(re.findall("[a-z]+", rule["body"].lower()))
        if overlap:
            scores.append((-len(overlap), rule["rule_id"]))
    return [rule for _, rule in sorted(scores)[:3]]


def main():
    data = Path(".data")
    rankings = {}
    with isolated_store(database_url()) as store:
        store.initialize()
        load_history(store, data / "history.csv")
        with store.connect() as db:
            rules = db.execute("SELECT rule_id, body FROM policy_rule WHERE version=1").fetchall()
        claims = [ClaimInput.model_validate_json(line) for line in (data / "dev.jsonl").read_text().splitlines()]
        for claim in sorted(claims, key=lambda c: (c.submitted_at, c.claim_id)):
            result = store.submit(claim)
            terms = store.get_audit(claim.claim_id)["payload"]["search_terms"]
            rankings[claim.claim_id] = {
                "keywords": keywords(terms, rules),
                "full_text": [hit.rule_id for hit in result.retrieved_rules],
            }
    with (data / "dev_labels.csv").open() as stream:
        labels = {row["claim_id"]: row["rule_id"] for row in csv.DictReader(stream)}
    assert rankings.keys() == labels.keys()
    for method in ("keywords", "full_text"):
        misses = [key for key, expected in labels.items() if expected not in rankings[key][method]]
        print(json.dumps({"method": method, "claims": len(labels),
                          "hit_at_3": 1 - len(misses) / len(labels), "misses": misses}))


if __name__ == "__main__":
    main()
