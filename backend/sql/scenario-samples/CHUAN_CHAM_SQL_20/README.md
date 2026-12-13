# CHUAN_CHAM_SQL_20

Chủ sở hữu: hung.test. 3 bảng gốc: customers (24 dòng), products (12 dòng), orders (48 dòng).
20 câu, mỗi câu 0,5 điểm, tổng 10 điểm. Dữ liệu không dùng thời gian ngẫu nhiên hay sequence.
Không tự tạo phòng, không thay đổi DB hoặc lịch sử cũ.

| Câu | Lệnh | Cần làm trực tiếp |
|---|---|---|
| 1 | SELECT | Không |
| 2 | SELECT | Không |
| 3 | INSERT | Không |
| 4 | SELECT | 3 |
| 5 | INSERT | 3 |
| 6 | SELECT | 5 |
| 7 | UPDATE | 5 |
| 8 | SELECT | 7 |
| 9 | SELECT | 7 |
| 10 | SELECT | 6, 9 |
| 11 | UPDATE | 7 |
| 12 | SELECT | 8, 11 |
| 13 | DELETE | 11 |
| 14 | SELECT | 13 |
| 15 | CREATE | 13 |
| 16 | ALTER | 15 |
| 17 | UPDATE | 16 |
| 18 | DROP | 17 |
| 19 | ALTER | 18 |
| 20 | SELECT | 14, 19 |

- Câu độc lập: 1, 2, 3. Câu 1 trả 12 dòng, câu 2 trả 24 dòng.
- Hai tiên quyết không liên tiếp: câu 10 cần 6 và 9; câu 12 cần 8 và 11; câu 20 cần 14 và 19.
- Câu 6 và 9 là hai nhánh đọc khác nhau, không phải một chuỗi phụ thuộc tuyến tính.
- Để thử toàn bộ, tạo lượt mới và chạy 1 → 20 theo thứ tự, chạy và lưu từng câu ngay trước câu tiếp theo.
- Chuỗi thay đổi trạng thái: 3 → 5 → 7 → 11 → 13 → 15 → 16 → 17 → 18 → 19.
- Câu 9: subtotal=150000. Câu 12: amount_due=140000. Câu 14: remaining_orders=0.
- Sau câu 20: customers=25 dòng, products=12, orders=48. Vẫn chỉ 3 bảng.
- INSERT/CREATE/ADD COLUMN chỉ chạy thành công lần đầu; kết thúc lượt và tạo lượt mới để chạy lại sạch.
- Chấm SELECT theo toàn bộ dữ liệu, không chỉ 10 dòng hiển thị. Chấm ghi/DDL theo trạng thái DB đã lưu làm đáp án.
- Chỉ dùng tên bảng không cần tiền tố schema. Tên database chữ hoa, tên bảng chữ thường.
