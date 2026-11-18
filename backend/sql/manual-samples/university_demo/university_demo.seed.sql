-- Dữ liệu giả lập phục vụ test; nạp sau file DDL cùng tên.
INSERT INTO university_demo.departments VALUES
(1, 'Công nghệ thông tin'), (2, 'Kinh tế'), (3, 'Ngoại ngữ');
INSERT INTO university_demo.students VALUES
(101, 'Nguyễn Minh An', 'an@example.test', 1),
(102, 'Trần Thu Hà', 'ha@example.test', 1),
(103, 'Lê Đức Minh', 'minh@example.test', 2),
(104, 'Phạm Ngọc Mai', 'mai@example.test', 2),
(105, 'Vũ Hoàng Long', 'long@example.test', NULL);
INSERT INTO university_demo.courses VALUES
(1, 'SQL01', 'SQL cơ bản', 3), (2, 'DB01', 'Thiết kế CSDL', 3),
(3, 'WEB01', 'Lập trình Web', 4), (4, 'AI01', 'Nhập môn AI', 3);
INSERT INTO university_demo.enrollments VALUES
(101, 1, '2026-09-01', 8.50), (101, 2, '2026-09-01', 9.00),
(102, 1, '2026-09-01', 7.00), (102, 3, '2026-09-01', 8.00),
(103, 2, '2026-09-01', 6.50), (104, 1, '2026-09-01', NULL);

-- Đồng bộ identity sau khi chèn ID cố định; INSERT tiếp theo không trùng khóa.
SELECT setval(pg_get_serial_sequence('university_demo.departments','department_id'), 3);
SELECT setval(pg_get_serial_sequence('university_demo.students','student_id'), 105);
SELECT setval(pg_get_serial_sequence('university_demo.courses','course_id'), 4);
