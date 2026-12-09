-- Additive migration: keep is_required and all historical definitions unchanged.
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';
ALTER TABLE sql_questions ADD COLUMN IF NOT EXISTS dependency_status VARCHAR(20)
    NOT NULL DEFAULT 'needs_review';
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_question_dependency_status'
        AND conrelid='sql_questions'::regclass) THEN
        ALTER TABLE sql_questions ADD CONSTRAINT ck_question_dependency_status
        CHECK (dependency_status IN ('needs_review','reviewed','stale'));
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='uq_question_database_identity'
        AND conrelid='sql_questions'::regclass) THEN
        ALTER TABLE sql_questions ADD CONSTRAINT uq_question_database_identity
        UNIQUE (database_id,question_id);
    END IF;
END $$;
CREATE TABLE IF NOT EXISTS sql_question_dependencies (
    database_id integer NOT NULL,
    question_id integer NOT NULL,
    prerequisite_question_id integer NOT NULL,
    reason text,
    PRIMARY KEY (question_id,prerequisite_question_id),
    CONSTRAINT ck_dependency_not_self CHECK (question_id<>prerequisite_question_id),
    CONSTRAINT fk_dependency_question FOREIGN KEY (database_id,question_id)
        REFERENCES sql_questions(database_id,question_id) ON DELETE CASCADE,
    CONSTRAINT fk_dependency_prerequisite FOREIGN KEY (database_id,prerequisite_question_id)
        REFERENCES sql_questions(database_id,question_id)
        ON DELETE NO ACTION DEFERRABLE INITIALLY IMMEDIATE
);
CREATE INDEX IF NOT EXISTS ix_dependency_prerequisite
    ON sql_question_dependencies(prerequisite_question_id,question_id);
-- No inference from is_required: existing bank questions require explicit owner review.
COMMIT;
-- Rollback policy: retain these additive tables/columns and revert application routing.
-- Do not drop dependency data or rewrite origin_question / expected_result.
