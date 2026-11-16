-- Chạy từng SELECT riêng trong tab Chạy SQL. Không phụ thuộc CURRENT_DATE.

-- 1. Tổng tồn kho mỗi sản phẩm trên tất cả kho.
SELECT p.product_id,p.product_name,COALESCE(SUM(s.quantity),0) AS total_quantity FROM inventory_demo.products p LEFT JOIN inventory_demo.stocks s USING(product_id) GROUP BY p.product_id,p.product_name ORDER BY p.product_id;

-- 2. Sản phẩm có tổng tồn thấp hơn ngưỡng nhập thêm.
SELECT p.product_id,p.product_name,COALESCE(SUM(s.quantity),0) AS total_quantity,p.reorder_level FROM inventory_demo.products p LEFT JOIN inventory_demo.stocks s USING(product_id) GROUP BY p.product_id,p.product_name,p.reorder_level HAVING COALESCE(SUM(s.quantity),0)<p.reorder_level ORDER BY p.product_id;

-- 3. Giá trị hàng trong từng kho, gồm kho rỗng.
SELECT w.warehouse_name,COALESCE(SUM(s.quantity*p.unit_price),0) AS stock_value FROM inventory_demo.warehouses w LEFT JOIN inventory_demo.stocks s USING(warehouse_id) LEFT JOIN inventory_demo.products p USING(product_id) GROUP BY w.warehouse_id,w.warehouse_name ORDER BY w.warehouse_id;
