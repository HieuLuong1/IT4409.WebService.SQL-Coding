-- Chạy từng SELECT riêng trong tab Chạy SQL. Không phụ thuộc CURRENT_DATE.

-- 1. Tổng tiền từng đơn, gồm đơn hủy và đơn chưa có món.
SELECT o.order_id,o.status,COALESCE(SUM(i.quantity*i.unit_price),0) AS total FROM restaurant_demo.orders o LEFT JOIN restaurant_demo.order_items i USING(order_id) GROUP BY o.order_id,o.status ORDER BY o.order_id;

-- 2. Doanh thu đã thanh toán theo danh mục, gồm danh mục chưa bán.
SELECT c.category_name,COALESCE(SUM(i.quantity*i.unit_price) FILTER (WHERE o.status='paid'),0) AS revenue FROM restaurant_demo.categories c LEFT JOIN restaurant_demo.menu_items m USING(category_id) LEFT JOIN restaurant_demo.order_items i USING(item_id) LEFT JOIN restaurant_demo.orders o USING(order_id) GROUP BY c.category_id,c.category_name ORDER BY c.category_id;

-- 3. Món chưa từng xuất hiện trong đơn đã thanh toán.
SELECT m.item_id,m.item_name FROM restaurant_demo.menu_items m WHERE NOT EXISTS (SELECT 1 FROM restaurant_demo.order_items i JOIN restaurant_demo.orders o USING(order_id) WHERE i.item_id=m.item_id AND o.status='paid') ORDER BY m.item_id;
