-- Metadata + 5 câu hỏi cho CSDL quản lý, KHÔNG nạp vào DB thực hành Docker.
-- Supabase nhóm ĐÃ CÓ library_demo (ID 3), câu hỏi 4–8; không cần chạy lại.
-- Dùng khi dựng CSDL quản lý test khác với cùng schema. Không tạo/sửa schema.
-- Không ghi đè bản ghi hoặc đáp án đã có. ID lấy theo tên DB, không hardcode.
BEGIN;
DO $fixture$
DECLARE
    fixture_database_id integer;
    matches integer;
BEGIN
    SELECT COUNT(*), MIN(database_id) INTO matches, fixture_database_id
    FROM public.practice_databases WHERE database_name = 'library_demo';
    IF matches > 1 THEN RAISE EXCEPTION 'Tên library_demo bị trùng; cần kiểm tra thủ công.'; END IF;
    IF fixture_database_id IS NULL THEN
        INSERT INTO public.practice_databases(database_name, note)
        VALUES ('library_demo', 'DB mẫu quản lý thư viện để test local: authors, books, members, loans; 5 câu SQL độc lập, tổng 10 điểm.') RETURNING database_id INTO fixture_database_id;
    END IF;

    -- Câu 1: Liệt kê book_id, title, publication_year của sách xuất bản từ năm 2020 trở đi. Sắp xếp publication_year giảm dần, sau đó book_id tăng dần.
    INSERT INTO public.sql_questions
        (database_id, content, reference_sql, expected_result, points, question_order, unlock)
    SELECT fixture_database_id,
        'Liệt kê book_id, title, publication_year của sách xuất bản từ năm 2020 trở đi. Sắp xếp publication_year giảm dần, sau đó book_id tăng dần.',
        'SELECT book_id, title, publication_year FROM library_demo.books WHERE publication_year >= 2020 ORDER BY publication_year DESC, book_id ASC;',
        '{"columns": ["book_id", "title", "publication_year"], "rows": [[2, "SQL nâng cao", 2025], [1, "SQL cơ bản", 2023], [6, "Cơ sở dữ liệu thực hành", 2021]]}'::jsonb,
        2, 1, TRUE
    WHERE NOT EXISTS (SELECT 1 FROM public.sql_questions
        WHERE database_id = fixture_database_id AND question_order = 1);

    -- Câu 2: Liệt kê toàn bộ sách cùng tên tác giả: book_id, title, author_name. Sắp xếp book_id tăng dần.
    INSERT INTO public.sql_questions
        (database_id, content, reference_sql, expected_result, points, question_order, unlock)
    SELECT fixture_database_id,
        'Liệt kê toàn bộ sách cùng tên tác giả: book_id, title, author_name. Sắp xếp book_id tăng dần.',
        'SELECT b.book_id, b.title, a.author_name FROM library_demo.books b JOIN library_demo.authors a ON a.author_id = b.author_id ORDER BY b.book_id ASC;',
        '{"columns": ["book_id", "title", "author_name"], "rows": [[1, "SQL cơ bản", "Nguyễn Thị Thu"], [2, "SQL nâng cao", "Nguyễn Thị Thu"], [3, "Dế Mèn phiêu lưu ký", "Tô Hoài"], [4, "Clean Code", "Robert C. Martin"], [5, "Mắt biếc", "Nguyễn Nhật Ánh"], [6, "Cơ sở dữ liệu thực hành", "Nguyễn Thị Thu"]]}'::jsonb,
        2, 2, TRUE
    WHERE NOT EXISTS (SELECT 1 FROM public.sql_questions
        WHERE database_id = fixture_database_id AND question_order = 2);

    -- Câu 3: Đếm số lượt mượn chưa trả của từng thành viên (returned_date IS NULL), gồm cả người có 0 lượt. Trả về member_id, full_name, active_loans; sắp xếp member_id tăng dần.
    INSERT INTO public.sql_questions
        (database_id, content, reference_sql, expected_result, points, question_order, unlock)
    SELECT fixture_database_id,
        'Đếm số lượt mượn chưa trả của từng thành viên (returned_date IS NULL), gồm cả người có 0 lượt. Trả về member_id, full_name, active_loans; sắp xếp member_id tăng dần.',
        'SELECT m.member_id, m.full_name, COUNT(l.loan_id) AS active_loans FROM library_demo.members m LEFT JOIN library_demo.loans l ON l.member_id = m.member_id AND l.returned_date IS NULL GROUP BY m.member_id, m.full_name ORDER BY m.member_id ASC;',
        '{"columns": ["member_id", "full_name", "active_loans"], "rows": [[101, "Lê Minh An", 1], [102, "Trần Thu Hà", 1], [103, "Phạm Đức Minh", 0], [104, "Nguyễn Ngọc Mai", 2], [105, "Vũ Hoàng Long", 0]]}'::jsonb,
        2, 3, TRUE
    WHERE NOT EXISTS (SELECT 1 FROM public.sql_questions
        WHERE database_id = fixture_database_id AND question_order = 3);

    -- Câu 4: Tại ngày cố định 01/11/2026, tìm lượt mượn đã bắt đầu, chưa trả và quá hạn. Trả về loan_id, full_name, title, overdue_days (số ngày quá hạn). Sắp xếp overdue_days giảm dần, loan_id tăng dần. Dùng DATE '2026-11-01', không dùng CURRENT_DATE.
    INSERT INTO public.sql_questions
        (database_id, content, reference_sql, expected_result, points, question_order, unlock)
    SELECT fixture_database_id,
        'Tại ngày cố định 01/11/2026, tìm lượt mượn đã bắt đầu, chưa trả và quá hạn. Trả về loan_id, full_name, title, overdue_days (số ngày quá hạn). Sắp xếp overdue_days giảm dần, loan_id tăng dần. Dùng DATE ''2026-11-01'', không dùng CURRENT_DATE.',
        'SELECT l.loan_id, m.full_name, b.title, DATE ''2026-11-01'' - l.due_date AS overdue_days FROM library_demo.loans l JOIN library_demo.members m ON m.member_id = l.member_id JOIN library_demo.books b ON b.book_id = l.book_id WHERE l.borrowed_date <= DATE ''2026-11-01'' AND l.returned_date IS NULL AND l.due_date < DATE ''2026-11-01'' ORDER BY overdue_days DESC, l.loan_id ASC;',
        '{"columns": ["loan_id", "full_name", "title", "overdue_days"], "rows": [[3, "Lê Minh An", "SQL nâng cao", 8], [5, "Nguyễn Ngọc Mai", "Clean Code", 3]]}'::jsonb,
        2, 4, TRUE
    WHERE NOT EXISTS (SELECT 1 FROM public.sql_questions
        WHERE database_id = fixture_database_id AND question_order = 4);

    -- Câu 5: Tìm sách được mượn ít nhất 2 lượt trong toàn bộ lịch sử, kể cả đã trả. Trả về book_id, title, borrow_count; sắp xếp borrow_count giảm dần, book_id tăng dần.
    INSERT INTO public.sql_questions
        (database_id, content, reference_sql, expected_result, points, question_order, unlock)
    SELECT fixture_database_id,
        'Tìm sách được mượn ít nhất 2 lượt trong toàn bộ lịch sử, kể cả đã trả. Trả về book_id, title, borrow_count; sắp xếp borrow_count giảm dần, book_id tăng dần.',
        'SELECT b.book_id, b.title, COUNT(l.loan_id) AS borrow_count FROM library_demo.books b JOIN library_demo.loans l ON l.book_id = b.book_id GROUP BY b.book_id, b.title HAVING COUNT(l.loan_id) >= 2 ORDER BY borrow_count DESC, b.book_id ASC;',
        '{"columns": ["book_id", "title", "borrow_count"], "rows": [[1, "SQL cơ bản", 3], [2, "SQL nâng cao", 2]]}'::jsonb,
        2, 5, TRUE
    WHERE NOT EXISTS (SELECT 1 FROM public.sql_questions
        WHERE database_id = fixture_database_id AND question_order = 5);
END;
$fixture$;
COMMIT;
