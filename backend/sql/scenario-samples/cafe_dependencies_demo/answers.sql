-- Câu 1; cần làm trước: []
SELECT product_id,product_name,category,unit_price FROM products ORDER BY product_id;

-- Câu 2; cần làm trước: []
SELECT customer_id,customer_name,city FROM customers WHERE customer_id<1000 ORDER BY customer_id;

-- Câu 3; cần làm trước: []
SELECT o.order_id,c.customer_name,o.order_date,o.status FROM orders o JOIN customers c USING(customer_id) WHERE o.order_id<1000 AND o.status='confirmed' ORDER BY o.order_id;

-- Câu 4; cần làm trước: []
INSERT INTO customers(customer_id,customer_name,city) VALUES (9001,'Nguyễn An','Hà Nội');

-- Câu 5; cần làm trước: [4]
INSERT INTO orders(order_id,customer_id,order_date,status,discount_amount) VALUES (9001,9001,DATE '2026-12-01','draft',0);

-- Câu 6; cần làm trước: [4, 5]
INSERT INTO order_items(item_id,order_id,product_id,quantity,unit_price) SELECT 90010+product_id,9001,product_id,CASE WHEN product_id=1 THEN 2 ELSE 1 END,unit_price FROM products WHERE product_id IN (1,2);

-- Câu 7; cần làm trước: [6]
SELECT order_id,sum(quantity*unit_price) AS subtotal FROM order_items WHERE order_id=9001 GROUP BY order_id;

-- Câu 8; cần làm trước: [6]
UPDATE orders SET status='confirmed' WHERE order_id=9001;

-- Câu 9; cần làm trước: [8]
UPDATE orders SET discount_amount=10000 WHERE order_id=9001 AND status='confirmed';

-- Câu 10; cần làm trước: [6, 9]
SELECT o.order_id,sum(i.quantity*i.unit_price) AS subtotal,o.discount_amount,sum(i.quantity*i.unit_price)-o.discount_amount AS amount_due FROM orders o JOIN order_items i USING(order_id) WHERE o.order_id=9001 GROUP BY o.order_id,o.discount_amount;

-- Câu 11; cần làm trước: []
SELECT category,count(*) AS product_count,round(avg(unit_price),2) AS average_price FROM products GROUP BY category ORDER BY category;

-- Câu 12; cần làm trước: [4, 10]
SELECT c.customer_id,c.customer_name,o.order_id,o.status,sum(i.quantity) AS total_quantity,sum(i.quantity*i.unit_price) AS subtotal,o.discount_amount,sum(i.quantity*i.unit_price)-o.discount_amount AS amount_due FROM customers c JOIN orders o USING(customer_id) JOIN order_items i USING(order_id) WHERE o.order_id=9001 GROUP BY c.customer_id,c.customer_name,o.order_id,o.status,o.discount_amount;
