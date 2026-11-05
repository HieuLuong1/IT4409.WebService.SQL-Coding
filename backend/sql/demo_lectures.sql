-- Dữ liệu demo bổ sung cho module Bài giảng và Trắc nghiệm.
-- KHÔNG sửa setup.sql / mockdata.sql. Chạy tay MỘT LẦN sau khi đã nạp hai file đó.
-- Không ghi question_id nên sequence tự cấp (mockdata đã setval).

-- 1. Trỏ slide tới file PDF thật đặt trong frontend/public/slides/
UPDATE slides SET url = '/slides/dbms_ch1_p1.pdf' WHERE slide_id = 1;
UPDATE slides SET url = '/slides/dbms_ch1_p2.pdf' WHERE slide_id = 2;
UPDATE slides SET url = '/slides/dbms_ch2_join.pdf' WHERE slide_id = 3;
UPDATE slides SET url = '/slides/dbms_ch3_bcnf.pdf' WHERE slide_id = 4;

-- 2. Thêm câu hỏi để đủ 5 câu cho chương 1 và 2, và có câu cho chương 3
-- slide_checkpoint = slide_id của slide mà câu hỏi hiện ra sau khi học xong
INSERT INTO theory_questions (chapter_id, content, options, correct_option, source, status, slide_checkpoint) VALUES
(1, 'Khóa ngoại (FOREIGN KEY) dùng để làm gì?',
 '{"A": "Đảm bảo giá trị duy nhất trong bảng", "B": "Liên kết một cột với khóa chính hoặc khóa duy nhất của bảng khác", "C": "Tăng tốc truy vấn SELECT", "D": "Mã hóa dữ liệu của cột"}'::jsonb,
 'B', 'Slide 1 - Trang 15', 'active', 1),
(1, 'Ràng buộc toàn vẹn thực thể yêu cầu điều gì?',
 '{"A": "Khóa chính không được NULL", "B": "Khóa ngoại luôn phải NULL", "C": "Mọi cột phải có kiểu số", "D": "Bảng phải có tối thiểu 10 dòng"}'::jsonb,
 'A', 'Slide 2 - Trang 3', 'active', 2),
(1, 'Lệnh nào tạo bảng trong PostgreSQL?',
 '{"A": "MAKE TABLE", "B": "NEW TABLE", "C": "CREATE TABLE", "D": "BUILD TABLE"}'::jsonb,
 'C', 'Slide 1 - Trang 20', 'active', NULL),
(2, 'INNER JOIN trả về các dòng nào?',
 '{"A": "Mọi dòng của bảng trái", "B": "Chỉ các dòng khớp điều kiện ở cả hai bảng", "C": "Mọi dòng của bảng phải", "D": "Tích Descartes của hai bảng"}'::jsonb,
 'B', 'Slide 3 - Trang 2', 'active', 3),
(2, 'FULL OUTER JOIN khác INNER JOIN ở điểm nào?',
 '{"A": "Giữ cả các dòng không khớp ở hai bảng và điền NULL", "B": "Không cần điều kiện kết", "C": "Chỉ chạy được trên hai bảng cùng cấu trúc", "D": "Không khác nhau"}'::jsonb,
 'A', 'Slide 3 - Trang 7', 'active', NULL),
(2, 'Để lọc nhóm sau khi GROUP BY ta dùng mệnh đề nào?',
 '{"A": "WHERE", "B": "ORDER BY", "C": "HAVING", "D": "LIMIT"}'::jsonb,
 'C', 'Slide 3 - Trang 11', 'active', NULL),
(3, 'Một lược đồ ở dạng BCNF khi nào?',
 '{"A": "Mọi phụ thuộc hàm không tầm thường có vế trái là siêu khóa", "B": "Không có khóa ngoại", "C": "Mọi cột đều là khóa chính", "D": "Không có giá trị NULL"}'::jsonb,
 'A', 'Slide 4 - Trang 6', 'active', 4),
(3, 'Phân rã quan hệ cần đảm bảo tính chất nào để không mất thông tin?',
 '{"A": "Phân rã bảo toàn số cột", "B": "Phân rã không mất mát thông tin (lossless join)", "C": "Phân rã tạo thêm khóa ngoại", "D": "Phân rã làm giảm số dòng"}'::jsonb,
 'B', 'Slide 4 - Trang 9', 'active', NULL);