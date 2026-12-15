# Known limitations

- **Receipt formats.** The sealed final run showed the regex reader failing on unseen layouts (9/34 on hard-test's held-back layouts). A general receipt vocabulary added afterwards lifts a newly sealed layout from 26.5% to 91.2%, but any wording outside that vocabulary still goes unread; the LLM reader filling any missing field with a quote is the stronger fix and is not shipped. The same agent wrote the new layout and the vocabulary, so that check is weaker than an independent one.
- The Gemini free tier allows 500 requests per model per day. The final hard-test and v2-test LLM runs stopped when it ran out, so test-set numbers with the LLM exist only for the v1 test split.
- The project runs locally for synthetic data. The API lacks authentication and OCR, and the initial extraction assumes INR and a limited set of receipt formats.
- Without `LLM_` settings the checker uses regex only (93.1% on hard-dev). With the LLM reader it reaches 100% on hard-dev, but two acceptance bugs were fixed on that set, so the score is optimistic until the hard-test run.
- The LLM reader depends on an external free-tier API: about 2–8 s per bill, rate limits, and a model that can be withdrawn (`gemini-2.5-flash` was, during the hackathon). Temperature 0 and the response cache keep reruns reproducible; a different model can change results.
- The model's answers are only used with a verbatim quote. A fact it reads correctly but quotes loosely is ignored, and a model that guesses `other` for a category sends the bill to review rather than rejecting it.
- PostgreSQL full-text retrieval can miss synonyms: train claims miss R10, whose text describes classes without the word "train". Vector retrieval is outside this version.
- The improved classifier in the [model card](model-card.md) is evaluated but not yet wired into the live extractor, which still uses `receipt-nb-v1`.
- The settlement history is a synthetic snapshot. Live processing uses arrival order. Historical reprocessing through the evaluation harness uses submission order.
- The database uses a global lock for clear transaction semantics in the starter. It limits write throughput. No kickoff rules were announced to the team. Policy v2 adopts the brief's example and two rules the team chose, as recorded in [kickoff requirements](kickoff-requirements.md).
- The sealed test set is small and template-generated. A strong development score is weak evidence for real or unseen invoices.
- Under policy v2 the employee register is a seeded synthetic snapshot. It does not track grade changes over time, so a promotion part-way through a trip is not modelled.
- R13 accepts any non-empty manager note. It does not verify that the named manager approved the claim.
