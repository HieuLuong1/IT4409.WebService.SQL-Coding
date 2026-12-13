# Phần phòng/DB/câu hỏi của Hưng sau khi đồng bộ main

Đã cập nhật main và tích hợp đăng nhập, phân quyền, realtime. Không chạy migration hoặc sửa dữ liệu quản lý dùng chung khi kiểm thử.

## Luồng dữ liệu đã thống nhất

- Supabase: phòng, chủ đề/kịch bản (`description`), câu hỏi, SQL đáp án, kết quả đáp án, bài nộp và điểm. `practice_databases` chỉ có `database_id`, `database_name`, `note`.
- Trang DB & Câu hỏi quản lý DB và các câu hỏi của từng DB. Câu hỏi liên kết trực tiếp qua `sql_questions.database_id`; phòng chọn DB qua `practice_rooms.database_id`. Các phòng chọn cùng DB dùng chung ngân hàng câu hỏi của DB đó.
- PostgreSQL Docker: DB mẫu vật lý với bảng, cột, dữ liệu thật. Không nhét DDL, dữ liệu mẫu hay JSON cấu hình vào `note`/`description` trên Supabase.
- Sinh viên bắt đầu: backend clone DB mẫu thành `db_attempt_<attempt_id>_<user_id>_<scope>`, cấp role PostgreSQL hạn chế riêng, chuyển quyền các đối tượng trong bản sao cho role đó. `sandbox_db_name` được lưu vào lượt làm.
- Mỗi lần chạy thành công commit vào cùng sandbox; lần chạy lỗi rollback. Không khởi tạo lại DB khi đổi câu hỏi.
- Nộp từng câu chỉ lưu SQL, không chạy lại INSERT/CREATE. **Nộp toàn bộ & kết thúc** dọn sandbox và ghi `status='submitted'`, `end_at`. Không tự chấm điểm trong phần này.
- Chế độ phòng theo quy ước nhóm: thời lượng lớn hơn 0 là phòng thi; không có thời lượng là phòng luyện tập. Tính giờ, tự hết hạn và vi phạm là phần bàn giao module thi.

Backend đang dùng FastAPI/Python như source main; không có Spring Boot trong repo này.

## Khởi động

Dùng các file `.env` hiện có của nhóm. Mở Docker Desktop, từ gốc dự án:

```bash
docker compose up -d sandbox-db
```

Nếu macOS chưa nhận plugin Compose, dùng bản đi kèm Docker Desktop:

```bash
/Applications/Docker.app/Contents/Resources/cli-plugins/docker-compose up -d sandbox-db
```

Terminal backend:

```bash
cd backend
uv sync
uv run fastapi dev app/main.py
```

Terminal frontend:

```bash
cd frontend
npm install
npm run dev
```

Truy cập http://localhost:5173, đăng nhập bằng tài khoản giảng viên/admin được cấp. Không nạp lại `setup.sql` hoặc `mockdata.sql` trên Supabase. File mockdata trong repo đã được chỉnh theo schema mới để dùng khi dựng DB test/local trống; không dùng nó để ghi đè dữ liệu nhóm.

## Flow demo 5–7 phút

### 1. Đăng nhập và giới thiệu

> “Mình phụ trách tạo phòng, DB mẫu và câu hỏi, cho sinh viên thực thi SQL rồi nộp thử. Supabase lưu thông tin quản lý; Docker lưu DB mẫu và bản sao riêng của từng lượt làm.”

Đăng nhập giảng viên. Chỉ tài khoản giảng viên/admin mới có quyền tạo/sửa phòng, chạy SQL trên DB mẫu và xem đáp án. Sinh viên không được xem SQL đáp án hoặc bài của sinh viên khác.

### 2. Thư viện DB và câu hỏi theo schema chung

**DB & Câu hỏi** hiển thị thư viện DB chung và danh sách câu hỏi toàn hệ thống. Có thể tạo DB mà không tạo phòng. Supabase chỉ lưu tên/ghi chú; bảng và dữ liệu thực tế nằm trên Docker.

Trên thẻ DB, bấm **Câu hỏi (N)** hoặc **Xem & chạy SQL → Câu hỏi**. Thêm/sửa/xóa và chạy đáp án ngay trong cửa sổ này. Khi thêm tại DB, DB được chọn sẵn và cố định. Có thể thêm câu từ Ngân hàng câu hỏi bằng cách chọn DB trước. Form phòng chỉ có thông tin phòng và chọn DB đã tạo; không soạn câu hỏi ở phòng.

Không thêm cột hoặc thay đổi khóa ngoại trong DB chung. Không lưu liên kết giả trong JSON, note, localStorage hay suy luận từ câu SQL.

### 3. Soạn câu hỏi và lấy đáp án bằng SQL

Tại DB `demo_shop_hung` (tạo trước trong DB & Câu hỏi), tạo và lưu lần lượt ba câu, mở khóa cả ba để thử luồng:

| Câu | Nội dung | SQL đáp án |
|---|---|---|
| 1 | Tạo bảng hóa đơn | `CREATE TABLE receipts(id integer PRIMARY KEY, amount integer NOT NULL);` |
| 2 | Thêm hóa đơn số 1, tổng tiền 500000 | `INSERT INTO receipts VALUES (1, 500000);` |
| 3 | Liệt kê hóa đơn | `SELECT * FROM receipts ORDER BY id;` |

Tại câu 3, bấm **Chạy SQL và dùng kết quả làm đáp án**. Backend clone DB xem thử, chạy đáp án câu 1, 2 rồi câu 3. Giao diện hiện bảng gồm hai cột `id`, `amount`, một dòng `1`, `500000`. Bảng này được lấy làm đáp án khi lưu. Giáo viên không nhập/chỉnh JSON. Các đáp án DDL/DML không trả bảng sẽ hiển thị cấu trúc và số dòng sau chạy để hệ thống tự chấm bằng trạng thái database.

Lưu câu hỏi. Tạo phòng và chọn DB `demo_shop_hung` đã chuẩn bị. Mở **DB & Câu hỏi → Xem & chạy SQL → Bảng & dữ liệu**, chọn bảng rồi bấm **Xem dữ liệu** để xem dữ liệu thật từ Docker. Có thể chạy CREATE/ALTER/INSERT/UPDATE tại đây; thao tác này sửa DB mẫu thật và chỉ ảnh hưởng các lượt tạo sau, không sửa sandbox đang làm.

### 4. Đăng nhập sinh viên, chạy và nộp

Mở cửa sổ riêng tư/trình duyệt khác, đăng nhập tài khoản sinh viên. Tài khoản sinh viên được lấy từ phiên đăng nhập, không thể chọn/giả làm người khác.

1. Mở phòng, bắt đầu lượt làm. Backend clone `demo_shop_hung` sang sandbox riêng và ghi tên sandbox vào Supabase.
2. Chạy câu 1 tạo bảng, rồi nộp câu 1.
3. Chạy câu 2 thêm hóa đơn, rồi nộp câu 2.
4. Chạy câu 3: thấy dòng `1`, `500000`. Tải lại cùng tab, tiếp tục SELECT để chứng minh dữ liệu vẫn được giữ.
5. Chạy SQL sai tên bảng để xem lỗi thật; dữ liệu từ các lần thành công trước vẫn còn.
6. Nộp câu 3. Màn hình giảng viên cập nhật lượt làm/bài nộp qua realtime.
7. Bấm **Nộp toàn bộ & kết thúc**, xác nhận. Sandbox được drop, DB mẫu vẫn còn; lịch sử SQL đã nộp vẫn đọc được.

Giảng viên cũng có thể dùng **Thử nộp bài**, chọn sinh viên để demo; đây là quyền kiểm thử của giảng viên, không có với tài khoản sinh viên. Để chứng minh cách ly, tạo lượt khác và truy vấn `receipts` trước câu 1: bảng chưa tồn tại dù người trước đã tạo nó.

### 5. Chốt báo cáo

> “Mình đã tích hợp phần phòng với đăng nhập/phân quyền mới, chuyển DB mẫu sang Docker theo schema cập nhật và clone riêng cho từng lượt. Giáo viên lấy đáp án bằng cách chạy SQL và xem kết quả dạng bảng. Sinh viên làm chuỗi câu hỏi trên cùng DB, nộp câu và kết thúc để dọn sandbox. SQL truy cập Supabase đã tách sang repository để service tập trung xử lý nghiệp vụ.”

## Cấu trúc code và API bàn giao

- `backend/app/modules/workspace/repository/`: toàn bộ truy vấn quản lý phòng, DB, câu hỏi, lượt và bài nộp, chia theo mảng (rooms, attempts, bank, databases, definitions).
- `services/` (rooms, attempts, bank, databases): kiểm tra quan hệ, điều phối clone/chạy/dọn và lưu trạng thái.
- `router.py`: xác thực, phân quyền và phát sự kiện realtime sau commit.
- `backend/app/sandbox/runner.py`: tạo DB mẫu, clone, đổi quyền đối tượng trong clone, thực thi SQL và dọn sandbox. Không dùng SQLite để lưu trạng thái lượt nữa; thông tin đó dùng các cột mới trên Supabase.
- `GET /workspace/databases`: danh sách DB mẫu dùng chung cho tài khoản đã đăng nhập; thao tác sửa và chạy SQL chỉ dành cho giảng viên/admin.
- `POST /workspace/databases/{id}/run`: SQL chạy trên DB mẫu thật, giảng viên/admin.
- `POST /workspace/databases/{id}/initialize`: chuẩn bị DB vật lý còn thiếu, không ghi đè DB đã tồn tại.
- `POST /workspace/questions/preview`: chạy thử câu mới hoặc đang sửa trên bản sao, tự chạy các SQL đáp án trước đó theo thứ tự. Không đổi DB mẫu hoặc lưu câu mới.
- `POST /workspace/questions`, `PUT/DELETE /workspace/questions/{id}`: thêm/sửa/xóa câu hỏi trong ngân hàng của DB.
- `POST /workspace/sandbox/preview`: kiểm tra SQL đầu vào trên DB tạm.
- Các API phòng/lượt/bài nộp dùng Bearer token từ main. WebSocket gửi `{type: 'auth', token: ...}` trước khi nhận snapshot; snapshot sinh viên được lọc đáp án và dữ liệu của người khác.

Kết quả đáp án vẫn dùng cột `expected_result JSONB` theo schema nhóm, nhưng JSON chỉ là định dạng lưu trữ/API; giao diện hiển thị bảng bình thường.

## Giới hạn cần biết

- Supabase không chứa bảng/dữ liệu mẫu. Backend cần kết nối đúng PostgreSQL Docker nơi DB mẫu đã được chuẩn bị; các máy có Docker riêng phải chuẩn bị/khôi phục cùng DB mẫu hoặc dùng chung máy chủ Docker.
- Mật khẩu role được suy ra bằng HMAC với mật khẩu admin Docker; không gửi cho frontend hoặc Supabase. Không đổi mật khẩu admin giữa một lượt đang làm. Khởi động lại backend vẫn dùng lại sandbox nếu Docker, credential và volume còn nguyên.
- SQL có timeout, giới hạn đồng thời và role hạn chế; đây chưa phải hệ thống giới hạn tài nguyên cho môi trường thi công khai lớn.
- Giảng viên cần đóng các kết nối thủ công tới DB mẫu khi clone. PostgreSQL sẽ từ chối clone nếu có kết nối ngoài đang dùng DB mẫu.
- Nộp từng câu chưa chấm điểm; nút nộp toàn bộ kết thúc lượt. Lưu nháp SQL chưa nộp, tự hết giờ, vi phạm và tự chấm thuộc phần tích hợp sau.


Cấu hình server PostgreSQL Docker dùng chung và backup/restore: [postgresql-server.md](postgresql-server.md).

Để thử nhanh trên máy thành viên, chạy `uv run python -m app.sandbox.manage seed-samples` trong backend sau khi bật sandbox-db. Xem [hai DB mẫu local](../backend/sql/samples/README.md).
