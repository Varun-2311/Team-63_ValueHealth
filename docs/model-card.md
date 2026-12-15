# Receipt category model card

## Current baseline

The local model `receipt-nb-v1` runs when the extractor lacks a category and finds no explicit category field. It takes vendor and description text. A weak match returns `None`, allowing the policy engine to request more information. The 20 synthetic training phrases cover five categories. The model has limited vocabulary and discards repeated words. Existing smoke tests check selected examples. **Production status:** `receipt-nb-v1` in [src/classifier.py](../src/classifier.py) remains the active production classifier until teammates approve a replacement.

## Training owner’s report

Both candidates (`candidate-mnb-v2` and `candidate-tfidf-logreg-v1`) were trained strictly on the synthetic `train` split, tuned on the `val` split, and evaluated against `receipt-nb-v1` on identical `val` and held-back synthetic `test` rows. No sealed hackathon data (`data/sealed/`) was accessed.

| Record | Value |
| --- | --- |
| Reproduction | Evaluation code at commit `6468cc4`; Python `3.11.9` (pure stdlib, no extra runtime deps); `python -m evaluation.classifier_pipeline` and `python -m evaluation.classifier_eval` |
| Data | Seeded synthetic generator [evaluation/classifier_pipeline.py](../evaluation/classifier_pipeline.py), `seed=6302`; `650` total rows — `train`: `350` (`60` per class × 5 + `50` ambiguous), `val`: `150` (`25` per class × 5 + `25` ambiguous), `test`: `150` (`25` per class × 5 + `25` ambiguous) |
| Leakage checks | `0` overlap across `train_vs_val`, `train_vs_test`, and `val_vs_test` for `id`, `group`, `vendor_family`, `template`, and normalized `description`; item phrasings partitioned across splits; vocab/IDF fit strictly on `train` known rows |
| Candidate 1 (`candidate-mnb-v2`) | Word unigrams + bigrams preserving term frequency; Multinomial NB (`alpha=1.0`, `min_tokens=2`, `ratio_threshold=12.0`); selected on `val` maximizing Macro F1 subject to ambiguity abstention ≥ `0.80` |
| Candidate 2 (`candidate-tfidf-logreg-v1`) | Word 1–2-grams + char 3–5-grams sublinear TF-IDF (`min_df=2`, `vocab=4254`); L2-regularized softmax Logistic Regression (`l2_reg=0.001`, `epochs=35`, `lr=0.45`, `seed=6302`); abstains when `< 3` TF-IDF features match, `max_prob < 0.50`, or `p1/p2 < 2.2` |
| Packaging | Reproducible JSON artifacts with SHA-256 verification via `save_artifact` / `load_artifact` (`mnb_v2.json`: `95cf25c0474379884bedc43f927d9e45952905f8760bf2248dafc0116bc606dd`, `tfidf_logreg_v1.json`: `f2aa78aee96ff3274a500daa291ea6ac0693fc84f372f364625fd2ba0f8304a0`); checksum mismatch raises `ValueError` |

### Validation split metrics (`val`: 125 known + 25 ambiguous)

| Validation metric | Baseline (`receipt-nb-v1`) | Candidate MNB (`candidate-mnb-v2`) | Candidate TF-IDF+LogReg (`candidate-tfidf-logreg-v1`) |
| --- | ---: | ---: | ---: |
| Macro F1 across five known classes | `0.6110` | `0.7644` | **`0.8952`** |
| Coverage on known classes | `52.8%` (`66/125`) | `64.8%` (`81/125`) | **`82.4%`** (`103/125`) |
| Accuracy among answered known-class examples | `100.0%` (`66/66`) | `100.0%` (`81/81`) | `100.0%` (`103/103`) |
| Abstention rate on ambiguous examples | **`100.0%`** (`25/25`) | `92.0%` (`23/25`) | `80.0%` (`20/25`) |
| Median / p95 inference latency (same machine) | `0.0113 ms` / `0.0176 ms` | `0.0361 ms` / `0.0455 ms` | `0.1487 ms` / `0.3487 ms` |

### Held-back synthetic test split metrics (`test`: 125 known + 25 ambiguous)

| Test metric | Baseline (`receipt-nb-v1`) | Candidate MNB (`candidate-mnb-v2`) | Candidate TF-IDF+LogReg (`candidate-tfidf-logreg-v1`) |
| --- | ---: | ---: | ---: |
| Macro F1 across five known classes | `0.6951` | `0.7424` | **`0.9086`** |
| Coverage on known classes | `59.2%` (`74/125`) | `65.6%` (`82/125`) | **`84.0%`** (`105/125`) |
| Accuracy among answered known-class examples | `100.0%` (`74/74`) | `100.0%` (`82/82`) | `100.0%` (`105/105`) |
| Abstention rate on ambiguous examples | `100.0%` (`25/25`) | `96.0%` (`24/25`) | `96.0%` (`24/25`) |
| Median / p95 inference latency (same machine) | `0.0112 ms` / `0.0162 ms` | `0.0357 ms` / `0.0452 ms` | `0.1620 ms` / `0.3738 ms` |

Count abstentions on known categories as missed predictions for recall, and exclude abstentions from predicted class counts for known-class precision and Macro F1. Coverage is the fraction of known-class examples answered. Report answered accuracy as undefined if coverage is zero. Report ambiguity (`category: null`) separately via abstention rate so a model cannot improve its apparent accuracy by skipping difficult receipts or inflate false positives without visibility. Note: classifier validation/test accuracy measures category inference on unlabelled synthetic descriptions only and is distinct from end-to-end expense decision accuracy on `dev`/`hard-dev`/`v2-dev`.

### Confusion matrix & per-class metrics on `val` (`candidate-tfidf-logreg-v1` vs `receipt-nb-v1`)

**`candidate-tfidf-logreg-v1` (`val` confusion matrix with abstention column):**

| Truth \ Predicted | meal | cab | hotel | train | other | abstain | Support | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **meal** | 23 | 0 | 0 | 0 | 0 | 2 | 25 | `1.0000` | `0.9200` | `0.9583` |
| **cab** | 0 | 15 | 0 | 0 | 0 | 10 | 25 | `1.0000` | `0.6000` | `0.7500` |
| **hotel** | 0 | 0 | 23 | 0 | 0 | 2 | 25 | `1.0000` | `0.9200` | `0.9583` |
| **train** | 0 | 0 | 0 | 25 | 0 | 0 | 25 | `1.0000` | `1.0000` | `1.0000` |
| **other** | 0 | 0 | 0 | 0 | 17 | 8 | 25 | `1.0000` | `0.6800` | `0.8095` |
| **ambiguous (`null`)** | 0 | 0 | 0 | 3 | 2 | 20 | 25 | — | — | — |

**`receipt-nb-v1` baseline (`val` per-class summary for comparison):**
- `meal`: support 25, TP 1, abstained 24, precision `1.0000`, recall `0.0400`, F1 `0.0769`
- `cab`: support 25, TP 15, abstained 10, precision `1.0000`, recall `0.6000`, F1 `0.7500`
- `hotel`: support 25, TP 23, abstained 2, precision `1.0000`, recall `0.9200`, F1 `0.9583`
- `train`: support 25, TP 22, abstained 3, precision `1.0000`, recall `0.8800`, F1 `0.9362`
- `other`: support 25, TP 5, abstained 20, precision `1.0000`, recall `0.2000`, F1 `0.3333`

### Confusion matrix & per-class metrics on held-back `test` (`candidate-tfidf-logreg-v1`)

| Truth \ Predicted | meal | cab | hotel | train | other | abstain | Support | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **meal** | 18 | 0 | 0 | 0 | 0 | 7 | 25 | `1.0000` | `0.7200` | `0.8372` |
| **cab** | 0 | 20 | 0 | 0 | 0 | 5 | 25 | `1.0000` | `0.8000` | `0.8889` |
| **hotel** | 0 | 0 | 25 | 0 | 0 | 0 | 25 | `1.0000` | `1.0000` | `1.0000` |
| **train** | 0 | 0 | 0 | 24 | 0 | 1 | 25 | `1.0000` | `0.9600` | `0.9796` |
| **other** | 0 | 0 | 0 | 0 | 18 | 7 | 25 | `1.0000` | `0.7200` | `0.8372` |
| **ambiguous (`null`)** | 0 | 0 | 0 | 0 | 1 | 24 | 25 | — | — | — |

### Error analysis & limitations
- **Wrong prediction on ambiguous mixed receipt (`candidate-tfidf-logreg-v1`):** `clf-test-0649` (`"Bridge Ledger  CAFE SNACK WITH USB CABLE  #448"`, `category: null`) was predicted as `other` instead of abstaining because `"usb"` and `"cable"` strongly activated `other` features. On `val`, `"monthly pass balance"` was mispredicted as `train` due to `"pass"` / `"monthly"` character n-grams.
- **Useful abstentions:** Both baseline and candidates abstained on genuinely uninformative receipts such as `"Civic Counter - INVOICE CONVENIENCE SURCHARGE - memo"` (`clf-test-0626`) and `"Central Window; unlabelled voucher entry; folio"` (`clf-val-0476`), routing them to R12 (`needs_more_info`).
- **Missed recognizable expenses:** `receipt-nb-v1` abstained on `59/125` (`47.2%`) validation rows and `51/125` (`40.8%`) test rows because of its 20-phrase vocabulary (e.g., `"Nutmeg Pantry; catering meal; gst incl"` and `"Cardamom Table - SOUP SALAD - combo - #546"`). `candidate-tfidf-logreg-v1` reduced misses to `22/125` on `val` and `20/125` on `test`; remaining misses (such as `"Cardamom Table  thali dining"` or `"Merchant Slip; point to point taxi; km"`) occurred when the strict `min_prob >= 0.50` / `margin_ratio >= 2.2` safety threshold prioritized avoiding false positives on ambiguous inputs.
- **Limitations:** Trained and evaluated on templated synthetic English descriptions rather than real noisy OCR invoices; mixed-category receipts remain difficult without an explicit multi-label or entropy threshold.

### Recommendation
`candidate-tfidf-logreg-v1` substantially improves known-class Macro F1 (`0.8952` vs `0.6110` on `val`, `0.9086` vs `0.6951` on `test`) and coverage (`82.4%` vs `52.8%` on `val`, `84.0%` vs `59.2%` on `test`) while maintaining `100.0%` answered accuracy and `< 0.4 ms` p95 latency. Per team policy, `receipt-nb-v1` remains active in `src/classifier.py` until teammates review this model card and approve promoting `candidate-tfidf-logreg-v1`.
