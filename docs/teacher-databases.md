# Quản lý database thực hành dành cho giáo viên

Phạm vi: tạo DB, tạo bảng/nạp dữ liệu, khám phá cấu trúc, xem dữ liệu phân trang và đo dung lượng trên PostgreSQL Docker. Không thay schema Supabase, không thay quy tắc thi/chấm điểm, không bổ sung SQL Question trong đợt này.

## Chạy và demo

1. Bật PostgreSQL local: `docker compose up -d sandbox-db`.
2. Backend: `cd backend && uv sync`, sau đó `uv run fastapi dev app/main.py`.
3. Frontend: `cd frontend && npm install && npm run dev`.
4. Đăng nhập giảng viên, mở **DB & Câu hỏi → Tạo database**. Để trống DDL/seed nếu muốn DB rỗng; hoặc nhập/file SQL tạo bảng và dữ liệu.
5. **Kiểm tra SQL đầu vào** chạy trong DB tạm, tự dọn. **Tạo database** mới tạo DB vật lý và lưu metadata. Tên trùng không bị ghi đè.
6. Mở **Xem & chạy SQL**. Ba tab dùng chung font, nút, màu và bố cục modal hiện tại:
   - **Bảng & dữ liệu**: danh sách bảng theo schema, cột/kiểu/NULL/default, khóa/ràng buộc, index; dữ liệu 20 dòng/trang, có nút Trước/Tiếp.
   - **Chạy SQL**: nhập trực tiếp hoặc file `.sql` tối đa 100 KB. Nhập file chỉ điền editor; bấm chạy mới áp dụng. Có thể chia file lớn thành nhiều đợt.
   - **Dung lượng**: tổng dung lượng DB, dữ liệu bảng, index và chi tiết từng bảng. Số dòng là ước tính của PostgreSQL, không COUNT toàn bộ mỗi lần mở.
7. Chạy CREATE/INSERT/UPDATE rồi xem lại tab cấu trúc/dung lượng. Không chạy transaction-control như COMMIT trong script nếu muốn một lần thực thi rollback nguyên khối khi gặp lỗi.

Nếu Supabase có tên DB nhưng máy này chưa có DB vật lý, giao diện phân biệt trạng thái này và cho chuẩn bị bằng SQL. Nếu chỉ lỗi kết nối, cần thử lại; giao diện không coi lỗi kết nối là bằng chứng DB chưa tồn tại.

## API mới

- `GET /api/v1/workspace/databases/{id}/inspect`: trạng thái vật lý, dung lượng và cấu trúc. Trả `available=false` nếu metadata có nhưng DB vật lý chưa có.
- `GET /api/v1/workspace/databases/{id}/data?schema=...&table=...&offset=0&limit=20`: trang dữ liệu, tối đa 100 dòng. Trả `hasNext`, không chạy COUNT lớn.
- Chỉ giảng viên/admin được dùng. Truy vấn đọc dùng transaction read-only dưới role của DB. Tên bảng/schema được kiểm tra trong catalog và quote bằng Identifier, không ghép chuỗi SQL từ input.
- Khóa đọc chia sẻ cho phép các yêu cầu xem đồng thời; thay đổi dữ liệu/clone vẫn dùng khóa độc quyền để tránh thao tác chồng chéo. Giới hạn số thao tác server giữ nguyên cấu hình.
- Hiển thị tối đa 200 bảng; số tổng dung lượng vẫn tính toàn bộ. Dữ liệu thường sắp xếp theo khóa chính; bảng không có PK dùng vị trí vật lý, thứ tự có thể thay đổi sau khi sửa dữ liệu.

## Lưu ở đâu và tốn gì?

- Supabase: tên, ghi chú và các quan hệ quản lý đã có.
- PostgreSQL Docker: bảng, index, dữ liệu và sandbox.
- Named volume: giữ PGDATA khi container dừng/khởi động lại. Không xóa volume nếu chưa backup.
- Mỗi DB có phần catalog nền kể cả chưa có dòng dữ liệu. Một image PostgreSQL dùng chung cho nhiều DB.
- `pg_database_size` đo dung lượng DB; `pg_table_size` gồm cả phần TOAST, `pg_indexes_size` đo index. Tổng DB lớn hơn tổng bảng nghiệp vụ vì còn catalog hệ thống.
- Số đo DB không phải toàn bộ Docker: WAL, log, image và file backup cần theo dõi riêng. Không suy ra RAM sử dụng từ số MB của DB.

Các DB hiện được quản lý theo quyền giảng viên chung, chưa có trường chủ sở hữu riêng trong schema Supabase. Đợt này không tự thêm schema hay cam kết cách ly DB giữa từng giáo viên.

## Tạo báo cáo dung lượng có thể lặp lại

Trong backend:

```bash
uv run python -m app.sandbox.manage measure-storage \
  --rows 1000 10000 100000 --clones 1 5 \
  --output ../docs/reports/storage-new-run.csv
```

Lệnh tạo DB tạm với bảng `entries(id int PRIMARY KEY, body text)`; mỗi body 128 ký tự. Đo DB rỗng, bảng rỗng có PK, sau seed, sau thêm index thứ hai và sau clone. Clone từng nhóm rồi xóa, không cộng dồn nhóm 1 và nhóm 5. Tự dọn DB tạm, không ghi Supabase hay sửa mẫu đang dùng. Refuse overwrite báo cáo đã có; nếu bị lỗi, CSV có thể chỉ chứa các bước đã chạy thành công. Chỉ chạy ở local/dev, giới hạn tối đa 1 triệu dòng và 10 clone/nhóm.

Cột `rows` trong CSV là quy mô kịch bản; ở bước `empty_database`/`empty_table_with_pk` vẫn chưa có dòng dữ liệu. CSV ghi byte, timestamp UTC và thời gian của từng bước (bao gồm truy vấn đo), không phải phép đo tải truy vấn đồng thời. Tham khảo [báo cáo local](reports/postgresql-storage-local.md).

Theo dõi bổ sung bằng `docker system df -v`, `docker stats <container_PostgreSQL>`, và dung lượng ổ đĩa của server. Giới hạn RAM/CPU container áp dụng cho cả PostgreSQL, không cấp riêng cho từng database.

## Backup/restore

Máy local với backend chạy bằng Python:

```bash
./scripts/practice-db.sh --local backup library_demo
./scripts/practice-db.sh --local restore library_restore deploy/backups/library_demo_TIMESTAMP.dump
```

Server Compose (không dùng `--local`, cần deploy/.env):

```bash
./scripts/practice-db.sh backup library_demo
```

Script tạo backup archive bằng pg_dump; khôi phục dùng pg_restore vào tên DB **chưa tồn tại**, tạo role theo backend. Không tự đăng ký tên bản restore lên Supabase. Backup nằm trong deploy/backups (gitignore); cần copy sang nơi khác server. Sao lưu/khôi phục hiện do người vận hành thực hiện, chưa có lịch backup tự động hay nút tải backup trên web.

Không đổi secret quản trị tùy ý: mật khẩu role DB hiện được suy ra từ secret đó. Các file mẫu SQL được lưu cùng source để thành viên test, không thay thế backup dữ liệu thực tế của giáo viên.

## Tương thích schema câu hỏi mới

SQL local dùng cùng cấu trúc mới trên main: sql_questions liên kết trực tiếp với practice_databases qua database_id, không có room_id. Phòng hiển thị tập câu hỏi của DB đang sử dụng; các phòng cùng DB dùng chung tập này. Lưu/xóa phòng không xóa câu hỏi khỏi ngân hàng. Câu hỏi nộp được kiểm tra theo DB đã ghi trong lượt làm. Không đổi DB của phòng đã có lượt làm để tránh thay đổi lịch sử. Không chạy setup/mockdata này lên Supabase đang dùng.


## Quản lý câu hỏi theo database

- Vào **DB & Câu hỏi → Database**, chọn **Câu hỏi (N)** trên DB cần thao tác. Cửa sổ chi tiết DB cũng có mục **Câu hỏi** cạnh Bảng & dữ liệu, Chạy SQL, Dung lượng.
- Bấm **Thêm câu hỏi**, nhập nội dung, điểm, thứ tự, trạng thái mở/khóa và SQL đáp án. DB được cố định theo DB đang mở. Ngân hàng câu hỏi cũng có nút thêm và bộ lọc DB; khi tạo tại đây phải chọn DB trước.
- **Chạy SQL và dùng kết quả làm đáp án** chạy trên bản sao tạm của DB mẫu, thực thi các đáp án đứng trước theo thứ tự để hỗ trợ bài CREATE/INSERT/SELECT nối tiếp. DB mẫu không bị thay đổi. Câu mới chỉ được lưu khi bấm **Lưu câu hỏi**.
- Xem đáp án, chỉnh sửa và xóa ngay trong danh sách. Câu hỏi đã có bài nộp được bảo vệ: không xóa hoặc sửa nội dung, đáp án, điểm, thứ tự, trạng thái.
- Form phòng chỉ còn thông tin phòng và chọn DB có sẵn. Không tạo DB hoặc soạn câu hỏi tại phòng; nút Quản lý câu hỏi dẫn tới ngân hàng đã lọc đúng DB. Thêm/sửa/xóa câu hỏi cập nhật tất cả phòng dùng DB đó.
- Giữ nguyên schema chung: câu hỏi lưu trong `sql_questions.database_id`, metadata DB trong `practice_databases`; cấu trúc và dữ liệu bảng vẫn nằm ở PostgreSQL Docker. Không cần migration hoặc chạy SQL thiết lập lên Supabase.
