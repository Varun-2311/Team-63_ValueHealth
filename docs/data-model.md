# Data model

PostgreSQL supports exact decimal amounts, referential integrity and indexed aggregation of historical and live meal bills. The tables are 'claim', 'bill', 'decision', 'policy_rule', 'audit_log', and 'claim_history'. Live and settled bills have normalized vendor and bill keys, and their identity includes bill date and amount. The decision references a policy rule and version. The audit payload records extracted facts, findings, model version, and whether provider extraction degraded.

The live identity index applies to complete, non-empty keys. 'ON CONFLICT DO NOTHING RETURNING' maps an identity conflict to R11. Settled history uses its own unique index. The daily meal calculation includes settled history, the current request's recorded bills, and prior approvals for the same employee and date. A transaction advisory lock serializes decisions in this version. The database index also enforces uniqueness independently.

The history indexes serve three access paths: employee and date range, meals for an employee and date, and exact bill identity. The composite employee/date index covers category and amount. The meals index restricts its entries to meals. See [captured plans](query_plans/) or regenerate them using 'python -m scripts.explain'.

The live-claims half of the meal-cap query (submitted claims and their meal bills, `MEAL_TOTALS` in `src/store.py`) uses the other two indexes. `ix_claim_employee` finds one employee's claims, and the partial `ix_bill_claim_day` finds their meal bills by day. On 50,000 live claims (100,000 bills), the plan changes from a sequential scan of `claim` (4.6 ms) to two index-only scans (0.25 ms); see `live_meal_total_before.txt` and `live_meal_total_after.txt`.

Two lookups get no new index on purpose. The employee register is read by primary key once per claim (`employee_grade_*.txt`: an `employee_pkey` scan). `policy_rule` holds 26 rows, so PostgreSQL rightly picks a sequential scan over its primary key (`policy_rule_*.txt`: 0.01 ms); another index would only add write cost.

On 50,000 rows, all three initial plans used sequential scans. The indexed run used index-only scans for the employee/date range and daily meal lookup and an index scan for duplicate identity. The captured timings describe a single local run.

At higher volumes, monthly range partitions on 'bill_date' could prune employee/date and exact-identity queries. The date is already part of the unique identity. A near-duplicate lookup across dates would probe multiple partitions. Evaluate that tradeoff against production-like queries before adopting partitioning.

## Policy v2 change

Migration [002_policy_v2.sql](../db/migrations/002_policy_v2.sql) is additive. Startup applies it after 'schema.sql' and 'indexes.sql'.

- **'claim.manager_note'** is a nullable column with no default. In PostgreSQL that is a metadata-only change, so existing claims read as having no note.
- **'employee'** ('employee_id' primary key, 'grade' with the same CHECK as 'claim.grade', 'manager_id') is the source of truth for grade. The store reads one row by primary key inside the decision transaction. No further index is needed, because the primary key serves the only access path.

Nothing existing was rewritten. 'policy_rule' already keyed rules by '(version, rule_id)', so v2 is 14 new rows alongside the 12 v1 rows, and 'decision.policy_version' records which version decided each claim. The v1 endpoints, the meal-cap SQL, the duplicate indexes and all v1 tests run unchanged. The integration tests pin policy v1 explicitly, and new tests cover v2.
