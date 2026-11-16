-- Chạy từng SELECT riêng trong tab Chạy SQL. Không phụ thuộc CURRENT_DATE.

-- 1. Số vé đã thanh toán từng suất, gồm suất chưa bán vé.
SELECT s.screening_id,m.title,COUNT(t.ticket_id) FILTER (WHERE t.status='paid') AS paid_tickets FROM cinema_demo.screenings s JOIN cinema_demo.movies m USING(movie_id) LEFT JOIN cinema_demo.tickets t USING(screening_id) GROUP BY s.screening_id,m.title ORDER BY s.screening_id;

-- 2. Doanh thu vé đã thanh toán theo phim.
SELECT m.movie_id,m.title,COALESCE(SUM(t.paid_price) FILTER (WHERE t.status='paid'),0) AS revenue FROM cinema_demo.movies m LEFT JOIN cinema_demo.screenings s USING(movie_id) LEFT JOIN cinema_demo.tickets t USING(screening_id) GROUP BY m.movie_id,m.title ORDER BY m.movie_id;

-- 3. Các vé mới đặt chỗ, chưa thanh toán.
SELECT ticket_id,screening_id,seat_number FROM cinema_demo.tickets WHERE status='reserved' ORDER BY ticket_id;
