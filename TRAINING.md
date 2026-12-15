# Receipt classifier training handoff

The classifier answers one question per bill. Given the vendor and available item or route descriptions, which expense category fits? The rules engine owns reimbursement decisions. The retrieval benchmark measures policy search separately.

## Start with the baseline

Use Python 3.11 in a fresh virtual environment at the repository root.

    python -m pip install -r requirements.txt
    python -m unittest tests.test_models -v
    python -c "from src.classifier import classify; print(classify('driver toll'))"

The last command should print `cab`. The existing [classifier](src/classifier.py) builds word counts at import from 20 hand-written synthetic phrases, four per class. It uses unique recognized ASCII `[a-z]+` tokens (accented letters and repeated occurrences are ignored/deduplicated), Laplace smoothing and equal priors. It abstains when fewer than two unique in-vocabulary words match or the best score is less than 2.5 times the runner-up in probability space. There is no separate training command yet.

## Build a classifier dataset

1. Generate independent synthetic examples for all five classes. Vary vendor families, item descriptions, abbreviations, spelling, punctuation and missing fields. Include ambiguous examples for abstention checks. Keep real receipts out of the dataset.
2. Use the following proposed JSONL format, with one bill per line.

       {"id":"example-01","group":"ride-layout-a","description":"Copper Loop pickup toll plaza","category":"cab"}
       {"id":"example-02","group":"ambiguous-layout-b","description":"Counter 12 service charge","category":null}

3. Pass only `description` to the model. Reproduce the text assembled by [extract_bill](src/extract.py) from vendor and labelled item, description, particulars and route lines. Note that `extract_bill` skips `classify()` whenever an explicit `category`, `expense type`, or `service` header is present (even if its value is unrecognized). Exclude explicit category labels, IDs, decision labels, rule references and scenario names. Reserve null labels for ambiguity evaluation. Use `other` for a known unsupported expense.
4. Split by template and vendor family before fitting (`group` should encode both or be supplemented by explicit `template`/`vendor_family` metadata). Keep near-duplicates together, record the generator seed and split IDs, and verify that normalized descriptions do not cross splits. Fit preprocessing only on training rows. Choose thresholds on validation rows.
5. Keep the sealed claim sets (`data/sealed/`) outside model selection. The history table supports SQL benchmarks and lacks receipt descriptions. The v1 development claims supply explicit categories, so their decision accuracy cannot measure the fallback classifier. The `hard-dev` split (`scripts/generate_hard.py`) shares `VENDORS` and `FOOD` vocabularies with `hard-test`, so do not treat `hard-dev` as leakage-free classifier training/validation data.

## Integrate the candidate

Keep `classify(description: str) -> str | None` and return `meal`, `cab`, `hotel`, `train`, `other` or `None`. Preserve the extractor's explicit-label and vendor checks. Test both direct classification and the actual fallback path with neutral vendor names and missing category lines.

Compare against the existing baseline on identical rows. A first candidate could use character and word TF-IDF with logistic regression. The model choice belongs to the training owner. Update `MODEL` when behavior changes. The extractor incorporates it into its version. Keep the provenance flag and tests accurate if replacing Naive Bayes.

## Ready for review

- Commit the seeded generator, training and scoring entry points, dependency pins and instructions for rebuilding or loading the model offline. Record the artifact checksum if one is produced.
- Run `python -m unittest discover -v`. Set `TEST_DATABASE_URL` for the PostgreSQL integration suite. Record skipped checks.
- Complete the [model card](docs/model-card.md) with measured results, threshold rationale and representative errors. Link the training commands and evaluation report from the README.
