-- Câu 1: Liệt kê toàn bộ vé cùng tên sự kiện và địa điểm. Trả về ticket_id, event_name, venue_name, price, status; sắp xếp ticket_id. Kết quả có 1.200 dòng.
SELECT t.ticket_id,e.event_name,v.venue_name,t.price,t.status FROM tickets t JOIN events e USING(event_id) JOIN venues v USING(venue_id) ORDER BY t.ticket_id;

-- Câu 2: Thống kê từng sự kiện: event_id, ticket_count, paid_revenue (chỉ vé paid). Sắp xếp event_id.
SELECT e.event_id,count(t.ticket_id) AS ticket_count,coalesce(sum(t.price) FILTER(WHERE t.status='paid'),0) AS paid_revenue FROM events e LEFT JOIN tickets t USING(event_id) GROUP BY e.event_id ORDER BY e.event_id;

-- Câu 3: Bắt đầu cụm phụ thuộc câu 3 → 4 → 5. Tạo bảng ticket_audit với ticket_id integer PRIMARY KEY và original_price numeric(12,2) NOT NULL. Không thêm cột/ràng buộc khác.
CREATE TABLE ticket_audit(ticket_id integer PRIMARY KEY,original_price numeric(12,2) NOT NULL);

-- Câu 4: Phụ thuộc câu 3. Ghi ticket_id và price hiện tại của tất cả vé paid vào ticket_audit. Chỉ chạy lệnh INSERT thành công một lần.
INSERT INTO ticket_audit(ticket_id,original_price) SELECT ticket_id,price FROM tickets WHERE status='paid';

-- Câu 5: Phụ thuộc câu 3 và 4. Giảm đúng 10 cho price của các vé có trong ticket_audit, dựa trên original_price đã lưu (không giảm lũy kế). RETURNING ticket_id, price.
UPDATE tickets t SET price=a.original_price-10 FROM ticket_audit a WHERE a.ticket_id=t.ticket_id RETURNING t.ticket_id,t.price;
