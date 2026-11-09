-- Kiểm tra 5 SQL đáp án trên DB Docker đã nạp DDL/seed. Chỉ đọc dữ liệu.
-- Thành công: không phát sinh exception; dùng dữ liệu mẫu nguyên bản.
DO $verify$
DECLARE actual jsonb;
BEGIN
    -- Câu 1: Liệt kê book_id, title, publication_year của sách xuất bản từ năm 2020 trở đi. Sắp xếp publication_year giảm dần, sau đó book_id tăng dần.
    SELECT COALESCE(jsonb_agg(to_jsonb(result)), '[]'::jsonb) INTO actual
    FROM (SELECT book_id, title, publication_year FROM library_demo.books WHERE publication_year >= 2020 ORDER BY publication_year DESC, book_id ASC) AS result;
    IF actual IS DISTINCT FROM '[{"book_id": 2, "title": "SQL nâng cao", "publication_year": 2025}, {"book_id": 1, "title": "SQL cơ bản", "publication_year": 2023}, {"book_id": 6, "title": "Cơ sở dữ liệu thực hành", "publication_year": 2021}]'::jsonb THEN
        RAISE EXCEPTION 'Kết quả câu 1 không khớp dữ liệu mẫu: %', actual;
    END IF;

    -- Câu 2: Liệt kê toàn bộ sách cùng tên tác giả: book_id, title, author_name. Sắp xếp book_id tăng dần.
    SELECT COALESCE(jsonb_agg(to_jsonb(result)), '[]'::jsonb) INTO actual
    FROM (SELECT b.book_id, b.title, a.author_name FROM library_demo.books b JOIN library_demo.authors a ON a.author_id = b.author_id ORDER BY b.book_id ASC) AS result;
    IF actual IS DISTINCT FROM '[{"book_id": 1, "title": "SQL cơ bản", "author_name": "Nguyễn Thị Thu"}, {"book_id": 2, "title": "SQL nâng cao", "author_name": "Nguyễn Thị Thu"}, {"book_id": 3, "title": "Dế Mèn phiêu lưu ký", "author_name": "Tô Hoài"}, {"book_id": 4, "title": "Clean Code", "author_name": "Robert C. Martin"}, {"book_id": 5, "title": "Mắt biếc", "author_name": "Nguyễn Nhật Ánh"}, {"book_id": 6, "title": "Cơ sở dữ liệu thực hành", "author_name": "Nguyễn Thị Thu"}]'::jsonb THEN
        RAISE EXCEPTION 'Kết quả câu 2 không khớp dữ liệu mẫu: %', actual;
    END IF;

    -- Câu 3: Đếm số lượt mượn chưa trả của từng thành viên (returned_date IS NULL), gồm cả người có 0 lượt. Trả về member_id, full_name, active_loans; sắp xếp member_id tăng dần.
    SELECT COALESCE(jsonb_agg(to_jsonb(result)), '[]'::jsonb) INTO actual
    FROM (SELECT m.member_id, m.full_name, COUNT(l.loan_id) AS active_loans FROM library_demo.members m LEFT JOIN library_demo.loans l ON l.member_id = m.member_id AND l.returned_date IS NULL GROUP BY m.member_id, m.full_name ORDER BY m.member_id ASC) AS result;
    IF actual IS DISTINCT FROM '[{"member_id": 101, "full_name": "Lê Minh An", "active_loans": 1}, {"member_id": 102, "full_name": "Trần Thu Hà", "active_loans": 1}, {"member_id": 103, "full_name": "Phạm Đức Minh", "active_loans": 0}, {"member_id": 104, "full_name": "Nguyễn Ngọc Mai", "active_loans": 2}, {"member_id": 105, "full_name": "Vũ Hoàng Long", "active_loans": 0}]'::jsonb THEN
        RAISE EXCEPTION 'Kết quả câu 3 không khớp dữ liệu mẫu: %', actual;
    END IF;

    -- Câu 4: Tại ngày cố định 01/11/2026, tìm lượt mượn đã bắt đầu, chưa trả và quá hạn. Trả về loan_id, full_name, title, overdue_days (số ngày quá hạn). Sắp xếp overdue_days giảm dần, loan_id tăng dần. Dùng DATE '2026-11-01', không dùng CURRENT_DATE.
    SELECT COALESCE(jsonb_agg(to_jsonb(result)), '[]'::jsonb) INTO actual
    FROM (SELECT l.loan_id, m.full_name, b.title, DATE '2026-11-01' - l.due_date AS overdue_days FROM library_demo.loans l JOIN library_demo.members m ON m.member_id = l.member_id JOIN library_demo.books b ON b.book_id = l.book_id WHERE l.borrowed_date <= DATE '2026-11-01' AND l.returned_date IS NULL AND l.due_date < DATE '2026-11-01' ORDER BY overdue_days DESC, l.loan_id ASC) AS result;
    IF actual IS DISTINCT FROM '[{"loan_id": 3, "full_name": "Lê Minh An", "title": "SQL nâng cao", "overdue_days": 8}, {"loan_id": 5, "full_name": "Nguyễn Ngọc Mai", "title": "Clean Code", "overdue_days": 3}]'::jsonb THEN
        RAISE EXCEPTION 'Kết quả câu 4 không khớp dữ liệu mẫu: %', actual;
    END IF;

    -- Câu 5: Tìm sách được mượn ít nhất 2 lượt trong toàn bộ lịch sử, kể cả đã trả. Trả về book_id, title, borrow_count; sắp xếp borrow_count giảm dần, book_id tăng dần.
    SELECT COALESCE(jsonb_agg(to_jsonb(result)), '[]'::jsonb) INTO actual
    FROM (SELECT b.book_id, b.title, COUNT(l.loan_id) AS borrow_count FROM library_demo.books b JOIN library_demo.loans l ON l.book_id = b.book_id GROUP BY b.book_id, b.title HAVING COUNT(l.loan_id) >= 2 ORDER BY borrow_count DESC, b.book_id ASC) AS result;
    IF actual IS DISTINCT FROM '[{"book_id": 1, "title": "SQL cơ bản", "borrow_count": 3}, {"book_id": 2, "title": "SQL nâng cao", "borrow_count": 2}]'::jsonb THEN
        RAISE EXCEPTION 'Kết quả câu 5 không khớp dữ liệu mẫu: %', actual;
    END IF;

END;
$verify$;
