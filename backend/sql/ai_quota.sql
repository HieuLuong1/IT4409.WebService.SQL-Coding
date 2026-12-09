-- Lượt tạo đề AI còn lại trong ngày của sinh viên (dùng ở backend/app/modules/lectures/ai_quiz.py).
-- Chạy 1 lần trong Supabase SQL Editor. Chạy lại nhiều lần vẫn an toàn.

-- 1) Cột lưu số lượt còn lại (mặc định 3 lượt/ngày)
ALTER TABLE students ADD COLUMN IF NOT EXISTS ai_quota_remaining INT NOT NULL DEFAULT 3;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_students_ai_quota') THEN
        ALTER TABLE students
            ADD CONSTRAINT ck_students_ai_quota CHECK (ai_quota_remaining >= 0);
    END IF;
END $$;

-- 2) 0h giờ Việt Nam mỗi ngày đặt lại về 3 lượt (pg_cron tính giờ theo UTC: 17:00 UTC = 0:00 VN).
--    Nếu đổi AI_DAILY_LIMIT trong .env thì sửa số 3 ở đây và ở DEFAULT phía trên cho khớp.
CREATE EXTENSION IF NOT EXISTS pg_cron;

SELECT cron.schedule(
    'reset-ai-quota',                       -- tên job (chạy lại file này chỉ cập nhật job cũ)
    '0 17 * * *',
    $$UPDATE students SET ai_quota_remaining = 3$$
);

-- Kiểm tra:
--   SELECT jobid, jobname, schedule, command FROM cron.job;
--   SELECT * FROM cron.job_run_details ORDER BY start_time DESC LIMIT 5;   -- lịch sử chạy
-- Đặt lại tay ngay (khi test):
--   UPDATE students SET ai_quota_remaining = 3;
