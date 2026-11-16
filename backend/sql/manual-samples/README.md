# 5 bộ database để giáo viên tạo thủ công

Dùng PostgreSQL 17 và dữ liệu giả lập, không chứa mật khẩu/thông tin kết nối. Các bộ này nằm riêng, **không được nạp bởi seed-samples**. Không tự đăng ký DB/câu hỏi trên Supabase.

| Tên DB đề xuất | Chủ đề | Bảng | Tổng dòng dữ liệu ban đầu |
|---|---|---|---:|
| `university_demo` | Sinh viên và đăng ký học | departments, students, courses, enrollments | 18 |
| `hotel_demo` | Khách sạn và đặt phòng | room_types, rooms, guests, bookings | 17 |
| `restaurant_demo` | Nhà hàng và đơn món ăn | categories, menu_items, orders, order_items | 21 |
| `inventory_demo` | Tồn kho và nhà cung cấp | suppliers, products, warehouses, stocks | 18 |
| `cinema_demo` | Rạp phim và bán vé | movies, auditoriums, screenings, tickets | 17 |

## Bộ demo gồm 5 phòng và 30 câu hỏi

Mỗi file `.queries.sql` có 6 câu SELECT theo thứ tự cố định. File [demo-rooms.sql](../demo-rooms.sql) đăng ký DB, câu hỏi, đáp án và các phòng sau trên database quản lý:

| Mã phòng | Loại | Database | Số câu |
|---|---|---|---:|
| `EXAM-UNIVERSITY-01` | Thi, 60 phút | `university_demo` | 6 |
| `EXAM-CINEMA-01` | Thi, 60 phút | `cinema_demo` | 6 |
| `LAB-HOTEL-01` | Luyện tập | `hotel_demo` | 6 |
| `LAB-RESTAURANT-01` | Luyện tập | `restaurant_demo` | 6 |
| `LAB-INVENTORY-01` | Luyện tập | `inventory_demo` | 6 |

Tất cả câu hỏi được mở, mỗi bộ có tổng 10 điểm. File đăng ký không tạo sinh viên tham gia, lượt làm hoặc bài nộp; không thay đổi schema, không xóa dữ liệu đang có và bỏ qua tên DB, mã phòng, thứ tự câu đã tồn tại. Hai phòng thi được cấu hình lịch từ lúc đăng ký đến 30 ngày sau.

Khi thành viên khác dùng chung Supabase nhưng chạy Docker riêng, cần chuẩn bị DB vật lý trên máy đó. Ví dụ từ thư mục `backend`, với DB **chưa tồn tại**:

```bash
uv run python -m app.sandbox.manage create-template hotel_demo --local \
  --ddl sql/manual-samples/hotel_demo/hotel_demo.ddl.sql \
  --seed sql/manual-samples/hotel_demo/hotel_demo.seed.sql
```

Thay `hotel_demo` bằng tên của các bộ còn thiếu. Lệnh từ chối ghi đè DB đã tồn tại; không cần nạp lại `demo-rooms.sql` khi Supabase chung đã có bộ phòng này. Các bản ghi sinh viên và điểm số trong DB `university_demo` chỉ là dữ liệu truy vấn giả lập, không phải người tham gia hoặc kết quả thi của hệ thống.

## Cấu trúc thư mục

Mỗi database có một folder riêng:

```text
manual-samples/
├── university_demo/
├── hotel_demo/
├── restaurant_demo/
├── inventory_demo/
└── cinema_demo/
```

Trong từng folder có 4 file: `<tên>.ddl.sql`, `<tên>.seed.sql`, `<tên>.queries.sql`, `<tên>.verify.sql`. Ví dụ, cấu trúc thư viện khách sạn nằm ở `hotel_demo/hotel_demo.ddl.sql`.

## Tạo trên giao diện

1. Đăng nhập giảng viên → **DB & Câu hỏi → Database → Tạo database**.
2. Điền tên DB theo bảng trên và ghi chú tùy ý.
3. Mở folder của DB muốn thử. Ở **SQL tạo bảng (DDL)**, chọn **Nhập .sql cấu trúc** và tải `<tên>.ddl.sql`.
4. Ở **Dữ liệu mẫu (SQL)**, chọn **Nhập .sql dữ liệu** và tải `<tên>.seed.sql`.
5. Bấm **Kiểm tra SQL đầu vào**: chạy trên DB tạm rồi tự dọn; thành công sẽ hiện 4 bảng.
6. Bấm **Tạo database**: lúc này mới lưu DB thật trên Docker và metadata trên Supabase.
7. Mở DB vừa tạo → **Xem & chạy SQL → Bảng & dữ liệu** để xem cấu trúc, khóa và dữ liệu từng bảng. Tab **Dung lượng** hiển thị dung lượng thật.
8. Sang **Chạy SQL**, copy từng câu SELECT trong `<tên>.queries.sql` để thử. Nếu chạy cả file nhiều SELECT một lần, runner chỉ hiển thị kết quả câu cuối.

Nếu tên DB đã tồn tại, chọn tên mới, ví dụ `hotel_demo_02`. Schema bên trong vẫn là `hotel_demo`, nên câu SQL vẫn viết `hotel_demo.rooms`. Tên DB vật lý và tên schema không bắt buộc giống nhau. **Không thêm CREATE DATABASE vào ô DDL**, vì backend đã tạo DB trước khi nạp SQL.

Ví dụ kiểm tra đúng schema:

```sql
SELECT * FROM university_demo.students;
SELECT * FROM hotel_demo.rooms;
SELECT * FROM restaurant_demo.menu_items;
SELECT * FROM inventory_demo.products;
SELECT * FROM cinema_demo.movies;
```

## Các file trong mỗi bộ

- `.ddl.sql`: tạo schema, 4 bảng, khóa chính/ngoại, ràng buộc và index cần thiết.
- `.seed.sql`: nạp dữ liệu một lần; đồng bộ identity để INSERT mới không đụng ID mẫu.
- `.queries.sql`: 6 câu SELECT độc lập, có chú thích tiếng Việt. Không tạo câu hỏi trong ngân hàng.
- `.verify.sql`: tùy chọn, kiểm tra số dòng và các truy vấn gốc. Nạp qua tab Chạy SQL trên bộ dữ liệu nguyên bản; thành công không phát sinh lỗi, thất bại báo rõ kiểm tra nào sai. Chạy sau khi tự sửa dữ liệu có thể báo lỗi vì bộ kiểm tra dựa trên dữ liệu ban đầu.

Không nạp DDL/seed vào Supabase chung. Chỉ dùng chúng trong ô tạo DB hoặc PostgreSQL thực hành Docker. Không chạy lại seed trên DB đã có dữ liệu để tránh trùng khóa; tạo DB tên khác nếu muốn làm lại.

## Những trường hợp có thể thử

- Sinh viên chưa có khoa, môn chưa có sinh viên, điểm chưa nhập.
- Phòng khách sạn chưa được đặt, đặt phòng bị hủy, lọc phòng trống tại ngày cố định 16/11/2026.
- Đơn món ăn rỗng, chưa thanh toán hoặc bị hủy; doanh thu chỉ lấy đơn đã thanh toán.
- Kho rỗng, tồn bằng 0, sản phẩm dưới ngưỡng nhập thêm.
- Suất chiếu chưa bán vé, vé mới đặt chỗ, vé đã hủy; cùng ghế có thể bán lại sau khi vé cũ bị hủy.

Các mẫu chỉ mô phỏng dữ liệu SQL để luyện tập, không phải mô hình nghiệp vụ hoàn chỉnh cho từng lĩnh vực. Tiền tệ là VND; ngày giờ là giá trị cố định để kết quả thử không thay đổi theo ngày hiện tại.
