# Architecture

The FastAPI service validates claim form fields and limits the bill payload. A bill reader handles text and text-based PDFs. The deterministic extractor normalizes printed dates and amounts, and an optional provider can fill a limited set of text fields when it returns matching evidence. The provider has no write access or decision role.

The store records incoming bills, derives cross-claim totals in SQL, and supplies the results to the rules module. The engine determines the highest-severity finding and returns a rule citation. The store independently ranks policy text from receipt facts, verifies the final citation by version and ID and persists the decision and audit payload in the same transaction.

The offline evaluation command shares extraction, rules and persistence code with the service. It processes claims in submission order, stores them in a disposable schema and writes predictions before opening the label file for scoring.
