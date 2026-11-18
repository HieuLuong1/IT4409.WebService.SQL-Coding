-- 6 câu hỏi SELECT độc lập, giữ thứ tự cố định khi đưa vào phòng.
-- Chạy từng câu riêng; không phụ thuộc ngày hiện tại.

-- 1. Liệt kê số phòng, tên loại phòng và giá cơ bản mỗi đêm. Trả về room_number, type_name, base_rate, sắp xếp theo số phòng tăng dần.
SELECT r.room_number, t.type_name, t.base_rate FROM hotel_demo.rooms r JOIN hotel_demo.room_types t USING (type_id) ORDER BY r.room_number;

-- 2. Liệt kê các lượt đặt phòng không bị hủy, gồm booking_id, full_name, room_number và nights (số đêm lưu trú). Sắp xếp theo booking_id tăng dần.
SELECT b.booking_id, g.full_name, r.room_number, b.check_out - b.check_in AS nights FROM hotel_demo.bookings b JOIN hotel_demo.guests g USING (guest_id) JOIN hotel_demo.rooms r USING (room_id) WHERE b.status <> 'cancelled' ORDER BY b.booking_id;

-- 3. Tính tổng giá trị đặt phòng của từng phòng theo số đêm nhân nightly_rate, loại lượt đã hủy và tính cả đặt phòng tương lai. Phòng chưa có đặt phòng hợp lệ nhận giá trị 0. Trả về room_number, booking_value; sắp xếp theo số phòng.
SELECT r.room_number, COALESCE(SUM((b.check_out - b.check_in) * b.nightly_rate), 0) AS booking_value FROM hotel_demo.rooms r LEFT JOIN hotel_demo.bookings b ON b.room_id = r.room_id AND b.status <> 'cancelled' GROUP BY r.room_id, r.room_number ORDER BY r.room_number;

-- 4. Tìm các phòng trống ngày 16/11/2026. Chỉ lượt confirmed hoặc checked_in giữ phòng; ngày check_out không tính là ngày ở. Trả về room_number theo thứ tự tăng dần.
SELECT r.room_number FROM hotel_demo.rooms r WHERE NOT EXISTS (SELECT 1 FROM hotel_demo.bookings b WHERE b.room_id = r.room_id AND b.status IN ('confirmed', 'checked_in') AND b.check_in <= DATE '2026-11-16' AND b.check_out > DATE '2026-11-16') ORDER BY r.room_number;

-- 5. Tìm khách hàng chưa từng có lượt đặt phòng không bị hủy. Trả về guest_id, full_name, sắp xếp theo guest_id tăng dần.
SELECT g.guest_id, g.full_name FROM hotel_demo.guests g WHERE NOT EXISTS (SELECT 1 FROM hotel_demo.bookings b WHERE b.guest_id = g.guest_id AND b.status <> 'cancelled') ORDER BY g.guest_id;

-- 6. Thống kê số lượt đặt phòng và tổng số đêm của từng khách, bỏ lượt bị hủy và bao gồm khách chưa đặt phòng. Trả về guest_id, full_name, booking_count, total_nights; sắp xếp theo guest_id.
SELECT g.guest_id, g.full_name, COUNT(b.booking_id) AS booking_count, COALESCE(SUM(b.check_out - b.check_in), 0) AS total_nights FROM hotel_demo.guests g LEFT JOIN hotel_demo.bookings b ON b.guest_id = g.guest_id AND b.status <> 'cancelled' GROUP BY g.guest_id, g.full_name ORDER BY g.guest_id;
