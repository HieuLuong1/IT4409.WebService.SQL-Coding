-- Tùy chọn: kiểm tra bộ dữ liệu nguyên bản; không đăng ký DB/câu hỏi lên Supabase.
DO $check$
DECLARE actual jsonb;
BEGIN
    IF (SELECT count(*) FROM cinema_demo.movies) <> 3 THEN RAISE EXCEPTION 'Sai số dòng bảng movies'; END IF;
    IF (SELECT count(*) FROM cinema_demo.auditoriums) <> 2 THEN RAISE EXCEPTION 'Sai số dòng bảng auditoriums'; END IF;
    IF (SELECT count(*) FROM cinema_demo.screenings) <> 4 THEN RAISE EXCEPTION 'Sai số dòng bảng screenings'; END IF;
    IF (SELECT count(*) FROM cinema_demo.tickets) <> 8 THEN RAISE EXCEPTION 'Sai số dòng bảng tickets'; END IF;
    -- 1. Số vé đã thanh toán từng suất, gồm suất chưa bán vé.
    SELECT COALESCE(jsonb_agg(to_jsonb(r)), '[]'::jsonb) INTO actual
    FROM (SELECT s.screening_id,m.title,COUNT(t.ticket_id) FILTER (WHERE t.status='paid') AS paid_tickets FROM cinema_demo.screenings s JOIN cinema_demo.movies m USING(movie_id) LEFT JOIN cinema_demo.tickets t USING(screening_id) GROUP BY s.screening_id,m.title ORDER BY s.screening_id) r;
    IF actual IS DISTINCT FROM '[{"screening_id": 1, "title": "Cuộc phiêu lưu kỳ thú", "paid_tickets": 2}, {"screening_id": 2, "title": "Bí mật thành phố", "paid_tickets": 2}, {"screening_id": 3, "title": "Cuộc phiêu lưu kỳ thú", "paid_tickets": 1}, {"screening_id": 4, "title": "Ngày hè", "paid_tickets": 0}]'::jsonb THEN
        RAISE EXCEPTION 'Kết quả truy vấn 1 không đúng: %', actual;
    END IF;
    -- 2. Doanh thu vé đã thanh toán theo phim.
    SELECT COALESCE(jsonb_agg(to_jsonb(r)), '[]'::jsonb) INTO actual
    FROM (SELECT m.movie_id,m.title,COALESCE(SUM(t.paid_price) FILTER (WHERE t.status='paid'),0) AS revenue FROM cinema_demo.movies m LEFT JOIN cinema_demo.screenings s USING(movie_id) LEFT JOIN cinema_demo.tickets t USING(screening_id) GROUP BY m.movie_id,m.title ORDER BY m.movie_id) r;
    IF actual IS DISTINCT FROM '[{"movie_id": 1, "title": "Cuộc phiêu lưu kỳ thú", "revenue": 270000}, {"movie_id": 2, "title": "Bí mật thành phố", "revenue": 220000}, {"movie_id": 3, "title": "Ngày hè", "revenue": 0}]'::jsonb THEN
        RAISE EXCEPTION 'Kết quả truy vấn 2 không đúng: %', actual;
    END IF;
    -- 3. Các vé mới đặt chỗ, chưa thanh toán.
    SELECT COALESCE(jsonb_agg(to_jsonb(r)), '[]'::jsonb) INTO actual
    FROM (SELECT ticket_id,screening_id,seat_number FROM cinema_demo.tickets WHERE status='reserved' ORDER BY ticket_id) r;
    IF actual IS DISTINCT FROM '[{"ticket_id": 3, "screening_id": 1, "seat_number": "A03"}, {"ticket_id": 8, "screening_id": 3, "seat_number": "A02"}]'::jsonb THEN
        RAISE EXCEPTION 'Kết quả truy vấn 3 không đúng: %', actual;
    END IF;
END;
$check$;
