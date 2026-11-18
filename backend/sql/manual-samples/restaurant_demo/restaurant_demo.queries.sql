-- 6 câu hỏi SELECT độc lập, giữ thứ tự cố định khi đưa vào phòng.
-- Chạy từng câu riêng; không phụ thuộc ngày hiện tại.

-- 1. Liệt kê mã món, tên món, danh mục và giá bán. Trả về item_id, item_name, category_name, price; sắp xếp theo item_id tăng dần.
SELECT m.item_id, m.item_name, c.category_name, m.price FROM restaurant_demo.menu_items m JOIN restaurant_demo.categories c USING (category_id) ORDER BY m.item_id;

-- 2. Tính tổng tiền từng đơn, bao gồm đơn bị hủy và đơn chưa có món (tổng tiền 0). Trả về order_id, status, total; sắp xếp theo order_id tăng dần.
SELECT o.order_id, o.status, COALESCE(SUM(i.quantity * i.unit_price), 0) AS total FROM restaurant_demo.orders o LEFT JOIN restaurant_demo.order_items i USING (order_id) GROUP BY o.order_id, o.status ORDER BY o.order_id;

-- 3. Tính doanh thu đã thanh toán theo danh mục, bao gồm danh mục chưa bán (doanh thu 0). Chỉ tính đơn paid. Trả về category_name, revenue; sắp xếp theo category_name.
SELECT c.category_name, COALESCE(SUM(i.quantity * i.unit_price) FILTER (WHERE o.status = 'paid'), 0) AS revenue FROM restaurant_demo.categories c LEFT JOIN restaurant_demo.menu_items m USING (category_id) LEFT JOIN restaurant_demo.order_items i USING (item_id) LEFT JOIN restaurant_demo.orders o USING (order_id) GROUP BY c.category_id, c.category_name ORDER BY c.category_name;

-- 4. Tìm các món chưa từng xuất hiện trong đơn đã thanh toán. Trả về item_id, item_name; sắp xếp theo item_id tăng dần.
SELECT m.item_id, m.item_name FROM restaurant_demo.menu_items m WHERE NOT EXISTS (SELECT 1 FROM restaurant_demo.order_items i JOIN restaurant_demo.orders o USING (order_id) WHERE i.item_id = m.item_id AND o.status = 'paid') ORDER BY m.item_id;

-- 5. Đếm tổng số phần đã bán của từng món, chỉ tính đơn paid, bao gồm món chưa bán (số lượng 0). Trả về item_id, item_name, sold_quantity; sắp xếp số lượng giảm dần rồi item_id tăng dần.
SELECT m.item_id, m.item_name, COALESCE(SUM(i.quantity) FILTER (WHERE o.status = 'paid'), 0) AS sold_quantity FROM restaurant_demo.menu_items m LEFT JOIN restaurant_demo.order_items i USING (item_id) LEFT JOIN restaurant_demo.orders o USING (order_id) GROUP BY m.item_id, m.item_name ORDER BY sold_quantity DESC, m.item_id;

-- 6. Thống kê số đơn đã thanh toán và doanh thu theo ngày. Mỗi đơn chỉ đếm một lần. Trả về ordered_on, paid_orders, revenue; sắp xếp theo ngày tăng dần.
SELECT o.ordered_on, COUNT(DISTINCT o.order_id) AS paid_orders, COALESCE(SUM(i.quantity * i.unit_price), 0) AS revenue FROM restaurant_demo.orders o LEFT JOIN restaurant_demo.order_items i USING (order_id) WHERE o.status = 'paid' GROUP BY o.ordered_on ORDER BY o.ordered_on;
