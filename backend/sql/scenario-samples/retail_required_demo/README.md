# retail_required_demo

Chủ sở hữu: hung.test. 120 khách, 600 đơn hàng, 6 câu (10 điểm).

- Câu 1 độc lập: tạo bảng customer_summary.
- Câu 2 cần câu 1: thêm dữ liệu tổng hợp.
- Câu 3 cần câu 2 (gián tiếp câu 1): cập nhật phân nhóm.
- Câu 4, 5, 6 mỗi câu cần câu 3 (gián tiếp câu 1, 2), không cần các câu tùy chọn khác.

Chọn câu 4 khi tạo đề sẽ cảnh báo thiếu câu 1, 2, 3 và cho bổ sung. Có thể chỉ chọn câu 1. Không tự động ép câu vào mọi đề.

Câu 4 trả 120 dòng, giao diện hiển thị 10 dòng đầu, chấm toàn bộ. Chạy theo thứ tự trong sandbox; database mẫu gốc chỉ có customers và sales.

prerequisiteOrders trong fixture được ánh xạ sang ID thật khi nạp mẫu; không dùng số thứ tự làm khóa quan hệ. Không tự tạo phòng.
