-- 6 câu hỏi SELECT độc lập, giữ thứ tự cố định khi đưa vào phòng.
-- Chạy từng câu riêng; không phụ thuộc ngày hiện tại.

-- 1. Liệt kê mã sản phẩm, tên sản phẩm, nhà cung cấp và đơn giá, bao gồm sản phẩm chưa có nhà cung cấp. Trả về product_id, product_name, supplier_name, unit_price; sắp xếp theo product_id.
SELECT p.product_id, p.product_name, s.supplier_name, p.unit_price FROM inventory_demo.products p LEFT JOIN inventory_demo.suppliers s USING (supplier_id) ORDER BY p.product_id;

-- 2. Tính tổng tồn kho của từng sản phẩm trên tất cả kho, bao gồm sản phẩm chưa có bản ghi tồn (tổng 0). Trả về product_id, product_name, total_quantity; sắp xếp theo product_id.
SELECT p.product_id, p.product_name, COALESCE(SUM(s.quantity), 0) AS total_quantity FROM inventory_demo.products p LEFT JOIN inventory_demo.stocks s USING (product_id) GROUP BY p.product_id, p.product_name ORDER BY p.product_id;

-- 3. Tìm sản phẩm có tổng tồn kho thấp hơn ngưỡng nhập thêm. Trả về product_id, product_name, total_quantity, reorder_level; sắp xếp theo product_id.
SELECT p.product_id, p.product_name, COALESCE(SUM(s.quantity), 0) AS total_quantity, p.reorder_level FROM inventory_demo.products p LEFT JOIN inventory_demo.stocks s USING (product_id) GROUP BY p.product_id, p.product_name, p.reorder_level HAVING COALESCE(SUM(s.quantity), 0) < p.reorder_level ORDER BY p.product_id;

-- 4. Tính giá trị hàng tồn từng kho bằng số lượng nhân đơn giá. Bao gồm kho rỗng (giá trị 0). Trả về warehouse_name, stock_value; sắp xếp theo warehouse_name.
SELECT w.warehouse_name, COALESCE(SUM(s.quantity * p.unit_price), 0) AS stock_value FROM inventory_demo.warehouses w LEFT JOIN inventory_demo.stocks s USING (warehouse_id) LEFT JOIN inventory_demo.products p USING (product_id) GROUP BY w.warehouse_id, w.warehouse_name ORDER BY w.warehouse_name;

-- 5. Liệt kê các cặp kho–sản phẩm không có hàng (quantity = 0 hoặc chưa có bản ghi tồn). Trả về warehouse_name, product_id, product_name, quantity; sắp xếp theo warehouse_name rồi product_id.
SELECT w.warehouse_name, p.product_id, p.product_name, COALESCE(s.quantity, 0) AS quantity FROM inventory_demo.warehouses w CROSS JOIN inventory_demo.products p LEFT JOIN inventory_demo.stocks s ON s.warehouse_id = w.warehouse_id AND s.product_id = p.product_id WHERE COALESCE(s.quantity, 0) = 0 ORDER BY w.warehouse_name, p.product_id;

-- 6. Thống kê số sản phẩm và tổng giá trị tồn kho theo nhà cung cấp, bao gồm nhà cung cấp chưa có sản phẩm. Trả về supplier_id, supplier_name, product_count, stock_value; sắp xếp theo supplier_id.
SELECT v.supplier_id, v.supplier_name, COUNT(DISTINCT p.product_id) AS product_count, COALESCE(SUM(s.quantity * p.unit_price), 0) AS stock_value FROM inventory_demo.suppliers v LEFT JOIN inventory_demo.products p USING (supplier_id) LEFT JOIN inventory_demo.stocks s USING (product_id) GROUP BY v.supplier_id, v.supplier_name ORDER BY v.supplier_id;
