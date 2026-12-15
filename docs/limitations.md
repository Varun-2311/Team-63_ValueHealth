# Known limitations

- The project runs locally for synthetic data. The API lacks authentication and OCR, and the initial extraction assumes INR and a limited set of receipt formats.
- The default evaluator exercises the regex path. A configured provider can fill selected text fields from quoted evidence. PostgreSQL full-text retrieval can miss synonyms. Vector retrieval is outside this version.
- The settlement history is a synthetic snapshot. Live processing uses arrival order. Historical reprocessing through the evaluation harness uses submission order.
- The database uses a global lock for clear transaction semantics in the starter. It limits write throughput. The schema and policy changes announced at kickoff are pending.
- The sealed test set is small and template-generated. A strong development score is weak evidence for real or unseen invoices.
