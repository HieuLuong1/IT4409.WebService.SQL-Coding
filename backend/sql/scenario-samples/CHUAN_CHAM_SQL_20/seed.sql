INSERT INTO customers
SELECT i, 'Khách hàng ' || i,
       CASE WHEN i % 3 = 0 THEN 'Đà Nẵng' WHEN i % 3 = 1 THEN 'Hà Nội' ELSE 'Hải Phòng' END
FROM generate_series(1,24) AS t(i);
INSERT INTO products
SELECT i, 'Sản phẩm ' || i, (i * 50000)::numeric(12,2)
FROM generate_series(1,12) AS t(i);
INSERT INTO orders
SELECT i, ((i-1)%24)+1, ((i-1)%12)+1, (i%4)+1,
       CASE WHEN i%5=0 THEN 'cancelled' ELSE 'confirmed' END, 0
FROM generate_series(1,48) AS t(i);
