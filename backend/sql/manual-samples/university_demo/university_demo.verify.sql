-- Tùy chọn: kiểm tra bộ dữ liệu nguyên bản; không đăng ký DB/câu hỏi lên Supabase.
DO $check$
DECLARE actual jsonb;
BEGIN
    IF (SELECT count(*) FROM university_demo.departments) <> 3 THEN RAISE EXCEPTION 'Sai số dòng bảng departments'; END IF;
    IF (SELECT count(*) FROM university_demo.students) <> 5 THEN RAISE EXCEPTION 'Sai số dòng bảng students'; END IF;
    IF (SELECT count(*) FROM university_demo.courses) <> 4 THEN RAISE EXCEPTION 'Sai số dòng bảng courses'; END IF;
    IF (SELECT count(*) FROM university_demo.enrollments) <> 6 THEN RAISE EXCEPTION 'Sai số dòng bảng enrollments'; END IF;
    -- 1. Sinh viên và khoa, gồm cả sinh viên chưa có khoa.
    SELECT COALESCE(jsonb_agg(to_jsonb(r)), '[]'::jsonb) INTO actual
    FROM (SELECT s.student_id, s.full_name, d.department_name FROM university_demo.students s LEFT JOIN university_demo.departments d USING(department_id) ORDER BY s.student_id) r;
    IF actual IS DISTINCT FROM '[{"student_id": 101, "full_name": "Nguyễn Minh An", "department_name": "Công nghệ thông tin"}, {"student_id": 102, "full_name": "Trần Thu Hà", "department_name": "Công nghệ thông tin"}, {"student_id": 103, "full_name": "Lê Đức Minh", "department_name": "Kinh tế"}, {"student_id": 104, "full_name": "Phạm Ngọc Mai", "department_name": "Kinh tế"}, {"student_id": 105, "full_name": "Vũ Hoàng Long", "department_name": null}]'::jsonb THEN
        RAISE EXCEPTION 'Kết quả truy vấn 1 không đúng: %', actual;
    END IF;
    -- 2. Số sinh viên đăng ký từng môn, gồm cả môn chưa có ai.
    SELECT COALESCE(jsonb_agg(to_jsonb(r)), '[]'::jsonb) INTO actual
    FROM (SELECT c.course_code, COUNT(e.student_id) AS student_count FROM university_demo.courses c LEFT JOIN university_demo.enrollments e USING(course_id) GROUP BY c.course_id,c.course_code ORDER BY c.course_id) r;
    IF actual IS DISTINCT FROM '[{"course_code": "SQL01", "student_count": 3}, {"course_code": "DB01", "student_count": 2}, {"course_code": "WEB01", "student_count": 1}, {"course_code": "AI01", "student_count": 0}]'::jsonb THEN
        RAISE EXCEPTION 'Kết quả truy vấn 2 không đúng: %', actual;
    END IF;
    -- 3. Điểm trung bình của sinh viên đã có điểm.
    SELECT COALESCE(jsonb_agg(to_jsonb(r)), '[]'::jsonb) INTO actual
    FROM (SELECT s.student_id, ROUND(AVG(e.grade),2) AS average_grade FROM university_demo.students s JOIN university_demo.enrollments e USING(student_id) GROUP BY s.student_id HAVING COUNT(e.grade)>0 ORDER BY average_grade DESC,s.student_id) r;
    IF actual IS DISTINCT FROM '[{"student_id": 101, "average_grade": 8.75}, {"student_id": 102, "average_grade": 7.5}, {"student_id": 103, "average_grade": 6.5}]'::jsonb THEN
        RAISE EXCEPTION 'Kết quả truy vấn 3 không đúng: %', actual;
    END IF;
END;
$check$;
