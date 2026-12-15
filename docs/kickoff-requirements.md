# Kickoff requirements

## What the brief requires

The track brief says:

> **Track A:** 2 to 3 new rules added to the policy (for example, weekend claims need a manager note). Update your policy, write new claims that exercise the rules, and re-evaluate.
>
> **All tracks:** one data-layer change (for example a new field to store or a new query pattern) to test whether the schema and indexes adapt without a rewrite.

On 2026-12-15 the only announcement the team received in its group concerned the submission email (subject `Team Number_Functional Solution Name`; repository link, team number, team size and member names in the body). It specified no rules. The team therefore adopted the brief's own example and added two rules that close gaps found while reviewing policy v1.

## Rules adopted for policy v2

| Change | Why |
| --- | --- |
| **R13 (new):** bills dated on a Saturday or Sunday need a manager note on the claim | The brief's example |
| **R14 (new):** the employee must exist in the employee register, and any grade on the form must match the registered grade | In v1 the grade is self-reported. A G1 employee could claim 1A rail travel by writing G5 on the form |
| **R6 and R9 (amended):** meal and hotel caps depend on grade | v1 used one flat cap for every grade. Only rail class was graded |

The full text is in [policy v2](../data/policy_v2.md). Policy v1 is unchanged, and both versions are stored side by side.

## Data-layer change

- A new `employee` table (`employee_id` primary key, `grade`, `manager_id`) is the source of truth for grade.
- A new nullable `claim.manager_note` column records the manager note that R13 requires.

Both are applied by an additive migration, `db/migrations/002_policy_v2.sql`. Existing tables, indexes, endpoints and v1 claims keep working unchanged.

## Order of work

1. Write the policy text. Write the kickoff record, this file.
2. Generate the v2 claims and labels from scenarios, then seal the v2 test split in its own commit.
3. Add the migration and the input field, then measure the unchanged v1 rules on v2 development claims. This is the "before" number.
4. Implement the v2 rules and re-evaluate. Report v1 and v2 results separately, and list the v1 claims whose decision changes under v2.
