# Bộ dữ liệu kiểm thử SQL

Ba bộ dùng PostgreSQL, dữ liệu giả lập, ngày cố định và schema `public`; sinh viên không cần tiền tố schema.

| Database | Bảng ban đầu | Câu / tổng điểm | Phòng |
|---|---:|---:|---|
| `event_tickets` | 3 | 5 / 10 | `EXAM-EVENT-01`, thi 60 phút |
| `parcel_delivery` | 5 | 7 / 10 | `LAB-PARCEL-01`, luyện tập |
| `digital_library` | 7 | 9 / 10 | `EXAM-LIBRARY-01`, thi 90 phút; `LAB-LIBRARY-01`, luyện tập |

Đã đăng ký ba DB và bốn phòng trong môi trường phát triển ngày 07/12/2026. Theo lựa chọn người dùng, DB/phòng/lượt làm/bài nộp cũ giữ nguyên. Phòng mới công khai và mở sẵn; hai phòng thi có lịch đến 30 ngày sau lúc đăng ký. Phòng luyện tập không có lịch/thời lượng thi. Cấu trúc CSDL quản lý của nhóm không thay đổi.

Mỗi thư mục có `schema.sql`, `seed.sql`, `questions.json` và `answers.sql`. Trong môi trường mới, tạo DB bằng DDL/seed tương ứng, thêm câu hỏi theo `questions.json`, chạy SQL đáp án trước khi lưu để ghi nhận kết quả chuẩn. Không nạp DDL/seed vào CSDL quản lý. Không nhập kết quả làm đáp án bằng tay.

## Phụ thuộc câu hỏi

- Bán vé: câu 1–2 SELECT; câu 3 tạo `ticket_audit`; câu 4 ghi 600 vé đã thanh toán; câu 5 giảm giá dựa trên giá gốc và trả 600 dòng.
- Vận chuyển: câu 1–2 SELECT; câu 3 đổi 180 kiện sang delayed; câu 4 đọc các kiện đó; câu 5 xóa 360 mốc lịch sử; câu 6 tạo `shipment_summary`; câu 7 đọc view (1.800 dòng).
- Thư viện: câu 1–2 SELECT; câu 3 tạo `member_reports`; câu 4 ghi báo cáo 80 độc giả; câu 5 ALTER thêm cờ; câu 6 UPDATE cờ; câu 7 xóa 10 độc giả chưa mượn; câu 8 tạo index; câu 9 đọc 70 báo cáo còn lại.

Đề ghi rõ phụ thuộc. Hệ thống cho chọn câu bất kỳ: để làm đúng cả bộ, chạy theo thứ tự và lưu từng câu ngay sau khi chạy. Không chạy cả `answers.sql` trong ô của một câu: runner chỉ trả bảng kết quả lệnh cuối.

CREATE/ALTER/INSERT/DELETE chạy lại trên sandbox đã thay đổi có thể lỗi hoặc cho kết quả khác. DELETE RETURNING lần hai trả 0 dòng. Phòng luyện tập có thể bắt đầu lượt mới để lấy lại dữ liệu ban đầu. UPDATE giá vé dùng giá gốc để tránh giảm lũy kế.

## Test trực tiếp

1. Chạy đáp án tuần tự, lưu từng câu, nộp toàn bộ: đạt 10/10. Thống kê thi tính lượt đã kết thúc; luyện tập thống kê từng lượt riêng.
2. Câu 1 mỗi bộ trả 1.200/1.800/1.200 dòng. Chỉ hiển thị 10 dòng đầu kèm tổng số dòng; tự chấm đối chiếu toàn bộ kết quả.
3. Sửa/bỏ dòng ngoài 10 dòng đầu: phải chấm sai. Đảo thứ tự dòng không mất điểm; số dòng trùng lặp vẫn được tính.
4. Chạy câu phụ thuộc trước câu tạo bảng: lỗi SQL; lưu/nộp lỗi được 0 điểm.
5. DDL/DML đúng và sai: đối chiếu cấu trúc/dữ liệu thật. SELECT giả kết quả UPDATE RETURNING không được coi là đã UPDATE.
6. Bỏ trống câu rồi nộp: câu đó 0 điểm; câu phụ thuộc có thể bị ảnh hưởng.
7. Luyện tập lượt mới: sandbox sạch, không mang bảng/view đã tạo từ lượt trước.
8. Hai phòng thư viện dùng chung ngân hàng nhưng sandbox từng lượt độc lập. Phòng thi đóng băng đề khi có lượt đầu tiên.
9. Sau khi sinh viên chạy CREATE/INSERT/UPDATE/DELETE, DB mẫu vẫn giữ số bảng và dữ liệu ban đầu.

Giới hạn kết quả: 100.000 dòng hoặc 32 MB; vượt giới hạn báo lỗi, không chấm từ 10 dòng xem trước. Giới hạn thời gian và snapshot của sandbox vẫn áp dụng.
