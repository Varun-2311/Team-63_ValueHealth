# Evaluation

Generate the input files with 'python -m scripts.generate' or start the Compose stack. The reproducible development command is 'python -m evaluation.run --split dev'. It writes a prediction CSV for each system and a JSON report with accuracy, a confusion matrix, scenario slices and individual errors.

The comparison includes a constant classifier that uses the development majority outcome (reject), a simple missing-field and total-threshold heuristic, and the full database-backed checker. The default run uses deterministic extraction so that it can run without secrets or a network model. Each run uses a fresh schema and applies the same settlement history.

| System | Correct decisions | Decision accuracy | Rule accuracy |
| --- | ---: | ---: | ---: |
| Majority baseline | 54 / 96 | 56.25% | 25.00% |
| Threshold heuristic | 30 / 96 | 31.25% | 62.50% |
| Database-backed checker | 96 / 96 | 100.00% | 100.00% |

These results were captured on PostgreSQL 16.16. The checker matched all 16 development scenarios, and the headline score reflects known synthetic layouts and seeded examples. The heuristic misses late submissions, duplicate bills and meal-cap violations because its inputs omit submission dates and other claims. No held-out predictions have been generated for this starter.

For the submission, align the exported columns and outcome strings with the official starter template. After the team freezes its approach, run 'python -m evaluation.run --split test' and commit the sealed-set predictions and results requested by the template. To score saved predictions without rerunning the checker, use 'python -m evaluation.run --split test --predictions PATH'.

## Retrieval on generated development data

Run python -m evaluation.retrieval after generating the dataset. The metric counts the expected rule anywhere in the first three results. Both methods use identical fact-derived terms without the predicted rule ID. Exact word overlap found 78/96 (81.25%). PostgreSQL English full-text ranking found 90/96 (93.75%). Stemming connected singular cab and hotel queries with plural policy wording. Six train claims missed R10 because the clause describes classes without naming the category. The final rule check still returned the correct citation. These results evaluate retrieval alone. The optional model is tested with mock responses.

## Hard development set (before any tuning)

Run 'python -m evaluation.run --split hard-dev'. The command prints and stores results per slice: seen versus unseen layout, and each messy-case tag. Captured on PostgreSQL 16 with the checker as merged at the 'test-sealed-hard' tag:

| System | Correct decisions | Decision accuracy |
| --- | ---: | ---: |
| Majority baseline | 27 / 102 | 26.5% |
| Threshold heuristic | 46 / 102 | 45.1% |
| Database-backed checker | 95 / 102 | 93.1% |

All seven errors are checker limitations. The labels are correct.

| Bucket | Claims | Cause |
| --- | ---: | --- |
| Total in words disagrees with the digits | 3 | The extractor does not read amounts written in words, so R5 is missed and the claim is approved |
| Alcohol named indirectly ('Lager pint', 'Dark rum 60ml') | 3 | The prohibited-item keyword list covers only beer, wine, whisky, vodka and tobacco terms, so R7 is missed |
| No printed category, food items only | 1 | The classifier recognised one food word and abstained, so the claim went to needs more info under R12 |

No held-out (hard-test) predictions have been generated. Unseen-layout performance is unmeasured until the final run.

## Policy v2

The v2 set has 14 scenarios with 5 variants each: 42 development and 28 sealed held-out claims (tag 'test-sealed-v2'). The scenarios exercise R13, R14, the grade-based caps and rule precedence. Each split is scored under the policy its labels were written for: v1 and hard under v1, v2 under v2.

| Development split | v1 rules (before) | v2 engine (after) |
| --- | ---: | ---: |
| v2-dev (42 claims, labelled under v2) | 42.9% | 100.0% |
| v1 dev (96 claims, labelled under v1) | 100.0% | 100.0% under v1 |
| hard-dev (102 claims, labelled under v1) | 93.1% | 93.1% under v1 |

Before v2, every v2-dev error came from a new or amended rule:
- weekend bills without a note were approved;
- grade mismatches and unregistered employees were approved;
- senior meals and hotels within their grade caps were rejected under the flat cap;
- rail claims without a form grade went to needs more info.

The majority and heuristic baselines score 28.6% and 40.5% on v2-dev.

'python -m evaluation.policy_diff' re-decides development claims under both versions:
- **v1 dev:** 0 of 96 decisions change. All bills fall on weekdays, and every claimant is registered at their form grade.
- **hard-dev:** 21 of 102 decisions change, each traced to a v2 rule:
  - 17 claims with weekend bills and no note move to needs more info under R13. Two of them are G3 meal claims that breached the flat ₹800 cap but fall within the ₹1,000 G3 cap, so R13 becomes the citation;
  - 2 senior claims pass a grade cap they failed under the flat v1 cap;
  - 2 claims without a form grade are resolved from the register.
