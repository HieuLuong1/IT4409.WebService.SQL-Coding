-- Synthetic fixture data, not a copy of production/student data.
INSERT INTO ecommerce_exam.customers VALUES
(101, 'Lê Văn An', 'an.lv@gmail.com', 'Hà Nội'),
(102, 'Nguyễn Thu Hà', 'ha.nt@example.test', 'Đà Nẵng'),
(103, 'Đỗ Minh Anh', 'anh.dm@example.test', 'TP. Hồ Chí Minh'),
(105, 'Phạm Minh Tuấn', 'tuan.pm@gmail.com', 'Hà Nội');
INSERT INTO ecommerce_exam.categories VALUES
(1, 'Laptop & Linh kiện'), (2, 'Điện thoại'), (3, 'Phụ kiện');
INSERT INTO ecommerce_exam.products VALUES
(201, 1, 'Bộ linh kiện mẫu', 1000000),
(202, 2, 'Điện thoại mẫu', 1000000),
(203, 3, 'Chuột máy tính mẫu', 100000);

-- 142 distinct orders, 250 units * 1,000,000 = 250,000,000 VND in 2025.
INSERT INTO ecommerce_exam.orders
SELECT 1000 + n, CASE WHEN n % 2 = 0 THEN 101 ELSE 105 END,
       DATE '2025-01-01' + ((n - 1) % 365)
FROM generate_series(1, 142) AS n;
INSERT INTO ecommerce_exam.order_items(order_id, product_id, quantity, unit_price)
SELECT 1000 + n, 201, CASE WHEN n = 1 THEN 109 ELSE 1 END, 1000000
FROM generate_series(1, 142) AS n;

-- 98 distinct orders, 180 units * 1,000,000 = 180,000,000 VND in 2025.
INSERT INTO ecommerce_exam.orders
SELECT 2000 + n, CASE WHEN n % 2 = 0 THEN 102 ELSE 103 END,
       DATE '2025-02-01' + ((n - 1) % 300)
FROM generate_series(1, 98) AS n;
INSERT INTO ecommerce_exam.order_items(order_id, product_id, quantity, unit_price)
SELECT 2000 + n, 202, CASE WHEN n = 1 THEN 83 ELSE 1 END, 1000000
FROM generate_series(1, 98) AS n;

-- Filter cases: low-revenue category and orders outside 2025.
INSERT INTO ecommerce_exam.orders VALUES
(3001, 101, '2025-06-01'), (3002, 102, '2024-12-31'), (3003, 105, '2026-01-01');
INSERT INTO ecommerce_exam.order_items(order_id, product_id, quantity, unit_price) VALUES
(3001, 203, 2, 100000), (3002, 201, 500, 1000000), (3003, 202, 500, 1000000);
