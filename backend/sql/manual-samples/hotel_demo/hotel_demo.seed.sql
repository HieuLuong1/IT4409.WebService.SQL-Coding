-- Dữ liệu giả lập phục vụ test; nạp sau file DDL cùng tên.
INSERT INTO hotel_demo.room_types VALUES
(1, 'Standard', 500000), (2, 'Deluxe', 900000), (3, 'Suite', 1500000);
INSERT INTO hotel_demo.rooms VALUES
(1, '101', 1), (2, '102', 1), (3, '201', 2), (4, '202', 2), (5, '301', 3);
INSERT INTO hotel_demo.guests VALUES
(1, 'Lê Hoàng Nam', 'nam@example.test'), (2, 'Trần Hà My', 'my@example.test'),
(3, 'Phạm Minh Đức', 'duc@example.test'), (4, 'Nguyễn Ngọc An', 'an@example.test');
INSERT INTO hotel_demo.bookings VALUES
(1, 1, 1, '2026-11-01', '2026-11-03', 500000, 'checked_out'),
(2, 3, 2, '2026-11-10', '2026-11-13', 900000, 'checked_out'),
(3, 2, 1, '2026-11-15', '2026-11-18', 500000, 'confirmed'),
(4, 4, 3, '2026-11-16', '2026-11-20', 900000, 'cancelled'),
(5, 3, 2, '2026-11-20', '2026-11-22', 900000, 'confirmed');

-- Đồng bộ identity sau khi chèn ID cố định; INSERT tiếp theo không trùng khóa.
SELECT setval(pg_get_serial_sequence('hotel_demo.room_types','type_id'), 3);
SELECT setval(pg_get_serial_sequence('hotel_demo.rooms','room_id'), 5);
SELECT setval(pg_get_serial_sequence('hotel_demo.guests','guest_id'), 4);
SELECT setval(pg_get_serial_sequence('hotel_demo.bookings','booking_id'), 5);
