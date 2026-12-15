# Known limitations

- The project runs locally for synthetic data. The API lacks authentication and OCR, and the initial extraction assumes INR and a limited set of receipt formats.
- The default evaluator exercises the regex path. A configured provider can fill selected text fields from quoted evidence. PostgreSQL full-text retrieval can miss synonyms. Vector retrieval is outside this version.
- The settlement history is a synthetic snapshot. Live processing uses arrival order. Historical reprocessing through the evaluation harness uses submission order.
- The database uses a global lock for clear transaction semantics in the starter. It limits write throughput. No kickoff rules were announced to the team. Policy v2 adopts the brief's example and two rules the team chose, as recorded in [kickoff requirements](kickoff-requirements.md).
- The sealed test set is small and template-generated. A strong development score is weak evidence for real or unseen invoices.
- Under policy v2 the employee register is a seeded synthetic snapshot. It does not track grade changes over time, so a promotion part-way through a trip is not modelled.
- R13 accepts any non-empty manager note. It does not verify that the named manager approved the claim.
