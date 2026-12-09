-- Run once on the management database, not on student/template databases.
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';

-- Nullable ownership: existing databases remain unassigned until reviewed by the team.
ALTER TABLE practice_databases
ADD COLUMN IF NOT EXISTS created_by INTEGER
CONSTRAINT fk_practice_databases_created_by
REFERENCES users(user_id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS ix_practice_databases_created_by
ON practice_databases(created_by);

COMMENT ON COLUMN practice_databases.created_by IS
'Creator account ID. NULL means ownership has not been assigned. Backend authorization is required.';

COMMIT;
