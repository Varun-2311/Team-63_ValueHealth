# Synthetic data

The repository generates all claims and settlement history from code. No third-party dataset, personal details, real invoices, or company records are used.

- **Claims.** There are 128 claims across 16 independent scenarios. Each includes a synthetic employee ID, grade, trip purpose, travel dates, a submission timestamp and one or two bills. Bill fields include vendor, bill number, date, type, GSTIN, subtotal, tax and total. Cab, hotel and train scenarios add trip, night count or class fields.
- **Labels.** The scenario definitions assign an expected decision and rule before the program evaluates a claim. Missing fields, incorrect totals, duplicate bills, meal caps and out-of-policy expenses appear in both splits. The seeded split draws two variants of each scenario for test, yielding 96 development and 32 held-out claims. Two receipt layouts are reserved for the held-out split.
- **History.** Default size is 50,000 rows. Synthetic settlement rows use random past dates, lognormal amounts and skewed vendor frequency, with planted receipts for labelled duplicate and meal-cap scenarios. Random history uses disjoint employees and older service dates, so only planted rows influence the generated claims.
- **Limitations.** Vendors and cases are templated. The split holds out layouts while preserving scenario types. It gives limited evidence for unseen merchants, receipt layouts, mixed scripts and real OCR noise. Employee-level independence is synthetic and does not reflect repeated travel behaviour.

Run 'python -m scripts.generate' from the checkout to regenerate input data. The committed split manifest records seed 63. The seal tag identifies the pre-implementation split and labels.
