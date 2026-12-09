# cafe_dependencies_demo

Chủ đề: đơn hàng quán cà phê. Chủ sở hữu: hung.test.

4 bảng gốc: customers (12 dòng), products (8 dòng), orders (40 dòng), order_items (80 dòng). 12 câu, tổng 10 điểm. Các thao tác ghi không tạo thêm bảng.

| Câu | Câu tiên quyết trực tiếp |
|---|---|
| 1 | Không |
| 2 | Không |
| 3 | Không |
| 4 | Không |
| 5 | 4 |
| 6 | 4, 5 |
| 7 | 6 |
| 8 | 6 |
| 9 | 8 |
| 10 | 6, 9 |
| 11 | Không |
| 12 | 4, 10 |

- Chọn riêng câu 1, 2, 3 hoặc 11 để thử câu truy vấn độc lập; câu 4 là INSERT độc lập.
- Chọn câu 5 để thử thêm một tiên quyết; câu 6 để thử hai tiên quyết trực tiếp.
- Chọn câu 10 hoặc 12 để thử chuỗi nhiều cấp và nhiều quan hệ. Một số tiên quyết trực tiếp đồng thời nằm trong chuỗi bắc cầu; đây là quan hệ khai báo có chủ đích.
- Bỏ câu 4, 5 hoặc 6 trong đề có câu phụ thuộc để thử popup bỏ nhóm.
- Chuỗi ghi 4 → 5 → 6 → 8 → 9 đi theo cùng một trạng thái tích lũy; câu 7,10,12 là truy vấn trên các ngữ cảnh tương ứng.
- Khi chạy toàn bộ: subtotal của đơn 9001 là 80000, discount_amount là 10000, amount_due là 70000.
- SQL dùng tên bảng không cần tiền tố schema. Câu trả nhiều dòng chỉ hiển thị 10 dòng đầu, chấm toàn bộ kết quả.

prerequisiteOrders chỉ dùng trong fixture để ánh xạ sang ID thật lúc tạo. Không tự tạo phòng, không thay đổi database hoặc lịch sử cũ.
