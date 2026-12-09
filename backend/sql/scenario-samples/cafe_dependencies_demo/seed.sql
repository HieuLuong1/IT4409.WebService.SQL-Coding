INSERT INTO customers
SELECT i, 'Khách hàng ' || i, CASE WHEN i%2=0 THEN 'Hà Nội' ELSE 'Đà Nẵng' END
FROM generate_series(1,12) AS i;
INSERT INTO products VALUES
(1,'Cà phê đen','Cà phê',25000),(2,'Trà đào','Trà',30000),
(3,'Cà phê sữa','Cà phê',30000),(4,'Bạc xỉu','Cà phê',35000),
(5,'Trà chanh','Trà',20000),(6,'Trà sữa','Trà',40000),
(7,'Bánh croissant','Bánh',28000),(8,'Bánh chocolate','Bánh',45000);
INSERT INTO orders
SELECT i,((i-1)%12)+1,DATE '2026-11-01'+(i%20),
       CASE WHEN i%9=0 THEN 'cancelled' ELSE 'confirmed' END,0
FROM generate_series(1,40) AS i;
INSERT INTO order_items(item_id,order_id,product_id,quantity,unit_price)
SELECT (o.order_id-1)*2+n,o.order_id,p.product_id,1+((o.order_id+n)%3),p.unit_price
FROM orders o CROSS JOIN generate_series(1,2) AS n
JOIN products p ON p.product_id=((o.order_id+n-2)%8)+1;
