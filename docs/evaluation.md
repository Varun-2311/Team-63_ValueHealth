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
