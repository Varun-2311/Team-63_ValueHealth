# Receipt category model card

## Current baseline

The local model `receipt-nb-v1` runs when the extractor lacks a category and finds no explicit category field. It takes vendor and description text. A weak match returns `None`, allowing the policy engine to request more information. The 20 synthetic training phrases cover five categories. The model has limited vocabulary and discards repeated words. Existing smoke tests check selected examples. Independent classifier performance remains unmeasured.

## Training owner’s report

Complete this section when comparing a candidate with the baseline. Use the same held-back classifier validation rows for both systems.

| Record | Value to supply |
| --- | --- |
| Reproduction | Commit, model version, Python version, training and scoring commands |
| Data | Generator, seed, counts by class and split, number of ambiguous examples |
| Leakage checks | Template and vendor overlap, duplicate checks, preprocessing fit scope |
| Candidate | Features, algorithm, hyperparameters, threshold and selection criterion |
| Packaging | Artifact location, checksum, offline loading and failure behavior |

| Validation metric | Baseline | Candidate |
| --- | --- | --- |
| Macro F1 across five known classes | Pending | Pending |
| Coverage on known classes | Pending | Pending |
| Accuracy among answered known-class examples | Pending | Pending |
| Abstention rate on ambiguous examples | Pending | Pending |
| Median and p95 inference latency on the same machine | Pending | Pending |

Count abstentions on known categories as missed predictions for recall, and exclude abstentions from predicted class counts for known-class precision and Macro F1. Coverage is the fraction of known-class examples answered. Report answered accuracy as undefined if coverage is zero. Report ambiguity (`category: null`) separately via abstention rate so a model cannot improve its apparent accuracy by skipping difficult receipts or inflate false positives without visibility.

Attach a confusion matrix with an abstention column, per-class support, precision and recall. Include examples of a wrong category, a useful abstention and a missed recognizable expense when observed. Explain whether the candidate should replace the baseline and which failures still require review.
