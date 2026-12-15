# Runbook

- **Start and stop.** Run 'python -m scripts.run' at the checkout root. Stop with Ctrl+C or 'docker compose down'. Compose keeps the PostgreSQL volume for future starts.
- **Credentials.** The default Compose database credentials are for the loopback-only development stack. Copy '.env.example' to '.env' if overriding settings. Keep real values in the environment. Set all three 'LLM_' variables to enable the optional provider and recreate the API service after a change.
- **Local Python workflow.** In a Python 3.11 virtual environment install with 'python -m pip install -r requirements.txt'. Run 'python -m scripts.serve' with a reachable PostgreSQL 16 database. Set 'DATABASE_URL' if using a database other than the Compose defaults.
- **History and tests.** Setup seeds history if empty. Evaluation regenerates its own schema and seeds the same history. For integration tests outside Docker, set 'TEST_DATABASE_URL' to a disposable PostgreSQL database where the role can create schemas, then run 'python -m unittest discover -v'.
- **Add kickoff rules.** Record the actual rule text and data-layer requirement, add v2 policy rows and versioned rule behavior, create an additive migration, and add independently labelled cases before tuning. Compare policy versions using separate evaluation runs.
