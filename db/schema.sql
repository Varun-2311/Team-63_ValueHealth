CREATE TABLE IF NOT EXISTS policy_rule (
    version integer NOT NULL CHECK (version > 0),
    rule_id text NOT NULL CHECK (rule_id ~ '^R[1-9][0-9]*$'),
    body text NOT NULL,
    PRIMARY KEY (version, rule_id)
);

CREATE TABLE IF NOT EXISTS claim (
    claim_id text PRIMARY KEY,
    employee_id text NOT NULL,
    grade text CHECK (grade IN ('G1', 'G2', 'G3', 'G4', 'G5')),
    trip_purpose text,
    travel_start date,
    travel_end date,
    submitted_at timestamptz NOT NULL,
    prior_approval_ref text,
    CHECK (travel_start <= travel_end)
);

CREATE TABLE IF NOT EXISTS bill (
    claim_id text NOT NULL REFERENCES claim ON DELETE CASCADE,
    ordinal integer NOT NULL CHECK (ordinal > 0),
    vendor text,
    bill_number text,
    bill_date date,
    amount numeric(12, 2) CHECK (amount >= 0),
    category text CHECK (category IN ('meal', 'cab', 'hotel', 'train', 'other')),
    extracted jsonb NOT NULL,
    vendor_key text GENERATED ALWAYS AS (lower(regexp_replace(vendor COLLATE "C", '[^a-zA-Z0-9]', '', 'g'))) STORED,
    bill_key text GENERATED ALWAYS AS (lower(regexp_replace(bill_number COLLATE "C", '[^a-zA-Z0-9]', '', 'g'))) STORED,
    PRIMARY KEY (claim_id, ordinal)
);

CREATE TABLE IF NOT EXISTS decision (
    claim_id text PRIMARY KEY REFERENCES claim ON DELETE CASCADE,
    decision text NOT NULL CHECK (decision IN ('approve', 'reject', 'needs_more_info')),
    rule_id text NOT NULL,
    policy_version integer NOT NULL,
    reason text NOT NULL,
    model_version text NOT NULL,
    decided_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (policy_version, rule_id) REFERENCES policy_rule (version, rule_id)
);

CREATE TABLE IF NOT EXISTS audit_log (
    audit_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    claim_id text NOT NULL REFERENCES claim,
    event text NOT NULL CHECK (event = 'decision'),
    payload jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (claim_id, event)
);

CREATE TABLE IF NOT EXISTS claim_history (
    history_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    employee_id text NOT NULL,
    bill_date date NOT NULL,
    vendor text NOT NULL,
    bill_number text NOT NULL,
    amount numeric(12, 2) NOT NULL CHECK (amount > 0),
    category text NOT NULL CHECK (category IN ('meal', 'cab', 'hotel', 'train')),
    vendor_key text GENERATED ALWAYS AS (lower(regexp_replace(vendor COLLATE "C", '[^a-zA-Z0-9]', '', 'g'))) STORED,
    bill_key text GENERATED ALWAYS AS (lower(regexp_replace(bill_number COLLATE "C", '[^a-zA-Z0-9]', '', 'g'))) STORED
);
