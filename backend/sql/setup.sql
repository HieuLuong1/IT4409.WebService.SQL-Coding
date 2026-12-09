-- ========================================================
-- 1. HỆ THỐNG NGƯỜI DÙNG & PHÂN QUYỀN (USER & SUBTYPES)
-- ========================================================

CREATE TABLE roles (
    role_id SERIAL PRIMARY KEY,
    role_name VARCHAR(50) NOT NULL UNIQUE,
    note TEXT
);

CREATE TABLE users (
    user_id SERIAL PRIMARY KEY,
    username VARCHAR(100) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role_id INT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_users_role FOREIGN KEY (role_id) REFERENCES roles (role_id) ON DELETE RESTRICT
);

-- Thực thể con: Teacher (Is a)
CREATE TABLE teachers (
    teacher_id INT PRIMARY KEY,
    identity_id VARCHAR(50) UNIQUE,
    fullname VARCHAR(150) NOT NULL,
    gender VARCHAR(10),
    CONSTRAINT fk_teachers_user FOREIGN KEY (teacher_id) REFERENCES users (user_id) ON DELETE CASCADE
);

-- Thực thể con: Student (Is a)
CREATE TABLE students (
    student_id INT PRIMARY KEY,
    fullname VARCHAR(150) NOT NULL,
    major VARCHAR(100),
    -- Lượt tạo đề AI còn lại trong ngày; reset về 3 lúc 0h VN bằng pg_cron 
    ai_quota_remaining INT NOT NULL DEFAULT 3 CHECK (ai_quota_remaining >= 0),
    CONSTRAINT fk_students_user FOREIGN KEY (student_id) REFERENCES users (user_id) ON DELETE CASCADE
);

-- ========================================================
-- 2. HỌC LIỆU: BÀI GIẢNG, CHƯƠNG, SLIDE & CÂU HỎI LÝ THUYẾT
-- ========================================================

CREATE TABLE lectures (
    lecturer_id SERIAL PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    description TEXT,
    created_by INT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_lectures_user FOREIGN KEY (created_by) REFERENCES users (user_id) ON DELETE SET NULL
);

CREATE TABLE chapters (
    chapter_id SERIAL PRIMARY KEY,
    lecturer_id INT NOT NULL,
    title VARCHAR(255) NOT NULL,
    chapter_order INT NOT NULL,
    CONSTRAINT fk_chapters_lecture FOREIGN KEY (lecturer_id) REFERENCES lectures (lecturer_id) ON DELETE CASCADE
);

CREATE TABLE slides (
    slide_id SERIAL PRIMARY KEY,
    chapter_id INT NOT NULL,
    title VARCHAR(255) NOT NULL,
    url TEXT NOT NULL,
    CONSTRAINT fk_slides_chapter FOREIGN KEY (chapter_id) REFERENCES chapters (chapter_id) ON DELETE CASCADE
);

CREATE TABLE theory_questions (
    question_id SERIAL PRIMARY KEY,
    chapter_id INT NOT NULL,
    content TEXT NOT NULL,
    options JSONB NOT NULL,                 -- Lưu danh sách các đáp án A, B, C, D
    correct_option VARCHAR(50) NOT NULL,
    source VARCHAR(255),
    status VARCHAR(50) DEFAULT 'active',
    slide_checkpoint INT,                   -- Vị trí checkpoint trên slide (nếu có)
    CONSTRAINT fk_theory_questions_chapter FOREIGN KEY (chapter_id) REFERENCES chapters (chapter_id) ON DELETE CASCADE
);

-- ========================================================
-- 3. PHIÊN ÔN TẬP LÝ THUYẾT (SESSION REVISION)
-- ========================================================

CREATE TABLE session_revisions (
    session_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL,
    chapter_id INT NOT NULL,
    start_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    end_at TIMESTAMP,
    CONSTRAINT fk_sessions_user FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE,
    CONSTRAINT fk_sessions_chapter FOREIGN KEY (chapter_id) REFERENCES chapters (chapter_id) ON DELETE CASCADE
);

-- Quan hệ n-n giữa SessionRevision và TheoryQuestion (Include)
CREATE TABLE session_revision_questions (
    session_id INT NOT NULL,
    question_id INT NOT NULL,
    question_order INT,
    PRIMARY KEY (session_id, question_id),
    CONSTRAINT fk_srq_session FOREIGN KEY (session_id) REFERENCES session_revisions (session_id) ON DELETE CASCADE,
    CONSTRAINT fk_srq_question FOREIGN KEY (question_id) REFERENCES theory_questions (question_id) ON DELETE CASCADE
);

-- ========================================================
-- 4. PHÒNG THỰC HÀNH & BÀI TẬP SQL (PRACTICE ROOM)
-- ========================================================

CREATE TABLE practice_rooms (
    room_id SERIAL PRIMARY KEY,
    room_code VARCHAR(50) NOT NULL UNIQUE,
    title VARCHAR(255) NOT NULL,
    description TEXT,
    visibility VARCHAR(20) DEFAULT 'public', -- 'public', 'private'
    status VARCHAR(50) DEFAULT 'open',
    duration INT,                            -- Thời lượng làm bài (phút)
    start_time TIMESTAMP,
    end_time TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Thành viên tham gia phòng (Join: User <-> PracticeRoom)
CREATE TABLE practice_room_members (
    room_id INT NOT NULL,
    user_id INT NOT NULL,
    joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (room_id, user_id),
    CONSTRAINT fk_prm_room FOREIGN KEY (room_id) REFERENCES practice_rooms (room_id) ON DELETE CASCADE,
    CONSTRAINT fk_prm_user FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE
);

-- Database mẫu dùng cho bài thực hành SQL
CREATE TABLE practice_databases (
    database_id SERIAL PRIMARY KEY,
    room_id INT NOT NULL,
    schema_name VARCHAR(100) NOT NULL,
    note TEXT,
    CONSTRAINT fk_pdb_room FOREIGN KEY (room_id) REFERENCES practice_rooms (room_id) ON DELETE CASCADE
);

CREATE TABLE sql_questions (
    question_id SERIAL PRIMARY KEY,
    room_id INT NOT NULL,
    content TEXT NOT NULL,
    reference_sql TEXT,
    expected_result JSONB,
    points NUMERIC(5, 2) DEFAULT 0,
    question_order INT,
    unlock BOOLEAN DEFAULT FALSE,
    CONSTRAINT fk_sql_questions_room FOREIGN KEY (room_id) REFERENCES practice_rooms (room_id) ON DELETE CASCADE
);

-- ========================================================
-- 5. LƯỢT LÀM BÀI & BÀI NỘP (ATTEMPTS & SUBMISSIONS)
-- ========================================================

-- Chú ý: Quan hệ User - PracticeAttempt là 1-N (user_id nằm trong practice_attempts)
CREATE TABLE practice_attempts (
    attempt_id SERIAL PRIMARY KEY,
    room_id INT NOT NULL,
    user_id INT NOT NULL,                     -- 1 user có nhiều attempts
    database_id INT,                          -- Gắn với database instance/schema đã khởi tạo
    start_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    total_score NUMERIC(5, 2) DEFAULT 0,
    violation_count INT DEFAULT 0,
    CONSTRAINT fk_pa_room FOREIGN KEY (room_id) REFERENCES practice_rooms (room_id) ON DELETE CASCADE,
    CONSTRAINT fk_pa_user FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE,
    CONSTRAINT fk_pa_database FOREIGN KEY (database_id) REFERENCES practice_databases (database_id) ON DELETE SET NULL
);

CREATE TABLE submissions (
    submission_id SERIAL PRIMARY KEY,
    attempt_id INT NOT NULL,
    question_id INT NOT NULL,
    submitted_sql TEXT NOT NULL,
    is_correct BOOLEAN DEFAULT FALSE,
    score NUMERIC(5, 2) DEFAULT 0,
    submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_submissions_attempt FOREIGN KEY (attempt_id) REFERENCES practice_attempts (attempt_id) ON DELETE CASCADE,
    CONSTRAINT fk_submissions_question FOREIGN KEY (question_id) REFERENCES sql_questions (question_id) ON DELETE CASCADE
);

-- ========================================================
-- 6. INDEXES HỖ TRỢ TRUY VẤN NHANH
-- ========================================================
CREATE INDEX idx_users_username ON users (username);
CREATE INDEX idx_practice_attempts_user ON practice_attempts (user_id);
CREATE INDEX idx_practice_attempts_room ON practice_attempts (room_id);
CREATE INDEX idx_submissions_attempt ON submissions (attempt_id);
CREATE INDEX idx_submissions_question ON submissions (question_id);
CREATE INDEX idx_chapters_lecture ON chapters (lecturer_id);
CREATE INDEX idx_slides_chapter ON slides (chapter_id);

-- ========================================================
-- 1. THÊM DATABASE_ID VÀO PRACTICE_ROOMS
-- ========================================================

ALTER TABLE practice_rooms
ADD COLUMN database_id INT;


-- ========================================================
-- 2. XÓA KHÓA NGOẠI CŨ
-- ========================================================

ALTER TABLE practice_databases
DROP CONSTRAINT fk_pdb_room;


-- ========================================================
-- 3. XÓA ROOM_ID KHỎI PRACTICE_DATABASES
-- ========================================================

ALTER TABLE practice_databases
DROP COLUMN room_id;


-- ========================================================
-- 4. ĐỔI TÊN SCHEMA_NAME THÀNH DATABASE_NAME
-- ========================================================

ALTER TABLE practice_databases
RENAME COLUMN schema_name TO database_name;


-- ========================================================
-- 5. TẠO KHÓA NGOẠI MỚI
-- ========================================================

ALTER TABLE practice_rooms
ADD CONSTRAINT fk_practice_rooms_database
FOREIGN KEY (database_id)
REFERENCES practice_databases (database_id)
ON DELETE RESTRICT;


-- ========================================================
-- 6. BỔ SUNG THÔNG TIN SANDBOX CHO PRACTICE_ATTEMPTS
-- ========================================================

ALTER TABLE practice_attempts
ADD COLUMN sandbox_db_name VARCHAR(100);

ALTER TABLE practice_attempts
ADD COLUMN end_at TIMESTAMP;

ALTER TABLE practice_attempts
ADD COLUMN status VARCHAR(30) DEFAULT 'in_progress';


-- ========================================================
-- 7. INDEXES
-- ========================================================

CREATE INDEX idx_practice_rooms_database
ON practice_rooms (database_id);

CREATE INDEX idx_practice_attempts_database
ON practice_attempts (database_id);

CREATE INDEX idx_practice_attempts_status
ON practice_attempts (status);


-- Cập nhật ngày 9/11
ALTER TABLE sql_questions
DROP CONSTRAINT IF EXISTS fk_sql_questions_room;

ALTER TABLE sql_questions
DROP COLUMN IF EXISTS room_id;

ALTER TABLE sql_questions
ADD COLUMN database_id INT;

ALTER TABLE sql_questions
ADD CONSTRAINT fk_sql_questions_database
FOREIGN KEY (database_id)
REFERENCES practice_databases(database_id)
ON DELETE CASCADE;

-- Cập nhật ngày 27/11
alter table sql_questions
drop column if exists room_id;

create table sql_question_in_rooms(
  question_id int,
  room_id int,
  origin_question text
);

alter table sql_question_in_rooms
add constraint pk_qr primary key (question_id, room_id);

alter table sql_question_in_rooms
add constraint fk_qr_question foreign key (question_id) references sql_questions(question_id);

alter table sql_question_in_rooms
add constraint fk_qr_room foreign key (room_id) references practice_rooms(room_id);

-- Cập nhật: email tài khoản (nơi nhận mật khẩu do hệ thống sinh; Admin không xem mật khẩu)
ALTER TABLE users
ADD COLUMN IF NOT EXISTS email VARCHAR(255);

CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email
ON users (LOWER(email));

-- Đồng bộ email cho sinh viên đã có: tên đăng nhập theo quy tắc Teams HUST
-- (vd. hieu.lq235711) -> hieu.lq235711@sis.hust.edu.vn. Chỉ điền khi email đang trống.
UPDATE users u
SET email = u.username || '@sis.hust.edu.vn'
FROM roles r
WHERE r.role_id = u.role_id
  AND LOWER(r.role_name) = 'student'
  AND u.email IS NULL
  AND u.username ~ '^[a-z]+\.[a-z]*[0-9]{6}$';

-- 2026-12-09: creator ownership, no automatic backfill.
-- Nullable ownership: existing databases remain unassigned until reviewed by the team.
ALTER TABLE practice_databases
ADD COLUMN IF NOT EXISTS created_by INTEGER
CONSTRAINT fk_practice_databases_created_by
REFERENCES users(user_id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS ix_practice_databases_created_by
ON practice_databases(created_by);

COMMENT ON COLUMN practice_databases.created_by IS
'Creator account ID. NULL means ownership has not been assigned. Backend authorization is required.';

-- Required questions are automatically included at the beginning of new exam definitions.
ALTER TABLE sql_questions
ADD COLUMN IF NOT EXISTS is_required BOOLEAN NOT NULL DEFAULT FALSE;

-- Additive migration: keep is_required and all historical definitions unchanged.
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
-- Rollback policy: retain these additive tables/columns and revert application routing.
-- Do not drop dependency data or rewrite origin_question / expected_result.
