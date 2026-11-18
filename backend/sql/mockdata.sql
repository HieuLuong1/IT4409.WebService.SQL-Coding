-- ========================================================
-- 1. ROLES & USERS
-- ========================================================
INSERT INTO roles (role_id, role_name, note) VALUES
(1, 'Admin', 'Quản trị viên toàn hệ thống'),
(2, 'Teacher', 'Giảng viên biên soạn đề và quản lý phòng thi'),
(3, 'Student', 'Sinh viên tham gia ôn tập và thực hành');

-- Mật khẩu hash demo (chuỗi tượng trưng cho bcrypt hash của 'admin'/'password123')
INSERT INTO users (user_id, username, password_hash, role_id, created_at) VALUES
(1, 'admin', '$2b$12$e8Yx9XGkY7W7vKqZ7K0.DeaCfa9Lg7NkjE1rL6qHwFq8zYyVvFzSy', 1, '2026-01-10 08:00:00'),
(2, 'oanh.nguyen', '$2b$12$e8Yx9XGkY7W7vKqZ7K0.DeaCfa9Lg7NkjE1rL6qHwFq8zYyVvFzSy', 2, '2026-01-15 09:30:00'),
(3, 'dung.do', '$2b$12$e8Yx9XGkY7W7vKqZ7K0.DeaCfa9Lg7NkjE1rL6qHwFq8zYyVvFzSy', 2, '2026-01-16 10:00:00'),
(4, 'hieu.lq235711', '$2b$12$e8Yx9XGkY7W7vKqZ7K0.DeaCfa9Lg7NkjE1rL6qHwFq8zYyVvFzSy', 3, '2026-02-01 14:15:00'),
(5, 'dat.nt235712', '$2b$12$e8Yx9XGkY7W7vKqZ7K0.DeaCfa9Lg7NkjE1rL6qHwFq8zYyVvFzSy', 3, '2026-02-01 14:20:00'),
(6, 'minh.nqn235713', '$2b$12$e8Yx9XGkY7W7vKqZ7K0.DeaCfa9Lg7NkjE1rL6qHwFq8zYyVvFzSy', 3, '2026-02-02 11:00:00');

-- Đồng bộ sequence cho users
SELECT setval('users_user_id_seq', (SELECT MAX(user_id) FROM users));
SELECT setval('roles_role_id_seq', (SELECT MAX(role_id) FROM roles));

-- Subtypes: Teachers & Students
INSERT INTO teachers (teacher_id, identity_id, fullname, gender) VALUES
(2, 'GV2026001', 'Nguyễn Thị Oanh', 'Female'),
(3, 'GV2026002', 'Đỗ Tiến Dũng', 'Male');

INSERT INTO students (student_id, fullname, major) VALUES
(4, 'Lương Quý Hiếu', 'Khoa học Máy tính'),
(5, 'Nguyễn Tiến Đạt', 'Công nghệ Thông tin'),
(6, 'Nguyễn Quốc Nhật Minh', 'Kỹ thuật Phần mềm');

-- ========================================================
-- 2. LECTURES, CHAPTERS, SLIDES & THEORY QUESTIONS
-- ========================================================
INSERT INTO lectures (lecturer_id, title, description, created_by, created_at) VALUES
(1, 'Hệ Quản trị Cơ sở Dữ liệu & SQL Cơ bản', 'Khóa học cung cấp kiến thức nền tảng về đại số quan hệ và cú pháp truy vấn SQL chuẩn.', 2, '2026-02-10 08:00:00'),
(2, 'Thiết kế CSDL Quan hệ & Chuẩn hóa', 'Các dạng chuẩn 1NF, 2NF, 3NF, BCNF và kỹ thuật tối ưu hóa index.', 3, '2026-02-15 09:00:00');

SELECT setval('lectures_lecturer_id_seq', (SELECT MAX(lecturer_id) FROM lectures));

INSERT INTO chapters (chapter_id, lecturer_id, title, chapter_order) VALUES
(1, 1, 'Tổng quan về Mô hình Dữ liệu Quan hệ', 1),
(2, 1, 'Truy vấn SQL Nâng cao & Phép kết (JOIN)', 2),
(3, 2, 'Kỹ thuật Phân rã & Dạng chuẩn BCNF', 1);

SELECT setval('chapters_chapter_id_seq', (SELECT MAX(chapter_id) FROM chapters));

INSERT INTO slides (slide_id, chapter_id, title, url) VALUES
(1, 1, 'Giới thiệu RDBMS & Khóa chính/Khóa ngoại', 'https://storage.local/slides/dbms_ch1_p1.pdf'),
(2, 1, 'Ràng buộc toàn vẹn thực thể và tham chiếu', 'https://storage.local/slides/dbms_ch1_p2.pdf'),
(3, 2, 'Các dạng JOIN trong PostgreSQL: INNER, LEFT, FULL', 'https://storage.local/slides/dbms_ch2_join.pdf'),
(4, 3, 'Quy tắc phụ thuộc hàm & Thuật toán kiểm tra BCNF', 'https://storage.local/slides/dbms_ch3_bcnf.pdf');

SELECT setval('slides_slide_id_seq', (SELECT MAX(slide_id) FROM slides));

INSERT INTO theory_questions (question_id, chapter_id, content, options, correct_option, source, status, slide_checkpoint) VALUES
(1, 1, 'Phát biểu nào sau đây đúng nhất về Khóa chính (PRIMARY KEY)?', 
 '{"A": "Cho phép chứa nhiều giá trị NULL", "B": "Tự động kích hoạt ràng buộc UNIQUE và NOT NULL", "C": "Một bảng có thể có nhiều khóa chính độc lập", "D": "Bắt buộc phải mang kiểu dữ liệu số nguyên"}'::jsonb, 
 'B', 'Slide 1 - Trang 12', 'active', 1),

(2, 1, 'Ràng buộc ON DELETE CASCADE có tác dụng gì?', 
 '{"A": "Ngăn chặn việc xóa bản ghi cha nếu còn bản ghi con", "B": "Đặt giá trị khóa ngoại của bản ghi con về NULL", "C": "Tự động xóa các bản ghi con khi bản ghi cha tương ứng bị xóa", "D": "Báo lỗi vi phạm toàn vẹn dữ liệu"}'::jsonb, 
 'C', 'Slide 2 - Trang 8', 'active', 2),

(3, 2, 'Kết quả của LEFT OUTER JOIN sẽ trả về các dòng nào?', 
 '{"A": "Chỉ các dòng thỏa mãn điều kiện kết của cả hai bảng", "B": "Toàn bộ các dòng từ bảng bên phải cùng dữ liệu tương ứng bảng trái", "C": "Toàn bộ các dòng từ bảng bên trái cùng dữ liệu tương ứng bảng phải, nếu không khớp sẽ điền NULL", "D": "Tích Descartes giữa hai bảng"}'::jsonb, 
 'C', 'Slide 3 - Trang 5', 'active', 3);

SELECT setval('theory_questions_question_id_seq', (SELECT MAX(question_id) FROM theory_questions));

-- ========================================================
-- 3. SESSION REVISIONS & REVISION QUESTIONS
-- ========================================================
INSERT INTO session_revisions (session_id, user_id, chapter_id, start_at, end_at) VALUES
(1, 4, 1, '2026-03-01 19:00:00', '2026-03-01 19:35:00'),
(2, 5, 1, '2026-03-01 20:00:00', '2026-03-01 20:25:00'),
(3, 4, 2, '2026-03-02 21:00:00', NULL); -- Phiên đang làm dở

SELECT setval('session_revisions_session_id_seq', (SELECT MAX(session_id) FROM session_revisions));

INSERT INTO session_revision_questions (session_id, question_id, question_order) VALUES
(1, 1, 1),
(1, 2, 2),
(2, 1, 1),
(2, 2, 2),
(3, 3, 1);

-- ========================================================
-- 4. PRACTICE ROOMS, DATABASES & SQL QUESTIONS
-- ========================================================
INSERT INTO practice_rooms (room_id, room_code, title, description, visibility, status, duration, start_time, end_time, created_at) VALUES
(1, 'SQL-CONTEST-01', 'Thi thực hành SQL giữa kỳ: Truy vấn dữ liệu bán hàng', 'Bài thi đánh giá năng lực truy vấn SELECT, GROUP BY và Aggregations.', 'public', 'open', 60, '2026-03-05 08:00:00', '2026-03-05 09:00:00', '2026-03-01 10:00:00'),
(2, 'LAB-ADV-JOIN', 'Luyện tập các phép kết nối bảng phức hợp', 'Phòng tự luyện mở không giới hạn thời gian cho sinh viên.', 'public', 'open', NULL, '2026-03-01 00:00:00', '2026-12-31 23:59:59', '2026-03-01 10:30:00');

SELECT setval('practice_rooms_room_id_seq', (SELECT MAX(room_id) FROM practice_rooms));

INSERT INTO practice_room_members (room_id, user_id, joined_at) VALUES
(1, 4, '2026-03-05 07:55:00'),
(1, 5, '2026-03-05 07:58:00'),
(1, 6, '2026-03-05 08:02:00'),
(2, 4, '2026-03-06 14:00:00');

INSERT INTO practice_databases (database_id, database_name, note) VALUES
(1, 'ecommerce_exam', 'Schema chứa các bảng customers, orders, order_items, products'),
(2, 'hr_management', 'Schema quản lý nhân sự: employees, departments, salaries');

SELECT setval('practice_databases_database_id_seq', (SELECT MAX(database_id) FROM practice_databases));

UPDATE practice_rooms SET database_id=room_id WHERE room_id IN (1,2);

INSERT INTO sql_questions (question_id, database_id, content, reference_sql, expected_result, points, question_order, unlock) VALUES
(1, 1, 'Lấy danh sách tất cả khách hàng (customer_id, fullname, email) có địa chỉ tại "Hà Nội". Sắp xếp theo customer_id tăng dần.', 
 'SELECT customer_id, fullname, email FROM ecommerce_exam.customers WHERE city = ''Hà Nội'' ORDER BY customer_id ASC;', 
 '[{"customer_id": 101, "fullname": "Lê Văn An", "email": "an.lv@gmail.com"}, {"customer_id": 105, "fullname": "Phạm Minh Tuấn", "email": "tuan.pm@gmail.com"}]'::jsonb, 
 2.50, 1, TRUE),

(2, 1, 'Tính tổng doanh thu và số lượng đơn hàng theo từng danh mục sản phẩm (category_name) trong năm 2025. Chỉ hiển thị các danh mục có tổng doanh thu > 50,000,000 VNĐ.', 
 'SELECT c.category_name, COUNT(DISTINCT o.order_id) AS total_orders, SUM(oi.quantity * oi.unit_price) AS total_revenue FROM ecommerce_exam.categories c JOIN ecommerce_exam.products p ON c.category_id = p.category_id JOIN ecommerce_exam.order_items oi ON p.product_id = oi.product_id JOIN ecommerce_exam.orders o ON oi.order_id = o.order_id WHERE EXTRACT(YEAR FROM o.order_date) = 2025 GROUP BY c.category_name HAVING SUM(oi.quantity * oi.unit_price) > 50000000 ORDER BY total_revenue DESC;', 
 '[{"category_name": "Laptop & Linh kiện", "total_orders": 142, "total_revenue": 250000000}, {"category_name": "Điện thoại", "total_orders": 98, "total_revenue": 180000000}]'::jsonb, 
 3.50, 2, FALSE),

(3, 2, 'Tìm tất cả nhân viên chưa từng được phân vào bất kỳ phòng ban nào.', 
 'SELECT e.emp_id, e.emp_name FROM hr_management.employees e LEFT JOIN hr_management.departments d ON e.dept_id = d.dept_id WHERE d.dept_id IS NULL;', 
 '[{"emp_id": 501, "emp_name": "Trần Văn Cường"}]'::jsonb, 
 2.00, 1, TRUE);

SELECT setval('sql_questions_question_id_seq', (SELECT MAX(question_id) FROM sql_questions));

-- ========================================================
-- 5. PRACTICE ATTEMPTS & SUBMISSIONS
-- ========================================================
-- User 4 (Hiếu) tham gia phòng 1: Nộp câu 1 đúng, câu 2 chưa nộp
-- User 5 (Đạt) tham gia phòng 1: Nộp câu 1 bị sai cú pháp, nộp lại đúng
INSERT INTO practice_attempts (attempt_id, room_id, user_id, database_id, start_at, total_score, violation_count) VALUES
(1, 1, 4, 1, '2026-03-05 08:00:15', 2.50, 0),
(2, 1, 5, 1, '2026-03-05 08:01:05', 2.50, 1),
(3, 2, 4, 2, '2026-03-06 14:05:00', 2.00, 0);

SELECT setval('practice_attempts_attempt_id_seq', (SELECT MAX(attempt_id) FROM practice_attempts));

INSERT INTO submissions (submission_id, attempt_id, question_id, submitted_sql, is_correct, score, submitted_at) VALUES
-- Bài làm của user 4 cho câu 1 phòng 1 (Đạt trọn điểm)
(1, 1, 1, 'SELECT customer_id, fullname, email FROM ecommerce_exam.customers WHERE city = ''Hà Nội'' ORDER BY customer_id ASC;', TRUE, 2.50, '2026-03-05 08:12:30'),

-- Bài làm của user 5 cho câu 1 phòng 1: Lần 1 quên order by (Sai kết quả)
(2, 2, 1, 'SELECT customer_id, fullname, email FROM ecommerce_exam.customers WHERE city = ''Hà Nội'';', FALSE, 0.00, '2026-03-05 08:15:10'),

-- Bài làm của user 5 cho câu 1 phòng 1: Lần 2 sửa lại đúng
(3, 2, 1, 'SELECT customer_id, fullname, email FROM ecommerce_exam.customers WHERE city = ''Hà Nội'' ORDER BY customer_id;', TRUE, 2.50, '2026-03-05 08:18:45'),

-- Bài làm của user 4 trong phòng tự luyện 2 (Câu 3)
(4, 3, 3, 'SELECT e.emp_id, e.emp_name FROM hr_management.employees e WHERE dept_id IS NULL;', TRUE, 2.00, '2026-03-06 14:15:20');

SELECT setval('submissions_submission_id_seq', (SELECT MAX(submission_id) FROM submissions));