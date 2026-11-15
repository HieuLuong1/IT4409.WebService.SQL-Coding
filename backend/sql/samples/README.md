# DB mẫu cho PostgreSQL Docker local

Các file SQL là nguồn dữ liệu mẫu được lưu cùng code, không phải dữ liệu thật từ Supabase. Không chạy chúng lên Supabase. Dùng cho máy của từng thành viên trong lúc phát triển; khi deploy chính thức, cả nhóm chuyển backend sang PostgreSQL server chung.

Từ thư mục gốc, sau khi cấu hình các file .env theo nhóm:

```bash
docker compose up -d sandbox-db
cd backend
uv sync
uv run python -m app.sandbox.manage seed-samples
uv run fastapi dev app/main.py
```

CLI chờ bạn khởi động PostgreSQL trước khi chạy; nếu DB chưa sẵn sàng thì thử lại sau. Backend cần trỏ PostgreSQL thực hành tới localhost, cổng mặc định 5434. Giữ mật khẩu quản trị trong .env gốc hoặc `SANDBOX_ADMIN_PASSWORD` của backend khớp với container. Không chép đè .env hiện tại.

Lệnh khởi tạo tạo role theo cơ chế backend để có thể clone và chạy sandbox. Chạy lại sẽ bỏ qua DB đã tồn tại, không xóa/reset dữ liệu. Không tự thêm câu hỏi, sửa phòng, hay nạp lại setup.sql/mockdata.sql trên Supabase. CLI từ chối chạy seed ở môi trường production hoặc host PostgreSQL ngoài local.

| DB vật lý | Schema | Bảng |
|---|---|---|
| `ecommerce_exam` | `ecommerce_exam` | customers, categories, products, orders, order_items |
| `hr_management` | `hr_management` | departments, employees, salaries |

Fixture tương thích ba SQL đáp án trong `backend/sql/mockdata.sql`: khách hàng Hà Nội là 101/105; doanh thu 2025 của Laptop & Linh kiện là 250 triệu với 142 đơn, Điện thoại là 180 triệu với 98 đơn; nhân viên chưa có phòng ban là 501. Dữ liệu có trường hợp lọc năm, danh mục doanh thu thấp và phòng ban chưa có nhân viên.

Mở **DB & Câu hỏi → Database → Xem & chạy SQL**, chọn `ecommerce_exam` hoặc `hr_management`, bấm **Xem bảng và cột**. Chạy thử:

```sql
SELECT * FROM ecommerce_exam.customers ORDER BY customer_id;
SELECT * FROM hr_management.employees ORDER BY emp_id;
```

Backend đang trỏ tới Docker máy nào thì chỉ thấy DB vật lý máy đó. Câu hỏi chưa xác định DB qua quan hệ có sẵn trên Supabase vẫn không chạy được từ cửa sổ câu hỏi; seed chỉ chuẩn bị dữ liệu Docker, không tự gán quan hệ trên Supabase.

Muốn thử lại từ đầu mà giữ DB cũ, dùng tên DB mới và CLI `create-template` với các file DDL/seed tương ứng; schema bên trong vẫn giữ tên như SQL câu hỏi. DB đã bị sửa nhưng trùng tên sẽ không được tự sửa bởi `seed-samples`.

## Bộ mẫu mới: library_demo

Bộ mẫu gồm các file SQL PostgreSQL 17, không chứa mật khẩu hay connection string:

| File | Nội dung / nơi dùng |
|---|---|
| `library_demo.ddl.sql` | Cấu trúc schema, bảng, khóa và index — Docker |
| `library_demo.seed.sql` | Dữ liệu mẫu — Docker |
| `library_demo.verify.sql` | Kiểm chứng kết quả của 5 câu SQL — Docker |
| `library_demo.questions.sql` | Tên/ghi chú DB và 5 câu hỏi, đáp án, điểm — CSDL quản lý test |

Trên Supabase chung đã có DB ID 3 và câu hỏi ID 4–8. Không cần nạp lại file questions.sql. File đó chỉ phục vụ khi dựng CSDL quản lý test khác có cùng schema; nó không tạo/sửa schema và không ghi đè câu hỏi đã có. Không đưa file questions.sql vào Docker thực hành.

Nạp riêng bộ này (chạy trong backend):

```bash
uv run python -m app.sandbox.manage load-sample library_demo
```

Hoặc chạy `seed-samples` để chuẩn bị cả ba bộ. Loader dùng hai file `.ddl.sql` và `.seed.sql`, tạo role theo cơ chế backend rồi nạp DB vật lý trên Docker local. Giữ nguyên DB đã tồn tại, không tự chạy questions.sql và không ghi Supabase.

Có thể dùng `create-template` với đường dẫn SQL cụ thể:

```bash
uv run python -m app.sandbox.manage create-template library_demo \
  --ddl sql/samples/library_demo.ddl.sql \
  --seed sql/samples/library_demo.seed.sql
```

Lệnh `create-template` từ chối nếu tên DB đã tồn tại. Không tự xóa/reset DB để nạp lại.

Các bảng: authors (4 tác giả), books (6 sách), members (5 thành viên), loans (8 lượt mượn). Dữ liệu là giả lập phục vụ test. Tên tác giả sách học SQL chỉ phục vụ fixture, không phải thông tin thư mục sách thực tế.

Năm câu hỏi độc lập, mỗi câu 2 điểm:

1. Lọc sách xuất bản từ 2020 và sắp xếp.
2. JOIN sách với tác giả.
3. LEFT JOIN/GROUP BY đếm lượt chưa trả, gồm người có 0 lượt.
4. Tìm lượt quá hạn tại ngày cố định 01/11/2026, không phụ thuộc ngày chạy test.
5. GROUP BY/HAVING tìm sách được mượn ít nhất hai lượt.

Ví dụ kiểm tra: `SELECT * FROM library_demo.books ORDER BY book_id;` trong Xem & chạy SQL. Bảng, cột và dữ liệu ở Docker; trên Supabase chỉ có metadata và các câu hỏi. Phần phòng vẫn cần đồng bộ riêng với schema mới không có sql_questions.room_id; bộ mẫu này không tự gán DB cho phòng.
