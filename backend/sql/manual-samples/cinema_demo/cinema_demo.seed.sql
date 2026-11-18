-- Dữ liệu giả lập phục vụ test; nạp sau file DDL cùng tên.
INSERT INTO cinema_demo.movies VALUES
(1, 'Cuộc phiêu lưu kỳ thú', 105), (2, 'Bí mật thành phố', 120), (3, 'Ngày hè', 90);
INSERT INTO cinema_demo.auditoriums VALUES (1, 'Phòng A', 60), (2, 'Phòng B', 40);
INSERT INTO cinema_demo.screenings VALUES
(1, 1, 1, '2026-11-16 18:00:00', 90000), (2, 2, 2, '2026-11-16 19:00:00', 110000),
(3, 1, 1, '2026-11-17 18:00:00', 90000), (4, 3, 2, '2026-11-17 20:00:00', 80000);
INSERT INTO cinema_demo.tickets VALUES
(1, 1, 'A01', 90000, 'paid'), (2, 1, 'A02', 90000, 'paid'),
(3, 1, 'A03', 90000, 'reserved'), (4, 2, 'B01', 110000, 'paid'),
(5, 2, 'B02', 110000, 'cancelled'), (6, 2, 'B02', 110000, 'paid'),
(7, 3, 'A01', 90000, 'paid'), (8, 3, 'A02', 90000, 'reserved');

-- Đồng bộ identity sau khi chèn ID cố định; INSERT tiếp theo không trùng khóa.
SELECT setval(pg_get_serial_sequence('cinema_demo.movies','movie_id'), 3);
SELECT setval(pg_get_serial_sequence('cinema_demo.auditoriums','auditorium_id'), 2);
SELECT setval(pg_get_serial_sequence('cinema_demo.screenings','screening_id'), 4);
SELECT setval(pg_get_serial_sequence('cinema_demo.tickets','ticket_id'), 8);
