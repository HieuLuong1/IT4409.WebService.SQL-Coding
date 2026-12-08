-- Câu 1: Liệt kê 1.800 kiện: shipment_id, client_name, hub_name, courier_name, fee, status; sắp xếp shipment_id.
SELECT s.shipment_id,c.client_name,h.hub_name,r.courier_name,s.fee,s.status FROM shipments s JOIN clients c USING(client_id) JOIN hubs h USING(hub_id) JOIN couriers r USING(courier_id) ORDER BY s.shipment_id;

-- Câu 2: Thống kê tất cả trạm, kể cả trạm chưa có kiện: hub_id, shipment_count, total_fee; sắp xếp hub_id.
SELECT h.hub_id,count(s.shipment_id) AS shipment_count,coalesce(sum(s.fee),0) AS total_fee FROM hubs h LEFT JOIN shipments s USING(hub_id) GROUP BY h.hub_id ORDER BY h.hub_id;

-- Câu 3: Bắt đầu cụm phụ thuộc câu 3 → 4 → 5 → 6 → 7. Đổi status thành delayed cho kiện có shipment_id chia hết cho 10. RETURNING shipment_id, status.
UPDATE shipments SET status='delayed' WHERE shipment_id%10=0 RETURNING shipment_id,status;

-- Câu 4: Phụ thuộc câu 3. Liệt kê shipment_id, status của các kiện delayed; sắp xếp shipment_id.
SELECT shipment_id,status FROM shipments WHERE status='delayed' ORDER BY shipment_id;

-- Câu 5: Phụ thuộc câu 3. Xóa mọi tracking_events của kiện delayed. RETURNING tracking_id, shipment_id. Lưu kết quả lần chạy thành công đầu tiên trước khi sang câu sau.
DELETE FROM tracking_events WHERE shipment_id IN(SELECT shipment_id FROM shipments WHERE status='delayed') RETURNING tracking_id,shipment_id;

-- Câu 6: Phụ thuộc câu 3 và 5. Tạo view shipment_summary gồm shipment_id, status, tracking_count, bao gồm kiện không còn lịch sử. GROUP BY shipment_id, status; không thêm ORDER BY vào định nghĩa view.
CREATE VIEW shipment_summary AS SELECT s.shipment_id,s.status,count(t.tracking_id) AS tracking_count FROM shipments s LEFT JOIN tracking_events t USING(shipment_id) GROUP BY s.shipment_id,s.status;

-- Câu 7: Phụ thuộc câu 6. Trả về shipment_id, status, tracking_count từ shipment_summary; sắp xếp shipment_id. Kết quả có 1.800 dòng.
SELECT shipment_id,status,tracking_count FROM shipment_summary ORDER BY shipment_id;
