-- Chạy từng SELECT riêng trong tab Chạy SQL. Không phụ thuộc CURRENT_DATE.

-- 1. Sinh viên và khoa, gồm cả sinh viên chưa có khoa.
SELECT s.student_id, s.full_name, d.department_name FROM university_demo.students s LEFT JOIN university_demo.departments d USING(department_id) ORDER BY s.student_id;

-- 2. Số sinh viên đăng ký từng môn, gồm cả môn chưa có ai.
SELECT c.course_code, COUNT(e.student_id) AS student_count FROM university_demo.courses c LEFT JOIN university_demo.enrollments e USING(course_id) GROUP BY c.course_id,c.course_code ORDER BY c.course_id;

-- 3. Điểm trung bình của sinh viên đã có điểm.
SELECT s.student_id, ROUND(AVG(e.grade),2) AS average_grade FROM university_demo.students s JOIN university_demo.enrollments e USING(student_id) GROUP BY s.student_id HAVING COUNT(e.grade)>0 ORDER BY average_grade DESC,s.student_id;
