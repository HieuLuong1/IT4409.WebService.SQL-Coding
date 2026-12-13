-- Câu 1 | Cần làm: []
SELECT product_id, product_name, price FROM products ORDER BY product_id;

-- Câu 2 | Cần làm: []
SELECT customer_id, customer_name, city FROM customers WHERE customer_id < 1000 ORDER BY customer_id;

-- Câu 3 | Cần làm: []
INSERT INTO customers(customer_id,customer_name,city) VALUES (9001,'Nguyễn An','Hà Nội');

-- Câu 4 | Cần làm: [3]
SELECT customer_id, customer_name, city FROM customers WHERE customer_id=9001;

-- Câu 5 | Cần làm: [3]
INSERT INTO orders(order_id,customer_id,product_id,quantity,status,discount_amount) VALUES (9001,9001,1,2,'draft',0);

-- Câu 6 | Cần làm: [5]
SELECT o.order_id,c.customer_name,p.product_name,o.quantity,o.status FROM orders o JOIN customers c USING(customer_id) JOIN products p USING(product_id) WHERE o.order_id=9001;

-- Câu 7 | Cần làm: [5]
UPDATE orders SET quantity=3,status='confirmed' WHERE order_id=9001 RETURNING order_id,quantity,status;

-- Câu 8 | Cần làm: [7]
SELECT customer_id,count(*) AS confirmed_count FROM orders WHERE customer_id=9001 AND status='confirmed' GROUP BY customer_id;

-- Câu 9 | Cần làm: [7]
SELECT o.order_id,o.quantity*p.price AS subtotal FROM orders o JOIN products p USING(product_id) WHERE o.order_id=9001;

-- Câu 10 | Cần làm: [6, 9]
SELECT o.order_id,c.customer_name,o.quantity*p.price AS subtotal FROM orders o JOIN customers c USING(customer_id) JOIN products p USING(product_id) WHERE o.order_id=9001;

-- Câu 11 | Cần làm: [7]
UPDATE orders SET discount_amount=10000 WHERE order_id=9001;

-- Câu 12 | Cần làm: [8, 11]
SELECT o.order_id,c.customer_name,o.quantity,o.quantity*p.price AS subtotal,o.discount_amount,o.quantity*p.price-o.discount_amount AS amount_due FROM orders o JOIN customers c USING(customer_id) JOIN products p USING(product_id) WHERE o.order_id=9001 AND o.status='confirmed';

-- Câu 13 | Cần làm: [11]
DELETE FROM orders WHERE order_id=9001;

-- Câu 14 | Cần làm: [13]
SELECT count(*) AS remaining_orders FROM orders WHERE order_id=9001;

-- Câu 15 | Cần làm: [13]
CREATE INDEX idx_customers_city ON customers(city);

-- Câu 16 | Cần làm: [15]
ALTER TABLE customers ADD COLUMN loyalty_points integer NOT NULL DEFAULT 0;

-- Câu 17 | Cần làm: [16]
UPDATE customers SET loyalty_points=100 WHERE customer_id=9001;

-- Câu 18 | Cần làm: [17]
DROP INDEX idx_customers_city;

-- Câu 19 | Cần làm: [18]
ALTER TABLE customers DROP COLUMN loyalty_points;

-- Câu 20 | Cần làm: [14, 19]
SELECT customer_id,customer_name,city FROM customers ORDER BY customer_id;
