# Expense Claim Checker

For classifier development, see the [training handoff](TRAINING.md) and [model card](docs/model-card.md).

Track A prototype for reviewing synthetic meals, cabs, hotels and train claims. The checker extracts facts from bill text or text-based PDFs, evaluates a numbered reimbursement policy, and returns a decision, citation and reason. PostgreSQL enforces duplicate identity and computes cross-claim meal totals. The claim, decision and audit record are saved together.

## Start locally

With Python 3.11, Docker and Docker Compose available, run from the repository root:

    python -m scripts.run

Open the interactive API reference at [localhost:8000/docs](http://127.0.0.1:8000/docs). The stack seeds 50,000 synthetic history rows on first startup. No model credentials are needed for the default local extractor.

Try a sample claim with [examples/meal-claim.json](examples/meal-claim.json):

    curl.exe -X POST http://127.0.0.1:8000/claims -H "Content-Type: application/json" --data-binary "@examples/meal-claim.json"

Use 'curl' in place of 'curl.exe' on Linux or macOS. The sample uses a fixed ID. Change it to submit an independent example, and change the bill number to avoid a duplicate bill.

## Verify and evaluate

    docker compose exec -e TEST_DATABASE_URL=postgresql:///expense api python -m unittest discover -v
    docker compose exec api python -m evaluation.run --split dev
    docker compose exec api python -m scripts.explain

Evaluation and query-plan capture use disposable database schemas. The held-out split was committed with seed 63 before the extractor and engine. The repository's predictions columns are temporary until the official starter template is available. See the [evaluation guide](docs/evaluation.md) for scoring and final evaluation.

## Project reference

- [Architecture](docs/architecture.md) and [numbered reimbursement policy](data/policy_v1.md)
- [Data model and index rationale](docs/data-model.md) and [synthetic data documentation](DATA.md)
- [API reference](docs/api.md) and [runbook](docs/runbook.md)
- [Evaluation](docs/evaluation.md) and [known limitations](docs/limitations.md)
- [Kickoff requirements](docs/kickoff-requirements.md) and [policy v2](data/policy_v2.md): weekend manager note (R13), employee register check (R14), grade-based meal and hotel caps

The initial branches are stacked in dependency order. The bootstrap branch integrates the data foundation, extraction, PostgreSQL policy engine, API and evaluation, and reproducible setup.

## Receipt classification and retrieval

When the category is missing, the extractor can use a local multinomial Naive Bayes classifier trained on independent synthetic descriptions. It abstains when evidence is weak. Explicit categories and recognized vendor patterns take priority. Generated development receipts already carry categories, so the decision benchmark does not measure classifier generalization.

PostgreSQL ranks the top three policy clauses using English full-text search over extracted facts and database signals. The API returns retrieved_rules and explanation. GET /claims/{claim_id}/explanation optionally calls the configured model with those clauses and the fixed decision. The response must cite the right rule and quote a complete sentence verbatim. Failed validation or missing credentials use the local explanation. See [retrieval results](docs/evaluation.md).
