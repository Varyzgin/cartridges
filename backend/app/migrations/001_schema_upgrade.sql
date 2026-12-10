-- Safe to apply repeatedly. The caller runs this inside a transaction.
ALTER TABLE models ADD COLUMN IF NOT EXISTS active BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE stock_types ADD COLUMN IF NOT EXISTS active BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE locations ADD COLUMN IF NOT EXISTS sort_order INTEGER NOT NULL DEFAULT 0;
ALTER TABLE locations ADD COLUMN IF NOT EXISTS width_weight DOUBLE PRECISION NOT NULL DEFAULT 1;
ALTER TABLE locations ADD COLUMN IF NOT EXISTS is_refill BOOLEAN NOT NULL DEFAULT FALSE;
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='refill_balances' AND column_name='shelf_id')
     AND NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='refill_balances' AND column_name='location_id') THEN
    ALTER TABLE refill_balances RENAME COLUMN shelf_id TO location_id;
  END IF;
END $$;
CREATE UNIQUE INDEX IF NOT EXISTS unique_room_name ON locations (lower(btrim(name))) WHERE kind='auditorium' AND active;
DROP INDEX IF EXISTS one_refill_shelf;
