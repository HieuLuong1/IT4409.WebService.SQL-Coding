-- Management database only. Existing questions remain optional; saved definitions are unchanged.
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';
ALTER TABLE sql_questions
ADD COLUMN IF NOT EXISTS is_required BOOLEAN NOT NULL DEFAULT FALSE;
COMMENT ON COLUMN sql_questions.is_required IS
'Automatically included at the start of new exam definitions; ordered by question_order within the required group.';
COMMIT;
