# API reference

The interactive reference is served at '/docs' and the current OpenAPI contract at '/openapi.json'.

| Endpoint | Result |
| --- | --- |
| GET / | Serves the dashboard (static files from `src/static/`) |
| GET /health | Checks PostgreSQL and policy initialization |
| GET /version | Reports the checkout commit SHA, the policy version in force and the extraction version |
| POST /claims | Returns HTTP 201 with a decision, rule, reason, policy text and findings |
| GET /claims/{claim_id} | Reads the stored decision |
| GET /claims/{claim_id}/audit | Reads the stored audit event and extracted facts |
| GET /claims/{claim_id}/explanation | Explains the stored decision from its retrieved policy clauses |

See [the sample claim](../examples/meal-claim.json) for the request shape. The optional 'manager_note' field (up to 1,000 characters) satisfies R13 for weekend bills. The service decides under the latest policy, v2, unless the 'POLICY_VERSION' environment variable selects 1. Each decision stores the policy version it used. Each bill accepts either 'text' or 'pdf_base64'. PDF uploads must be unencrypted, up to 5 MiB and up to 25 pages, and the entire request is limited to 30 MiB. The submission timestamp needs a UTC offset. A malformed request or unreadable PDF yields 422, duplicate claim ID yields 409, missing claim yields 404, and an unavailable database yields 503. A duplicate bill yields a policy finding inside a normal decision response.

GET /claims/{claim_id}/explanation returns source and explanation. The source is local for a deterministic answer or model for a verified response grounded in stored retrieval results. The endpoint cannot update the decision.
