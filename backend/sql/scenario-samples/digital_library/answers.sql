-- Câu 1: Liệt kê 1.200 sách: book_id, title, author_name, publisher_name, category_name, price; sắp xếp book_id.
SELECT b.book_id,b.title,a.author_name,p.publisher_name,c.category_name,b.price FROM books b JOIN authors a USING(author_id) JOIN publishers p USING(publisher_id) JOIN categories c USING(category_id) ORDER BY b.book_id;

-- Câu 2: Thống kê mọi thể loại, kể cả thể loại không có sách: category_id, book_count, average_price làm tròn 2 chữ số (không có sách là 0); sắp xếp category_id.
SELECT c.category_id,count(b.book_id) AS book_count,coalesce(round(avg(b.price),2),0) AS average_price FROM categories c LEFT JOIN books b USING(category_id) GROUP BY c.category_id ORDER BY c.category_id;

-- Câu 3: Bắt đầu cụm phụ thuộc câu 3 → 4 → 5 → 6 → 7 → 8 → 9. Tạo bảng member_reports với member_id integer PRIMARY KEY, borrowed_count bigint NOT NULL, overdue_count bigint NOT NULL. Không thêm cột/ràng buộc khác.
CREATE TABLE member_reports(member_id integer PRIMARY KEY,borrowed_count bigint NOT NULL,overdue_count bigint NOT NULL);

-- Câu 4: Phụ thuộc câu 3. Ghi báo cáo tất cả độc giả vào member_reports. borrowed_count là số chi tiết mượn; overdue_count là số chi tiết chưa trả và due_on trước ngày cố định 01/12/2026. Bao gồm độc giả chưa mượn (0,0). Chỉ INSERT thành công một lần.
INSERT INTO member_reports SELECT m.member_id,count(i.book_id),count(i.book_id) FILTER(WHERE i.returned_on IS NULL AND l.due_on<DATE '2026-12-01') FROM members m LEFT JOIN loans l USING(member_id) LEFT JOIN loan_items i USING(loan_id) GROUP BY m.member_id;

-- Câu 5: Phụ thuộc câu 3 và 4. Thêm cột flagged boolean NOT NULL DEFAULT false vào member_reports.
ALTER TABLE member_reports ADD COLUMN flagged boolean NOT NULL DEFAULT false;

-- Câu 6: Phụ thuộc câu 5. Đặt flagged=true cho báo cáo có overdue_count>0. RETURNING member_id, flagged.
UPDATE member_reports SET flagged=true WHERE overdue_count>0 RETURNING member_id,flagged;

-- Câu 7: Phụ thuộc câu 4, 5 và 6. Xóa báo cáo của độc giả có borrowed_count=0. Không sửa dữ liệu bảng khác.
DELETE FROM member_reports WHERE borrowed_count=0;

-- Câu 8: Phụ thuộc câu 7. Tạo index tên reports_overdue trên cột overdue_count của member_reports (btree mặc định).
CREATE INDEX reports_overdue ON member_reports(overdue_count);

-- Câu 9: Phụ thuộc câu 8. Liệt kê member_id, member_name, borrowed_count, overdue_count, flagged từ báo cáo sau xử lý; sắp xếp member_id.
SELECT r.member_id,m.member_name,r.borrowed_count,r.overdue_count,r.flagged FROM member_reports r JOIN members m USING(member_id) ORDER BY r.member_id;
