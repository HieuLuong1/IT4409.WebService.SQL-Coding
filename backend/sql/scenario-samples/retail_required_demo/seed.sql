INSERT INTO customers(customer_id,customer_name,region)
SELECT i, 'Khách hàng ' || i,
       CASE i % 3 WHEN 0 THEN 'Bắc' WHEN 1 THEN 'Trung' ELSE 'Nam' END
FROM generate_series(1,120) AS i;
INSERT INTO sales(sale_id,customer_id,amount,status)
SELECT i, ((i-1) % 120)+1, (100000 + (i % 15)*50000)::numeric(12,2),
       CASE WHEN i % 7=0 THEN 'cancelled' ELSE 'paid' END
FROM generate_series(1,600) AS i;
