# Expense Claim Checker

Team 63, Track A (LLM / RAG). The checker reviews synthetic meal, cab, hotel and train claims against a numbered reimbursement policy and returns a decision (approve, reject or needs more info), the rule it rests on and a plain-language reason.

**The model reads bills; code decides.** Regex reads the printed facts. An optional LLM fills only what regex cannot read: an amount written in words, an indirectly named prohibited item, or a category that is not printed. It must quote the bill word for word as evidence. Deterministic rules and PostgreSQL make every decision: cross-claim meal totals, duplicate bills and the employee register all live in SQL. PostgreSQL full-text search retrieves the policy clauses behind each decision.

## Start locally

With Python 3.11, Docker and Docker Compose available, run from the repository root:

    python -m scripts.run

Once the stack is running, open it in your browser (these links work only while the app runs on your machine):

- Dashboard: [http://localhost:8000/](http://localhost:8000/)
- API reference: [http://localhost:8000/docs](http://localhost:8000/docs)

On first startup the stack seeds 50,000 synthetic history rows and the employee register. No model credentials are needed: without them the checker uses the regex reader only.

Try the sample claim in [examples/meal-claim.json](examples/meal-claim.json):

    curl.exe -X POST http://127.0.0.1:8000/claims -H "Content-Type: application/json" --data-binary "@examples/meal-claim.json"

Use `curl` in place of `curl.exe` on Linux or macOS. The sample uses a fixed claim ID; change it, and the bill number, to submit another claim.

### Optional LLM reader

Copy `.env.example` to `.env` (git-ignored) and set the three `LLM_` variables to any OpenAI-compatible endpoint. Our results use Gemini's free tier:

    LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
    LLM_API_KEY=<your key>
    LLM_MODEL=gemini-3.5-flash-lite
    LLM_MIN_INTERVAL=2

Then recreate the API service. Responses are cached on disk, so evaluation reruns use no quota. If the model fails or times out, the claim is decided from regex alone and the audit record marks extraction as degraded.

### Dashboard

The API serves a static dashboard at `/` (`src/static/`). It shows live `/health` and `/version` status, submits claims with every `POST /claims` field (bill text or PDF upload, sample presets, client-side validation), and looks up a stored claim with its decision, audit record, register check, findings and retrieved policy clauses.

## Results

### Final test run (sealed splits, run once)

Run once at commit `a74a449`, after all development work. Predictions and metrics are in [results/final/](results/final/).

| System | test (32) | hard-test (68) | v2-test (28) |
| --- | ---: | ---: | ---: |
| Majority baseline | 56.2% | 26.5% | 28.6% |
| Threshold heuristic | 31.2% | 32.4% | 32.1% |
| Checker, regex only | **100%** | **58.8%** | **100%** |
| Checker, regex + LLM | **100%** | not completed | not completed |

**Hard-test is the headline finding.** On the receipt layouts seen in dev the checker scores 31/34; on the two layouts held back for test it scores 9/34. The decision logic holds (100% on test and v2-test), but the regex reader does not generalise to new receipt formats: unseen layouts label fields differently (`Invoice No`, `Bill Date`, `Total Payable`), so the bill number, total and GSTIN are not found and 25 of the 28 errors are R1 (missing fields). The LLM runs on hard-test and v2-test stopped when the Gemini free tier's 500 requests a day ran out; their partial output was discarded. The reader was then fixed without a model, as below.

### After the final run: fixing the reader, measured on a new sealed layout

Hard-test had now been seen, so it could not measure a fix fairly. We first added a sixth receipt layout whose labels no dev or hard-test layout uses (`Outlet`, `Order No.`, `Dated`, `GST Regn No`, `Bill Amount - INR`), generated one claim per hard scenario on it, and sealed those labels (`b7c1059`, tag `test-sealed-layout`) before changing the extractor. The fix (`eaa44de`) gives each field a general receipt vocabulary and more tolerant separators, and needs no model. Outputs: [results/layout/](results/layout/).

| Split | Before the fix | After the fix |
| --- | ---: | ---: |
| **layout-test (34, sealed before the fix)** | 26.5% | **91.2%** |
| hard-test (68), *not held-out after the final run* | 58.8% | 85.3% |
| test (32) / v2-test (28) | 100% / 100% | 100% / 100% |
| dev / hard-dev / v2-dev | 100% / 93.1% / 100% | unchanged |

The three layout-test errors left are the regex limits the LLM reader fixes on hard-dev: a total in words, an indirectly named drink and an unprinted category. Caveat: the same agent chose the new layout's wording and the vocabulary, so layout-test is a weaker held-out check than one written by someone else.

### Development splits

Decision accuracy on the development splits, where all tuning happened.

| System | dev (96) | hard-dev (102) | v2-dev (42) |
| --- | ---: | ---: | ---: |
| Majority baseline | 56.2% | 26.5% | 28.6% |
| Threshold heuristic | 31.2% | 45.1% | 40.5% |
| LLM decides alone (B2) | – | 62.7% | 54.8% |
| Checker, regex only | 100% | 93.1% | 100% |
| **Checker, regex + LLM** | **100%** | **100%** | **100%** |

- **dev** is the original generated set; **hard-dev** adds messy cases (amounts in words, hidden alcohol, GSTIN typos, near-duplicates, unseen layouts, PDF bills, prompt injection); **v2-dev** tests the kickoff rules under policy v2.
- **B2** gives `gemini-3.5-flash-lite` the policy text, claim form and bills and asks for the decision. It cannot see history or the register, and even on claims that need no database it gets about a quarter to a third wrong (69.0% on hard-dev, 76.7% on v2-dev).
- Two acceptance bugs in the LLM path were found and fixed on hard-dev, so 100% there is optimistic. Hard-test puts half its claims on two receipt layouts never seen in dev.
- **Retrieval:** PostgreSQL full-text search puts the correct rule in its top three for 93.75% of dev claims, against 81.25% for plain word overlap.

Details, error analysis and how to reproduce every number: [docs/evaluation.md](docs/evaluation.md). The receipt-category classifier is evaluated separately in the [model card](docs/model-card.md).

## Schema and indexes

Tables: `claim`, `bill`, `decision`, `policy_rule`, `audit_log`, `claim_history` and, from policy v2, `employee`. Amounts are exact decimals. The claim, its decision and the audit record are written in one transaction, and each decision references the `(version, rule_id)` it used.

Every index has a query it serves and a captured plan (50,000 history rows, 50,000 live claims, PostgreSQL 16):

| Index | Query it serves | Before | After |
| --- | --- | ---: | ---: |
| `ux_bill_identity` (partial, unique) | Duplicate bill check (R11), enforced by `ON CONFLICT` | – | – |
| `ux_history_identity` (unique) | Bill already settled in history | 4.78 ms | 0.035 ms |
| `ix_history_employee_date` (covering) | An employee's claims in a date range | 3.77 ms | 0.037 ms |
| `ix_history_meals` (partial, meals only) | Settled meal total for an employee and day (R6) | 2.92 ms | 0.040 ms |
| `ix_claim_employee` + `ix_bill_claim_day` (partial) | Live meal total for an employee and day (R6) | 4.64 ms | 0.25 ms |

Lookups that need no new index: the employee register and policy rules are read by primary key, and `policy_rule` has 26 rows, so a sequential scan is the right plan. Rationale and partitioning notes: [docs/data-model.md](docs/data-model.md). Plans: [docs/query_plans/](docs/query_plans/), regenerated with `python -m scripts.explain`.

## Policy versions

[Policy v1](data/policy_v1.md) has 12 numbered rules. [Policy v2](data/policy_v2.md) is the kickoff change, recorded in [docs/kickoff-requirements.md](docs/kickoff-requirements.md):

- **R13**: a weekend bill needs a manager note.
- **R14**: the employee must be in the register, and the grade on the form must match it.
- **Grade-based caps**: meal caps of ₹800 / ₹1,000 / ₹1,500 per day and hotel caps of ₹4,000 / ₹5,500 / ₹7,500 per night, for G1–G2 / G3 / G4–G5.

The data-layer change is an additive migration ([002_policy_v2.sql](db/migrations/002_policy_v2.sql)): an `employee` table and a nullable `claim.manager_note`. The service decides under v2 by default; `POLICY_VERSION=1` selects v1. `python -m evaluation.policy_diff` shows which dev decisions change between versions.

## Who built what

| Member | Built |
| --- | --- |
| Kanishk Rungta | The initial pipeline: data foundation, bill extraction, PostgreSQL policy engine and store, API, evaluation harness and one-command run. PostgreSQL full-text policy retrieval, grounded explanations and the Naive Bayes receipt classifier. The classifier training guide |
| Varun Suresh | Branch and PR workflow, and pre-merge review (found and fixed the rupee-sign corruption). The hard dataset and its seal. Policy v2, the register migration and the v2 seal. LLM extraction and the LLM-only baseline. Query-plan evidence, the sealed-access test, `AI_USAGE.md` and these docs |
| Rohit | The QA test suite and the fixes it found (empty `POLICY_VERSION` crash, 503 on database errors, a field line read as the vendor). The dashboard. The classifier training and evaluation pipeline and its model card |

How we used AI agents, and where they were wrong: [AI_USAGE.md](AI_USAGE.md).

## Known limitations

- Synthetic data only. Receipts are template-generated, in INR, in a few fixed layouts; there is no OCR for scanned images.
- No authentication on the API, and a global advisory lock serialises decisions, which limits write throughput.
- The LLM reader adds 2–8 s per bill on the free tier, and its answers are only as good as its quotes: a fact it does not quote is ignored.
- The improved classifier in the model card is not yet wired into the live extractor.
- No rules were announced at kickoff, so policy v2 adopts the brief's example and two rules we chose.

Full list: [docs/limitations.md](docs/limitations.md).

## Verify and evaluate

    docker compose exec -e TEST_DATABASE_URL=postgresql:///expense api python -m unittest discover -v
    docker compose exec api python -m evaluation.run --split hard-dev
    docker compose exec api python -m evaluation.run --split hard-dev --llm
    docker compose exec api python -m evaluation.llm_baseline --split hard-dev
    docker compose exec api python -m scripts.explain

Evaluation and plan capture use disposable database schemas. Each test split's labels were committed and tagged before any engine change (`test-sealed-v1`, `test-sealed-hard`, `test-sealed-v2`), and a test fails if service code references them.

## Project reference

- [Architecture](docs/architecture.md), [API reference](docs/api.md) and [runbook](docs/runbook.md)
- [Data model and index rationale](docs/data-model.md) and [synthetic data](DATA.md)
- [Evaluation](docs/evaluation.md) and [known limitations](docs/limitations.md)
- [Classifier training](TRAINING.md) and [model card](docs/model-card.md)
