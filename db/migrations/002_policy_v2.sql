-- Policy v2 data-layer change. Additive only: existing tables, indexes and rows are untouched.

-- R13: the manager note that makes a weekend bill reimbursable. Nullable with no default,
-- so this is a metadata-only change and existing claims read as having no note.
ALTER TABLE claim ADD COLUMN IF NOT EXISTS manager_note text;

-- R14 and the grade-based caps: the register, not the claim form, is the source of truth for grade.
-- Looked up by primary key once per claim, so no further index is needed.
CREATE TABLE IF NOT EXISTS employee (
    employee_id text PRIMARY KEY,
    grade text NOT NULL CHECK (grade IN ('G1', 'G2', 'G3', 'G4', 'G5')),
    manager_id text NOT NULL
);
