CREATE UNIQUE INDEX IF NOT EXISTS ux_bill_identity
    ON bill (vendor_key, bill_key, bill_date, amount)
    WHERE vendor_key <> '' AND bill_key <> '' AND bill_date IS NOT NULL AND amount IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS ux_history_identity
    ON claim_history (vendor_key, bill_key, bill_date, amount);

CREATE INDEX IF NOT EXISTS ix_history_employee_date
    ON claim_history (employee_id, bill_date) INCLUDE (category, amount);

CREATE INDEX IF NOT EXISTS ix_history_meals
    ON claim_history (employee_id, bill_date) INCLUDE (amount)
    WHERE category = 'meal';

CREATE INDEX IF NOT EXISTS ix_claim_employee ON claim (employee_id, claim_id);
CREATE INDEX IF NOT EXISTS ix_bill_claim_day ON bill (claim_id, bill_date) INCLUDE (amount) WHERE category = 'meal';
