-- Tùy chọn: kiểm tra bộ dữ liệu nguyên bản; không đăng ký DB/câu hỏi lên Supabase.
DO $check$
DECLARE actual jsonb;
BEGIN
    IF (SELECT count(*) FROM restaurant_demo.categories) <> 3 THEN RAISE EXCEPTION 'Sai số dòng bảng categories'; END IF;
    IF (SELECT count(*) FROM restaurant_demo.menu_items) <> 6 THEN RAISE EXCEPTION 'Sai số dòng bảng menu_items'; END IF;
    IF (SELECT count(*) FROM restaurant_demo.orders) <> 5 THEN RAISE EXCEPTION 'Sai số dòng bảng orders'; END IF;
    IF (SELECT count(*) FROM restaurant_demo.order_items) <> 7 THEN RAISE EXCEPTION 'Sai số dòng bảng order_items'; END IF;
    -- 1. Tổng tiền từng đơn, gồm đơn hủy và đơn chưa có món.
    SELECT COALESCE(jsonb_agg(to_jsonb(r)), '[]'::jsonb) INTO actual
    FROM (SELECT o.order_id,o.status,COALESCE(SUM(i.quantity*i.unit_price),0) AS total FROM restaurant_demo.orders o LEFT JOIN restaurant_demo.order_items i USING(order_id) GROUP BY o.order_id,o.status ORDER BY o.order_id) r;
    IF actual IS DISTINCT FROM '[{"order_id": 1, "status": "paid", "total": 120000}, {"order_id": 2, "status": "paid", "total": 100000}, {"order_id": 3, "status": "cancelled", "total": 135000}, {"order_id": 4, "status": "open", "total": 60000}, {"order_id": 5, "status": "paid", "total": 0}]'::jsonb THEN
        RAISE EXCEPTION 'Kết quả truy vấn 1 không đúng: %', actual;
    END IF;
    -- 2. Doanh thu đã thanh toán theo danh mục, gồm danh mục chưa bán.
    SELECT COALESCE(jsonb_agg(to_jsonb(r)), '[]'::jsonb) INTO actual
    FROM (SELECT c.category_name,COALESCE(SUM(i.quantity*i.unit_price) FILTER (WHERE o.status='paid'),0) AS revenue FROM restaurant_demo.categories c LEFT JOIN restaurant_demo.menu_items m USING(category_id) LEFT JOIN restaurant_demo.order_items i USING(item_id) LEFT JOIN restaurant_demo.orders o USING(order_id) GROUP BY c.category_id,c.category_name ORDER BY c.category_id) r;
    IF actual IS DISTINCT FROM '[{"category_name": "Món chính", "revenue": 160000}, {"category_name": "Đồ uống", "revenue": 60000}, {"category_name": "Tráng miệng", "revenue": 0}]'::jsonb THEN
        RAISE EXCEPTION 'Kết quả truy vấn 2 không đúng: %', actual;
    END IF;
    -- 3. Món chưa từng xuất hiện trong đơn đã thanh toán.
    SELECT COALESCE(jsonb_agg(to_jsonb(r)), '[]'::jsonb) INTO actual
    FROM (SELECT m.item_id,m.item_name FROM restaurant_demo.menu_items m WHERE NOT EXISTS (SELECT 1 FROM restaurant_demo.order_items i JOIN restaurant_demo.orders o USING(order_id) WHERE i.item_id=m.item_id AND o.status='paid') ORDER BY m.item_id) r;
    IF actual IS DISTINCT FROM '[{"item_id": 3, "item_name": "Bún chả"}, {"item_id": 6, "item_name": "Bánh flan"}]'::jsonb THEN
        RAISE EXCEPTION 'Kết quả truy vấn 3 không đúng: %', actual;
    END IF;
END;
$check$;
