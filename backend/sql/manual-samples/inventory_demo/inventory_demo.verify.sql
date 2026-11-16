-- Tùy chọn: kiểm tra bộ dữ liệu nguyên bản; không đăng ký DB/câu hỏi lên Supabase.
DO $check$
DECLARE actual jsonb;
BEGIN
    IF (SELECT count(*) FROM inventory_demo.suppliers) <> 3 THEN RAISE EXCEPTION 'Sai số dòng bảng suppliers'; END IF;
    IF (SELECT count(*) FROM inventory_demo.products) <> 5 THEN RAISE EXCEPTION 'Sai số dòng bảng products'; END IF;
    IF (SELECT count(*) FROM inventory_demo.warehouses) <> 3 THEN RAISE EXCEPTION 'Sai số dòng bảng warehouses'; END IF;
    IF (SELECT count(*) FROM inventory_demo.stocks) <> 7 THEN RAISE EXCEPTION 'Sai số dòng bảng stocks'; END IF;
    -- 1. Tổng tồn kho mỗi sản phẩm trên tất cả kho.
    SELECT COALESCE(jsonb_agg(to_jsonb(r)), '[]'::jsonb) INTO actual
    FROM (SELECT p.product_id,p.product_name,COALESCE(SUM(s.quantity),0) AS total_quantity FROM inventory_demo.products p LEFT JOIN inventory_demo.stocks s USING(product_id) GROUP BY p.product_id,p.product_name ORDER BY p.product_id) r;
    IF actual IS DISTINCT FROM '[{"product_id": 1, "product_name": "Bàn phím", "total_quantity": 20}, {"product_id": 2, "product_name": "Chuột", "total_quantity": 25}, {"product_id": 3, "product_name": "Màn hình", "total_quantity": 2}, {"product_id": 4, "product_name": "Hub USB", "total_quantity": 5}, {"product_id": 5, "product_name": "Loa", "total_quantity": 3}]'::jsonb THEN
        RAISE EXCEPTION 'Kết quả truy vấn 1 không đúng: %', actual;
    END IF;
    -- 2. Sản phẩm có tổng tồn thấp hơn ngưỡng nhập thêm.
    SELECT COALESCE(jsonb_agg(to_jsonb(r)), '[]'::jsonb) INTO actual
    FROM (SELECT p.product_id,p.product_name,COALESCE(SUM(s.quantity),0) AS total_quantity,p.reorder_level FROM inventory_demo.products p LEFT JOIN inventory_demo.stocks s USING(product_id) GROUP BY p.product_id,p.product_name,p.reorder_level HAVING COALESCE(SUM(s.quantity),0)<p.reorder_level ORDER BY p.product_id) r;
    IF actual IS DISTINCT FROM '[{"product_id": 3, "product_name": "Màn hình", "total_quantity": 2, "reorder_level": 5}, {"product_id": 4, "product_name": "Hub USB", "total_quantity": 5, "reorder_level": 8}, {"product_id": 5, "product_name": "Loa", "total_quantity": 3, "reorder_level": 4}]'::jsonb THEN
        RAISE EXCEPTION 'Kết quả truy vấn 2 không đúng: %', actual;
    END IF;
    -- 3. Giá trị hàng trong từng kho, gồm kho rỗng.
    SELECT COALESCE(jsonb_agg(to_jsonb(r)), '[]'::jsonb) INTO actual
    FROM (SELECT w.warehouse_name,COALESCE(SUM(s.quantity*p.unit_price),0) AS stock_value FROM inventory_demo.warehouses w LEFT JOIN inventory_demo.stocks s USING(warehouse_id) LEFT JOIN inventory_demo.products p USING(product_id) GROUP BY w.warehouse_id,w.warehouse_name ORDER BY w.warehouse_id) r;
    IF actual IS DISTINCT FROM '[{"warehouse_name": "Kho Hà Nội", "stock_value": 16250000}, {"warehouse_name": "Kho Đà Nẵng", "stock_value": 9100000}, {"warehouse_name": "Kho TP. Hồ Chí Minh", "stock_value": 0}]'::jsonb THEN
        RAISE EXCEPTION 'Kết quả truy vấn 3 không đúng: %', actual;
    END IF;
END;
$check$;
