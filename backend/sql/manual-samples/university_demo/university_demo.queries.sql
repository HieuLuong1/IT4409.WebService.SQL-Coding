-- 6 câu hỏi SELECT độc lập, giữ thứ tự cố định khi đưa vào phòng.
-- Chạy từng câu riêng; không phụ thuộc ngày hiện tại.

-- 1. Liệt kê mã sinh viên, họ tên và email của tất cả sinh viên. Sắp xếp theo mã sinh viên tăng dần.
SELECT student_id, full_name, email FROM university_demo.students ORDER BY student_id;

-- 2. Liệt kê mã sinh viên, họ tên và tên khoa, bao gồm sinh viên chưa được gán khoa. Sắp xếp theo mã sinh viên tăng dần.
SELECT s.student_id, s.full_name, d.department_name FROM university_demo.students s LEFT JOIN university_demo.departments d USING (department_id) ORDER BY s.student_id;

-- 3. Liệt kê mã học phần, tên học phần và số tín chỉ của các học phần có ít nhất 3 tín chỉ. Sắp xếp theo số tín chỉ giảm dần, sau đó mã học phần tăng dần.
SELECT course_code, course_name, credits FROM university_demo.courses WHERE credits >= 3 ORDER BY credits DESC, course_code;

-- 4. Đếm số sinh viên đăng ký từng học phần, bao gồm học phần chưa có sinh viên. Trả về course_code, student_count và sắp xếp theo course_code tăng dần.
SELECT c.course_code, COUNT(e.student_id) AS student_count FROM university_demo.courses c LEFT JOIN university_demo.enrollments e USING (course_id) GROUP BY c.course_id, c.course_code ORDER BY c.course_code;

-- 5. Tính điểm trung bình của mỗi sinh viên đã có ít nhất một điểm, làm tròn 2 chữ số thập phân. Trả về student_id, average_grade; sắp xếp điểm giảm dần, sau đó mã sinh viên tăng dần.
SELECT s.student_id, ROUND(AVG(e.grade), 2) AS average_grade FROM university_demo.students s JOIN university_demo.enrollments e USING (student_id) GROUP BY s.student_id HAVING COUNT(e.grade) > 0 ORDER BY average_grade DESC, s.student_id;

-- 6. Tìm sinh viên chưa đăng ký bất kỳ học phần nào. Trả về student_id, full_name, sắp xếp theo student_id tăng dần.
SELECT s.student_id, s.full_name FROM university_demo.students s WHERE NOT EXISTS (SELECT 1 FROM university_demo.enrollments e WHERE e.student_id = s.student_id) ORDER BY s.student_id;
