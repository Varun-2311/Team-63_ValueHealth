# Data model

PostgreSQL supports exact decimal amounts, referential integrity and indexed aggregation of historical and live meal bills. The tables are 'claim', 'bill', 'decision', 'policy_rule', 'audit_log', and 'claim_history'. Live and settled bills have normalized vendor and bill keys, and their identity includes bill date and amount. The decision references a policy rule and version. The audit payload records extracted facts, findings, model version, and whether provider extraction degraded.

The live identity index applies to complete, non-empty keys. 'ON CONFLICT DO NOTHING RETURNING' maps an identity conflict to R11. Settled history uses its own unique index. The daily meal calculation includes settled history, the current request's recorded bills, and prior approvals for the same employee and date. A transaction advisory lock serializes decisions in this version. The database index also enforces uniqueness independently.

The history indexes serve three access paths: employee and date range, meals for an employee and date, and exact bill identity. The composite employee/date index covers category and amount. The meals index restricts its entries to meals. See [captured plans](query_plans/) or regenerate them using 'python -m scripts.explain'.

On 50,000 rows, all three initial plans used sequential scans. The indexed run used index-only scans for the employee/date range and daily meal lookup and an index scan for duplicate identity. The captured timings describe a single local run.

At higher volumes, monthly range partitions on 'bill_date' could prune employee/date and exact-identity queries. The date is already part of the unique identity. A near-duplicate lookup across dates would probe multiple partitions. Evaluate that tradeoff against production-like queries before adopting partitioning.
