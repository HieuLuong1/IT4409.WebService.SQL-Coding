-- Tùy chọn: kiểm tra bộ dữ liệu nguyên bản; không đăng ký DB/câu hỏi lên Supabase.
DO $check$
DECLARE actual jsonb;
BEGIN
    IF (SELECT count(*) FROM hotel_demo.room_types) <> 3 THEN RAISE EXCEPTION 'Sai số dòng bảng room_types'; END IF;
    IF (SELECT count(*) FROM hotel_demo.rooms) <> 5 THEN RAISE EXCEPTION 'Sai số dòng bảng rooms'; END IF;
    IF (SELECT count(*) FROM hotel_demo.guests) <> 4 THEN RAISE EXCEPTION 'Sai số dòng bảng guests'; END IF;
    IF (SELECT count(*) FROM hotel_demo.bookings) <> 5 THEN RAISE EXCEPTION 'Sai số dòng bảng bookings'; END IF;
    -- 1. Giá trị đặt phòng theo phòng, loại đơn hủy; bao gồm cả đặt phòng tương lai nên không phải doanh thu đã thu.
    SELECT COALESCE(jsonb_agg(to_jsonb(r)), '[]'::jsonb) INTO actual
    FROM (SELECT r.room_number, COALESCE(SUM((b.check_out-b.check_in)*b.nightly_rate),0) AS booking_value FROM hotel_demo.rooms r LEFT JOIN hotel_demo.bookings b ON b.room_id=r.room_id AND b.status<>'cancelled' GROUP BY r.room_id,r.room_number ORDER BY r.room_number) r;
    IF actual IS DISTINCT FROM '[{"room_number": "101", "booking_value": 1000000}, {"room_number": "102", "booking_value": 1500000}, {"room_number": "201", "booking_value": 4500000}, {"room_number": "202", "booking_value": 0}, {"room_number": "301", "booking_value": 0}]'::jsonb THEN
        RAISE EXCEPTION 'Kết quả truy vấn 1 không đúng: %', actual;
    END IF;
    -- 2. Chi tiết đặt phòng không bị hủy.
    SELECT COALESCE(jsonb_agg(to_jsonb(r)), '[]'::jsonb) INTO actual
    FROM (SELECT b.booking_id,g.full_name,r.room_number,b.check_out-b.check_in AS nights FROM hotel_demo.bookings b JOIN hotel_demo.guests g USING(guest_id) JOIN hotel_demo.rooms r USING(room_id) WHERE b.status<>'cancelled' ORDER BY b.booking_id) r;
    IF actual IS DISTINCT FROM '[{"booking_id": 1, "full_name": "Lê Hoàng Nam", "room_number": "101", "nights": 2}, {"booking_id": 2, "full_name": "Trần Hà My", "room_number": "201", "nights": 3}, {"booking_id": 3, "full_name": "Lê Hoàng Nam", "room_number": "102", "nights": 3}, {"booking_id": 5, "full_name": "Trần Hà My", "room_number": "201", "nights": 2}]'::jsonb THEN
        RAISE EXCEPTION 'Kết quả truy vấn 2 không đúng: %', actual;
    END IF;
    -- 3. Phòng trống vào ngày cố định 16/11/2026; ngày check_out không tính là ngày ở.
    SELECT COALESCE(jsonb_agg(to_jsonb(r)), '[]'::jsonb) INTO actual
    FROM (SELECT r.room_number FROM hotel_demo.rooms r WHERE NOT EXISTS (SELECT 1 FROM hotel_demo.bookings b WHERE b.room_id=r.room_id AND b.status IN ('confirmed','checked_in') AND b.check_in<=DATE '2026-11-16' AND b.check_out>DATE '2026-11-16') ORDER BY r.room_number) r;
    IF actual IS DISTINCT FROM '[{"room_number": "101"}, {"room_number": "201"}, {"room_number": "202"}, {"room_number": "301"}]'::jsonb THEN
        RAISE EXCEPTION 'Kết quả truy vấn 3 không đúng: %', actual;
    END IF;
END;
$check$;
