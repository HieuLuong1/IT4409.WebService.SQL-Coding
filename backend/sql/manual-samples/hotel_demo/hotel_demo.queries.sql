-- Chạy từng SELECT riêng trong tab Chạy SQL. Không phụ thuộc CURRENT_DATE.

-- 1. Giá trị đặt phòng theo phòng, loại đơn hủy; bao gồm cả đặt phòng tương lai nên không phải doanh thu đã thu.
SELECT r.room_number, COALESCE(SUM((b.check_out-b.check_in)*b.nightly_rate),0) AS booking_value FROM hotel_demo.rooms r LEFT JOIN hotel_demo.bookings b ON b.room_id=r.room_id AND b.status<>'cancelled' GROUP BY r.room_id,r.room_number ORDER BY r.room_number;

-- 2. Chi tiết đặt phòng không bị hủy.
SELECT b.booking_id,g.full_name,r.room_number,b.check_out-b.check_in AS nights FROM hotel_demo.bookings b JOIN hotel_demo.guests g USING(guest_id) JOIN hotel_demo.rooms r USING(room_id) WHERE b.status<>'cancelled' ORDER BY b.booking_id;

-- 3. Phòng trống vào ngày cố định 16/11/2026; ngày check_out không tính là ngày ở.
SELECT r.room_number FROM hotel_demo.rooms r WHERE NOT EXISTS (SELECT 1 FROM hotel_demo.bookings b WHERE b.room_id=r.room_id AND b.status IN ('confirmed','checked_in') AND b.check_in<=DATE '2026-11-16' AND b.check_out>DATE '2026-11-16') ORDER BY r.room_number;
