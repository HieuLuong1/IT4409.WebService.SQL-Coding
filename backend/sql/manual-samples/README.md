# 5 bộ database để giáo viên tạo thủ công

Dùng PostgreSQL 17 và dữ liệu giả lập, không chứa mật khẩu/thông tin kết nối. Các bộ này nằm riêng, **không được nạp bởi seed-samples**. Không tự đăng ký DB/câu hỏi trên Supabase.

| Tên DB đề xuất | Chủ đề | Bảng | Tổng dòng dữ liệu ban đầu |
|---|---|---|---:|
| `university_demo` | Sinh viên và đăng ký học | departments, students, courses, enrollments | 18 |
| `hotel_demo` | Khách sạn và đặt phòng | room_types, rooms, guests, bookings | 17 |
| `restaurant_demo` | Nhà hàng và đơn món ăn | categories, menu_items, orders, order_items | 21 |
| `inventory_demo` | Tồn kho và nhà cung cấp | suppliers, products, warehouses, stocks | 18 |
| `cinema_demo` | Rạp phim và bán vé | movies, auditoriums, screenings, tickets | 17 |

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
- `.queries.sql`: 3 câu SELECT độc lập, có chú thích tiếng Việt. Không tạo câu hỏi trong ngân hàng.
- `.verify.sql`: tùy chọn, kiểm tra số dòng và kết quả của 3 câu SELECT. Nạp qua tab Chạy SQL trên bộ dữ liệu nguyên bản; thành công không phát sinh lỗi, thất bại báo rõ kiểm tra nào sai. Chạy sau khi tự sửa dữ liệu có thể báo lỗi vì bộ kiểm tra dựa trên dữ liệu ban đầu.

Không nạp DDL/seed vào Supabase chung. Chỉ dùng chúng trong ô tạo DB hoặc PostgreSQL thực hành Docker. Không chạy lại seed trên DB đã có dữ liệu để tránh trùng khóa; tạo DB tên khác nếu muốn làm lại.

## Những trường hợp có thể thử

- Sinh viên chưa có khoa, môn chưa có sinh viên, điểm chưa nhập.
- Phòng khách sạn chưa được đặt, đặt phòng bị hủy, lọc phòng trống tại ngày cố định 16/11/2026.
- Đơn món ăn rỗng, chưa thanh toán hoặc bị hủy; doanh thu chỉ lấy đơn đã thanh toán.
- Kho rỗng, tồn bằng 0, sản phẩm dưới ngưỡng nhập thêm.
- Suất chiếu chưa bán vé, vé mới đặt chỗ, vé đã hủy; cùng ghế có thể bán lại sau khi vé cũ bị hủy.

Các mẫu chỉ mô phỏng dữ liệu SQL để luyện tập, không phải mô hình nghiệp vụ hoàn chỉnh cho từng lĩnh vực. Tiền tệ là VND; ngày giờ là giá trị cố định để kết quả thử không thay đổi theo ngày hiện tại.
