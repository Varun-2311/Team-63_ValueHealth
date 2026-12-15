# AI usage

## Tools and who used them

| Member | Tool | Used for |
| --- | --- | --- |
| Varun | Claude Code (VS Code extension) | Reviewing branches before merge, the hard and policy v2 data generators, the v2 rules and migration, LLM extraction and the LLM-only baseline, and these docs |
| Kanishk | ChatGPT Codex | The initial pipeline (extraction, rules engine, PostgreSQL store, API, evaluation), retrieval and the classifier training guide |
| Rohit | Google Antigravity | The QA test suite, the dashboard and the classifier training pipeline |

## How we worked with the agents

- **The test sets were sealed before any agent touched decision code.** The v1, hard and v2 held-out labels were each committed in their own commit and tagged before any extractor or rule change (`test-sealed-v1`, `test-sealed-hard`, `test-sealed-v2`). Agents generated data from written scenario definitions, and labels come from those scenarios, never from running the checker.
- **Policy before code.** Rules were written as numbered policy text first (`data/policy_v1.md`, `data/policy_v2.md`). The rule tests were written from that text, not from the implementation.
- **Agents read bills; code decides.** LLM output fills a field only when it quotes the bill verbatim. Rules and SQL make every decision, so an injected "approve this claim" in a bill cannot change the outcome.
- **Every change was reviewed and verified before merging.** Each branch was merged through a pull request after the full test suite and the dev evaluations were rerun, and the numbers were compared with the previous run.

## Where the agent was wrong and how we caught it

### 1. A commit silently corrupted the rupee sign and broke amount parsing
- **What happened.** Commit `9f53e57`, which added the receipt classifier, re-saved `src/extract.py` with the wrong text encoding. `₹`, `×` and `é` became mojibake (`Ã¢â€šÂ¹`).
- **Effect.** On that branch `₹1,250.00` parsed as no amount, `Tea × 40.00` line items were lost, and `Café` was no longer recognised as a meal vendor.
- **How we caught it.** All tests passed, because no test or generated bill used those characters. We found it by reviewing the branch diff before merging, then ran the same three inputs through `main` and the branch and compared the output.
- **Fix.** Restored the lines in `fe3baa9` and added `EncodingTests`, which fail on the broken file. This also showed that none of our generated receipts contained those characters. Of the hard set's layouts, only one of the two test-only layouts prints `₹` amounts.

### 2. Agent-written concurrency test passed locally and failed in CI
- **What happened.** In PR #5, `test_concurrent_duplicate_submissions_and_travel_date_constraint` raced two threads to submit the same bill. A later claim for the same employee and day then expected R3.
- **Effect.** When employee E-101's thread won the race, its approved ₹400 meal plus the later ₹500 meal exceeded the ₹800 cap. The engine correctly returned R6, outranking R3, so the test result depended on which thread won.
- **How we caught it.** CI failed while it had passed on the author's machine. We reproduced the failure in Docker and traced the decision to the race.
- **Fix.** The checks were split so each starts from a fresh schema (`a7d2f23`). The merged suite was then run five times in a row, and all runs passed.

### 3. The LLM evidence check accepted any line of the bill
- **What happened.** The first version of the check that an LLM-flagged prohibited item is a real item row treated every line of the bill as an item row.
- **Effect.** A model could name the vendor's name as "alcohol" and get a clean meal rejected under R7.
- **How we caught it.** A test written from the intended rule ("a model that points at a non-item line is ignored") failed on the first run.
- **Fix.** Only labelled `Item:` lines, `name | amount` rows and `name .... amount` rows count. That test is `tests/test_llm_extraction.py`.
- **Then the fix went too far.** The narrowed check compared the model's quote only with the text after the `Item:` label. Gemini quotes whole rows (`Item: Lager pint  111.53`), so real hidden drinks were dropped and hard-dev stayed at 94.1% with the LLM on. We found it by printing the model's raw answers for the missed claims. The check now uses whole item lines (`4a41aab`), with a test for a full-row quote.

### 4. The agent-built reader only knew the labels it had seen
- **What happened.** The regex reader matched only the field labels in the dev layouts (`Bill No:`, `Date:`, `Total:`).
- **Effect.** All dev splits scored 93–100%, but on the two receipt layouts held back for hard-test the checker scored 9/34: bill number, total and GSTIN went unread, so claims came back as missing fields (R1).
- **How we caught it.** Only the sealed final run could show it, because those layouts never appeared in dev. This is why the test labels were sealed before any agent touched the reader.
- **Fix.** We did not tune on hard-test. We sealed a new sixth layout first (`b7c1059`), then gave the reader a general receipt vocabulary (`eaa44de`): 26.5% → 91.2% on that new layout, with dev results unchanged.

### 5. Other mistakes caught before they reached `main`
- **The model's guessed category caused rejections.** For a bill of misc charges, Gemini answered category `other`, and the engine rejected the claim under R12. Policy R12 rejects a *printed* ineligible category but sends an *unidentified* one to review. We caught it from the three remaining hard-dev errors. The model may now fill only a reimbursable category (`4a41aab`), with a test.
- **A train fare changed after its line items were computed.** In the v2 generator, the fare for the "grade missing on form" scenario was raised after its line item had been set, so subtotal and items would disagree. That would have produced a false R5. We caught it reading the generator before sealing the v2 split.
- **A GSTIN "typo" that was still valid.** One generated malformed-GSTIN variant replaced a letter with another letter, which left the GSTIN valid. We caught it in review and changed it to put `O` in the digit block.
- **A blanket search-and-replace corrupted a constant.** Replacing `POLICY_VERSION` also rewrote `LATEST_POLICY_VERSION` into an invalid name. We caught it with a grep straight after the edit.
- **A rule change broke the README example.** Policy v2 made the README sample claim return R14, because the sample employee was not registered. We caught it in the smoke test on the rebuilt stack. Fixed in `0eb8727`.
- **A wrong count in the docs.** A drafted results paragraph said 16 hard-dev claims changed under R13. The script output showed 17. Every figure in the docs is now checked against the script output before committing.
