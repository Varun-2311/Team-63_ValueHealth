# Architecture

```mermaid
flowchart LR
    UI["Dashboard (/)"] --> API
    Client["API client"] --> API["FastAPI<br/>validation, size limits"]
    API --> Read["Bill reader<br/>text and text-based PDF"]
    Read --> Regex["Regex extractor<br/>dates, amounts, GSTIN, items"]
    Regex --> LLM["Optional LLM reader<br/>quoted evidence only"]
    LLM --> Rules["Rules engine<br/>policy v1 / v2"]
    Regex --> Rules
    Rules <--> DB[("PostgreSQL<br/>meal totals, duplicates,<br/>register, history")]
    Rules --> Save["One transaction:<br/>claim, decision, audit"]
    Save --> DB
    DB --> Retrieve["Full-text policy retrieval<br/>and explanation"]
```

**Request path.** The FastAPI service validates the claim form and limits the bill payload. The bill reader handles text and text-based PDFs. The regex extractor reads printed dates, amounts, times, GSTINs and item rows.

**The LLM reader is optional and has no decision role.** When the three `LLM_` variables are set, the model may fill only what regex cannot read: an amount written in words, an indirectly named prohibited item, or a missing reimbursable category. Each answer is accepted only with a verbatim quote from an item line or the bill. If the model fails, the claim is decided from regex alone and the audit record is marked degraded. Responses are cached by model, prompt and bill text.

**Decisions are made by code and SQL.** The store records the bills, computes cross-claim meal totals (settled history plus approved live claims) in SQL, detects duplicate bills with a unique index and `ON CONFLICT`, and reads the employee grade from the register by primary key. The rules engine picks the highest-severity finding (reject over needs more info over approve; lowest rule number on ties) and cites its rule. The claim, decision and audit payload are saved in one transaction.

**Retrieval and explanation.** PostgreSQL English full-text search ranks the top three policy clauses from the extracted facts and database signals, and the final citation is checked against `policy_rule` by version and ID. `GET /claims/{claim_id}/explanation` can ask the model to explain the fixed decision from those clauses; the answer must cite the right rule and quote a sentence verbatim, or the local explanation is used. It cannot change the decision.

**Dashboard.** Static HTML, CSS and JavaScript in `src/static/`, served at `/` by the same FastAPI app. It calls the public endpoints only and holds no business rules.

**Evaluation** shares the extraction, rules and persistence code with the service. It processes claims in submission order in a disposable schema and writes predictions before opening the label file. `evaluation/llm_baseline.py` is the comparison where the model decides alone.
