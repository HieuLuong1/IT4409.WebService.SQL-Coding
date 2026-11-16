-- Dữ liệu giả lập phục vụ test; nạp sau file DDL cùng tên.
INSERT INTO inventory_demo.suppliers VALUES
(1, 'Thiết bị Anh Minh'), (2, 'Tin học Hà Nội'), (3, 'Nhà cung cấp mới');
INSERT INTO inventory_demo.products VALUES
(1, 'Bàn phím', 1, 500000, 10), (2, 'Chuột', 1, 250000, 15),
(3, 'Màn hình', 2, 3000000, 5), (4, 'Hub USB', 2, 200000, 8), (5, 'Loa', NULL, 700000, 4);
INSERT INTO inventory_demo.warehouses VALUES
(1, 'Kho Hà Nội'), (2, 'Kho Đà Nẵng'), (3, 'Kho TP. Hồ Chí Minh');
INSERT INTO inventory_demo.stocks VALUES
(1, 1, 8), (1, 2, 25), (1, 3, 2), (2, 1, 12), (2, 2, 0), (2, 4, 5), (2, 5, 3);

-- Đồng bộ identity sau khi chèn ID cố định; INSERT tiếp theo không trùng khóa.
SELECT setval(pg_get_serial_sequence('inventory_demo.suppliers','supplier_id'), 3);
SELECT setval(pg_get_serial_sequence('inventory_demo.products','product_id'), 5);
SELECT setval(pg_get_serial_sequence('inventory_demo.warehouses','warehouse_id'), 3);
