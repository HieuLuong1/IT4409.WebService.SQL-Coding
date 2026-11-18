# Số đo dung lượng PostgreSQL Docker local

Đo ngày 16/11/2026 trên Docker local, PostgreSQL 17. Bảng entries có id int PRIMARY KEY và body text 128 ký tự; thêm một B-tree index trên body. Đây là dữ liệu tổng hợp để đo, không phải dữ liệu sinh viên.

| Số dòng | DB sau thêm index | 1 sandbox | 5 sandbox (tổng) | Thời gian clone 5 DB |
|---|---:|---:|---:|---:|
| 1,000 | 7.78 MiB | 7.78 MiB | 38.89 MiB | 285.41 ms |
| 10,000 | 10.90 MiB | 10.90 MiB | 54.48 MiB | 177.78 ms |
| 100,000 | 41.89 MiB | 41.89 MiB | 209.44 MiB | 796.0 ms |

DB rỗng trong lần đo khoảng 7.34 MiB do catalog nền. Tất cả sandbox/DB đo thử đã được dọn.

Với mẫu 100.000 dòng này, DB gốc + 5 bản sao chiếm khoảng 251.33 MiB theo tổng pg_database_size, chưa tính WAL, log, image Docker và backup. Không dùng con số này làm dự báo cho mọi đề: kiểu dữ liệu, index, kích thước chuỗi và thay đổi khi sinh viên làm bài sẽ khác.

Các clone được tạo lần lượt, không phải kiểm thử nhiều sinh viên chạy truy vấn đồng thời. elapsed_ms bao gồm thao tác và phần đọc số đo; không phải cam kết tốc độ trên server khác. RAM và CPU không được suy ra từ bảng dung lượng này.

Số liệu gốc: [CSV](postgresql-storage-local.csv). Chạy lại theo [hướng dẫn](../teacher-databases.md).

Cách lưu: PostgreSQL ghi vào named volume; restart container vẫn giữ dữ liệu, nhưng volume không thay thế backup ngoài server.
