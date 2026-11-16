-- 6 câu hỏi SELECT độc lập, giữ thứ tự cố định khi đưa vào phòng.
-- Chạy từng câu riêng; không phụ thuộc ngày hiện tại.

-- 1. Liệt kê các phim dài ít nhất 100 phút. Trả về movie_id, title, duration_minutes; sắp xếp thời lượng giảm dần rồi movie_id tăng dần.
SELECT movie_id, title, duration_minutes FROM cinema_demo.movies WHERE duration_minutes >= 100 ORDER BY duration_minutes DESC, movie_id;

-- 2. Liệt kê các suất chiếu gồm screening_id, title, auditorium_name, starts_at, ticket_price. Sắp xếp theo thời gian chiếu tăng dần, sau đó screening_id.
SELECT s.screening_id, m.title, a.auditorium_name, s.starts_at, s.ticket_price FROM cinema_demo.screenings s JOIN cinema_demo.movies m USING (movie_id) JOIN cinema_demo.auditoriums a USING (auditorium_id) ORDER BY s.starts_at, s.screening_id;

-- 3. Đếm số vé đã thanh toán từng suất chiếu, bao gồm suất chưa bán vé. Trả về screening_id, title, paid_tickets; sắp xếp theo screening_id.
SELECT s.screening_id, m.title, COUNT(t.ticket_id) FILTER (WHERE t.status = 'paid') AS paid_tickets FROM cinema_demo.screenings s JOIN cinema_demo.movies m USING (movie_id) LEFT JOIN cinema_demo.tickets t USING (screening_id) GROUP BY s.screening_id, m.title ORDER BY s.screening_id;

-- 4. Tính doanh thu vé đã thanh toán theo phim, bao gồm phim chưa có doanh thu (giá trị 0). Trả về movie_id, title, revenue; sắp xếp theo movie_id.
SELECT m.movie_id, m.title, COALESCE(SUM(t.paid_price) FILTER (WHERE t.status = 'paid'), 0) AS revenue FROM cinema_demo.movies m LEFT JOIN cinema_demo.screenings s USING (movie_id) LEFT JOIN cinema_demo.tickets t USING (screening_id) GROUP BY m.movie_id, m.title ORDER BY m.movie_id;

-- 5. Liệt kê các vé mới đặt chỗ nhưng chưa thanh toán (reserved). Trả về ticket_id, screening_id, seat_number; sắp xếp theo ticket_id tăng dần.
SELECT ticket_id, screening_id, seat_number FROM cinema_demo.tickets WHERE status = 'reserved' ORDER BY ticket_id;

-- 6. Tính số ghế đang giữ và số ghế còn trống từng suất chiếu. Vé paid và reserved giữ ghế, vé cancelled không giữ ghế. Trả về screening_id, auditorium_name, capacity, booked_seats, available_seats; sắp xếp theo screening_id.
SELECT s.screening_id, a.auditorium_name, a.capacity, COUNT(t.ticket_id) FILTER (WHERE t.status IN ('paid', 'reserved')) AS booked_seats, a.capacity - COUNT(t.ticket_id) FILTER (WHERE t.status IN ('paid', 'reserved')) AS available_seats FROM cinema_demo.screenings s JOIN cinema_demo.auditoriums a USING (auditorium_id) LEFT JOIN cinema_demo.tickets t USING (screening_id) GROUP BY s.screening_id, a.auditorium_name, a.capacity ORDER BY s.screening_id;
