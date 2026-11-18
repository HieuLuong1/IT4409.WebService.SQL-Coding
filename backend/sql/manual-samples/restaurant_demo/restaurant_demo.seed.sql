-- Dữ liệu giả lập phục vụ test; nạp sau file DDL cùng tên.
INSERT INTO restaurant_demo.categories VALUES
(1, 'Món chính'), (2, 'Đồ uống'), (3, 'Tráng miệng');
INSERT INTO restaurant_demo.menu_items VALUES
(1, 'Cơm gà', 1, 55000), (2, 'Phở bò', 1, 50000), (3, 'Bún chả', 1, 45000),
(4, 'Trà đá', 2, 5000), (5, 'Cà phê', 2, 25000), (6, 'Bánh flan', 3, 20000);
INSERT INTO restaurant_demo.orders VALUES
(1, '2026-11-01', 'paid'), (2, '2026-11-02', 'paid'),
(3, '2026-11-02', 'cancelled'), (4, '2026-11-03', 'open'), (5, '2026-11-03', 'paid');
INSERT INTO restaurant_demo.order_items VALUES
(1, 1, 2, 55000), (1, 4, 2, 5000), (2, 2, 1, 50000), (2, 5, 2, 25000),
(3, 3, 3, 45000), (4, 1, 1, 55000), (4, 4, 1, 5000);

-- Đồng bộ identity sau khi chèn ID cố định; INSERT tiếp theo không trùng khóa.
SELECT setval(pg_get_serial_sequence('restaurant_demo.categories','category_id'), 3);
SELECT setval(pg_get_serial_sequence('restaurant_demo.menu_items','item_id'), 6);
SELECT setval(pg_get_serial_sequence('restaurant_demo.orders','order_id'), 5);
