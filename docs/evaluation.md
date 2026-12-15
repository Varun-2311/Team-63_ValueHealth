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

## LLM extraction (dev splits)

The LLM reads only what regex cannot: an amount written in words, an indirectly named prohibited item, and a category that is not printed. Each answer is accepted only with a verbatim quote from the bill, and the rules engine still makes every decision. Run with all three `LLM_` variables set:

    python -m evaluation.run --split hard-dev --llm

Model: `gemini-3.5-flash-lite` through Gemini's OpenAI-compatible endpoint, temperature 0. Responses are cached on disk (`LLM_CACHE_DIR`), so reruns use no quota. About 2–8 s per bill on the free tier.

| Split | Regex only | Regex + LLM |
| --- | ---: | ---: |
| dev (96) | 100% | 100% |
| hard-dev (102) | 93.1% | **100%** |
| v2-dev (42) | 100% | 100% |

All seven regex errors are fixed: three amount-in-words mismatches now go to needs more info (R5), three indirectly named drinks are rejected (R7), and the food-only bill gets its category with a quote.

The first LLM run scored 94.1% on hard-dev. Two acceptance bugs, found on hard-dev and fixed with unit tests, account for the gap:

1. **Quoted item rows were rejected.** The model quoted whole rows (`Item: Lager pint  111.53`), but the check compared quotes with the text after the label only. It now compares with whole item lines (94.1% → 97.1%).
2. **The model's `other` category caused rejections.** For a bill of misc charges and service fees, the model answered `other`, and the engine rejected the claim under R12. Policy R12 rejects a *printed* ineligible category but sends an *unidentified* one to review. The model may now fill only a reimbursable category; otherwise the bill stays unidentified (97.1% → 100%).

Because those fixes were found on hard-dev, 100% there is optimistic. Hard-test (half of it on two receipt layouts never seen in dev) is the honest number and is measured once, at the final run.

## Baseline B2: the LLM decides alone

`python -m evaluation.llm_baseline --split hard-dev` gives the same model the full policy text, the claim form and the bill text, and asks for a decision and a rule. It has no database, so it cannot see meal history, earlier bills or the employee register.

| Split | Checker (regex + LLM) | LLM decides alone | LLM alone, claims needing no database |
| --- | ---: | ---: | ---: |
| hard-dev (102) | 100% | 62.7% | 69.0% (58 / 84) |
| v2-dev (42) | 100% | 54.8% | 76.7% (23 / 30) |

All 144 responses were usable. (A first run got 12 unusable responses, scoring 59.8% and 50.0%; failed calls are not cached, so the rerun retried them. Every answer is now in the local response cache, so reruns from that cache give these numbers exactly; a fresh run without it calls the model again and can differ slightly.) Where B2 fails:

| Cause | Examples (correct / total) |
| --- | --- |
| Needs data it cannot see | history cap breach 0/3, vendor-variant and near duplicates 0/6, register mismatch or unregistered employee 0/12 |
| Exact boundaries and missing fields | hotel at exactly ₹4,000 0/3, hotel with nights missing 0/3, bill two days outside travel 0/3 |
| Format checks | GSTIN wrong by one character 0/3 |
| New v2 rules | weekend manager note 6/12 |

Even on claims that need no database, the model alone gets a quarter to a third wrong (69.0% and 76.7% correct). This is the case for the design: the model reads bills, and code and SQL decide.

## Final test run (sealed splits)

Each sealed split was run once, at commit `a74a449`, after all development work. Outputs are in `results/final/`: predictions per system (`<split>_<system>.csv`, columns `claim_id, decision, rule_id`) and metrics with slices (`<split>_metrics.json`).

| System | test (32) | hard-test (68) | v2-test (28) |
| --- | ---: | ---: | ---: |
| Majority baseline | 56.2% | 26.5% | 28.6% |
| Threshold heuristic | 31.2% | 32.4% | 32.1% |
| Checker, regex only | 100% | 58.8% | 100% |
| Checker, regex + LLM | 100% | not completed | not completed |

**Why the LLM runs are incomplete.** The Gemini free tier allows 500 requests per day per model. Development runs, retries and the test runs used it up part-way through the hard-test LLM run and the hard-test B2 run (35 of 68 B2 calls returned HTTP 429). Both were stopped and their partial output discarded rather than scored. The test-split answers that did succeed are in the response cache.

### Error analysis: hard-test, regex checker

| Layout | Correct | Errors |
| --- | ---: | ---: |
| Seen in dev (layouts 0–2) | 31 / 34 | 3 |
| Held back for test (layouts 3–4) | 9 / 34 | 25 |

**Unseen layouts (25 errors, one root cause).** Every error is `needs_more_info` under R1, missing fields. The held-back layouts label fields differently from anything in dev, and the regex labels do not match them:

| Field | Dev layouts | Held-back layout example | Regex left it empty |
| --- | --- | --- | ---: |
| Bill number | `Bill No:`, `Invoice:` | `Invoice No: BLC-40122` | 41 / 41 bills |
| Total | `Total:` | `Total Payable: Rs. 180.91` | 41 / 41 |
| GSTIN | `GSTIN:` | `GSTIN 36XB…` (no colon) | 41 / 41 |
| Date | `Date:` | `Bill Date: 08-Dec-2026` | 17 / 41 |

Cab pickup times, hotel nights and train classes were also not found on any of these bills. The rules engine then correctly asks for the missing facts. The decision logic is not at fault; the reader is.

**Seen layouts (3 errors).** Two totals written in words that disagree with the digits were approved (R5 missed) and one indirectly named drink was approved (R7 missed). These are the regex limits found on hard-dev, which the LLM reader fixes there (100% on hard-dev).

**What we did after the final run.** We fixed the regex reader's vocabulary, and measured it on a new layout sealed before the change: layout-test went from 26.5% to 91.2%. Hard-test rose from 58.8% to 85.3%, but that number is not held-out. Full table and caveats in the README; outputs in `results/layout/`.

**What we would do next.** Let the LLM fill *any* core field regex leaves empty (bill number, date, total, GSTIN, pickup time, nights, train class), each with its own verbatim quote that must visibly contain the value, under the same rule as today: the model reads, code decides. Reading unfamiliar formats is what the model is for, and this needs no layout-specific regex. We prototyped it, but could not measure it before the deadline once the quota ran out. Because hard-test has now been seen, a fair measurement needs a new receipt layout generated and sealed before the change; that LLM change remains unshipped.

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
