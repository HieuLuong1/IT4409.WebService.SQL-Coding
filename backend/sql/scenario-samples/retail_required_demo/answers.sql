-- Câu 1; tiên quyết: []
CREATE TABLE customer_summary(customer_id integer PRIMARY KEY REFERENCES customers(customer_id), total_paid numeric(14,2) NOT NULL, segment text NOT NULL DEFAULT 'standard');

-- Câu 2; tiên quyết: [1]
INSERT INTO customer_summary(customer_id,total_paid) SELECT c.customer_id,coalesce(sum(s.amount) FILTER (WHERE s.status='paid'),0) FROM customers c LEFT JOIN sales s USING(customer_id) GROUP BY c.customer_id;

-- Câu 3; tiên quyết: [2]
UPDATE customer_summary SET segment=CASE WHEN total_paid>=2000000 THEN 'vip' ELSE 'standard' END;

-- Câu 4; tiên quyết: [3]
SELECT c.customer_id,c.customer_name,c.region,s.total_paid,s.segment FROM customers c JOIN customer_summary s USING(customer_id) ORDER BY c.customer_id;

-- Câu 5; tiên quyết: [3]
SELECT c.region,count(*) AS customer_count,count(*) FILTER (WHERE s.segment='vip') AS vip_count,sum(s.total_paid) AS total_paid FROM customers c JOIN customer_summary s USING(customer_id) GROUP BY c.region ORDER BY c.region;

-- Câu 6; tiên quyết: [3]
SELECT c.customer_id,c.customer_name,s.total_paid,s.segment FROM customers c JOIN customer_summary s USING(customer_id) ORDER BY s.total_paid DESC,c.customer_id LIMIT 10;
