# PostgreSQL Docker làm server thực hành SQL

Supabase giữ nguyên schema hiện tại và lưu thông tin quản lý. Server PostgreSQL riêng giữ cấu trúc, dữ liệu DB mẫu và sandbox từng lượt. Trình duyệt chỉ gửi SQL tới backend và nhận kết quả. Không cần Docker trên máy sinh viên.

## 1. Chọn máy server

Có thể dùng Mac đang làm việc để demo LAN. Máy phải luôn bật, Docker Desktop đang chạy, không sleep khi có người làm bài. Khi đưa vào thi thực tế, dùng server luôn hoạt động, có HTTPS và backup ngoài máy. Chưa có kết quả kiểm thử tải để cam kết số sinh viên đồng thời.

Với Mac đã có dữ liệu local, chạy `./host.command` ở gốc dự án để dùng ngay dữ liệu đó. Script tự nhận IP, mở web cổng 5173 cho LAN, cấu hình origin WebSocket và giữ Mac thức trong phiên. Backend 8000 và PostgreSQL 5434 vẫn chỉ nghe localhost; máy sinh viên chỉ mở link web được in ra. Không chuyển volume hoặc tạo lại bộ dữ liệu. `./start.command` vẫn là chế độ chỉ dùng trên chính Mac.

Bản server dùng project Compose `sql-arena-server` và volume riêng `sql-arena-server_sandbox_server_data`, tách với Docker local cũ `sql-arena`. DB trên volume local cũ **không tự chuyển** sang volume server. Hai DB `ecommerce_exam`, `hr_management` có bộ dữ liệu mẫu trong source. Thành viên có thể dựng trên Docker local theo [hướng dẫn seed](../backend/sql/samples/README.md); dữ liệu local không tự chuyển lên volume server.

## 2. Cấu hình

Demo từ xa qua Internet: chạy `./tunnel.command` rồi gửi link HTTPS được in trong Terminal cho nhóm. Script dùng lại volume local, build frontend, cấu hình đúng origin cho WebSocket và tạo Cloudflare Quick Tunnel. Không cần mở cổng router hoặc công khai PostgreSQL. Giữ phiên chạy mở; Ctrl+C dừng tunnel và dịch vụ web, giữ nguyên dữ liệu. Xem phần tunnel trong [README](../README.md#cho-nhóm-test-từ-xa-bằng-tunnel).

Từ thư mục gốc:

```bash
cp deploy/.env.example deploy/.env
```

Điền vào `deploy/.env` (file được gitignore):

| Biến | Nội dung |
|---|---|
| `DATABASE_URL` | Chép nguyên connection URL Supabase đang dùng trong backend/.env |
| `JWT_SECRET_KEY` | Khóa ngẫu nhiên ít nhất 32 ký tự, giữ ổn định giữa các lần restart |
| `SANDBOX_ADMIN_PASSWORD` | Mật khẩu mạnh mới cho PostgreSQL server, giữ an toàn và ổn định |
| `CORS_ORIGINS` | Origin frontend được phép, nhiều origin ngăn cách bằng dấu phẩy |
| `API_BIND_ADDRESS` | `127.0.0.1` mặc định; đặt `0.0.0.0` nếu demo qua LAN |
| `API_PORT` | `8000`, đổi nếu backend local đang dùng cổng này |
| `SANDBOX_MEMORY_LIMIT` | Mặc định `4g` cho container PostgreSQL, không phải toàn bộ Docker Desktop |
| `SANDBOX_CPU_LIMIT` | Mặc định `4` |
| `SANDBOX_MAX_CONCURRENT_OPERATIONS` | Mặc định `2`, vượt giới hạn trả 429 để thử lại |

Có thể tạo mật khẩu/khóa bằng `openssl rand -hex 32` và dán vào file; không đưa file vào Git hay chia sẻ connection string trên frontend. Docker Desktop cần được cấp RAM/CPU đủ cho PostgreSQL, backend và các container khác. Không tăng số truy vấn đồng thời chỉ dựa vào số DB; cần kiểm thử với đề thật.

### Ghi mã băm điểm thi lên Sepolia

1. Chuẩn bị một ví Ethereum riêng có ETH thử nghiệm và URL RPC Ethereum Sepolia. Điền `SEPOLIA_RPC_URL` và `SEPOLIA_PRIVATE_KEY` trong `deploy/.env` khi chạy server hoặc `backend/.env` khi chạy local. Khóa ví chỉ dùng trong backend. [Mạng Sepolia và các faucet](https://ethereum.org/developers/docs/networks/#sepolia)
2. Build lại backend và nộp một lượt thi mới. Backend tự tạo SQLite trong `/app/storage/grade-proofs` trên volume `lecture_uploads`. Khi chạy local, file nằm trong `backend/storage/grade-proofs`. Tiến trình gửi đọc các lượt đã chốt từ Supabase và lưu bằng chứng, giao dịch đã ký và trạng thái gửi trong SQLite.
3. Trong **Kết quả & Thống kê**, dòng điểm hiện **Chờ ghi Sepolia** sau khi tác vụ nền nhận lượt thi. Sau khi giao dịch được xác nhận, chọn **Xem giao dịch** và tìm mã SHA-256 trong **Input Data**. [Cách đọc Input Data](https://info.etherscan.com/understanding-transaction-input-data/)

Giữ volume `lecture_uploads` khi tạo lại container. File SQLite lưu thời điểm bắt đầu ghi bằng chứng và các giao dịch cần gửi lại. Dùng một backend cho môi trường demo.

## 3. Chạy server

```bash
docker compose --env-file deploy/.env -f docker-compose.server.yml up -d --build
docker compose --env-file deploy/.env -f docker-compose.server.yml ps
docker compose --env-file deploy/.env -f docker-compose.server.yml exec -T backend python -m app.sandbox.manage check
curl http://localhost:8000/api/health
```

Backend không chạy `alembic`, setup.sql hay mockdata.sql. Health HTTP chỉ kiểm tra API đang chạy; lệnh `manage check` xác nhận kết nối PostgreSQL thực hành. PostgreSQL chỉ nằm trong mạng Docker nội bộ, không publish cổng 5432. Bài giảng upload và ảnh chụp kết quả SQL đã nộp nằm trong volume `lecture_uploads` (`/app/storage`); cần backup volume này cùng dữ liệu quản lý.

Khi tạo phòng hoặc đổi DB của phòng chưa sử dụng, backend kiểm tra DB mẫu trên cụm đang cấu hình. Nếu DB vật lý chưa có, backend nạp bộ SQL cùng tên từ `backend/sql/scenario-samples/<tên DB>/schema.sql` và `seed.sql`, hoặc từ cặp `<tên DB>.ddl.sql` và `<tên DB>.seed.sql` trong `backend/sql/samples`. Các file được đóng gói khi build image backend. Với DB chỉ có thông tin đăng ký, cần khôi phục DB vật lý đúng tên hoặc cung cấp đủ hai file trước khi tạo phòng.

Không chạy song song backend local và backend server cho cùng buổi thi. Dùng một backend chính để realtime và DB sandbox nhất quán. Frontend không được tiếp tục gửi API tới localhost của máy sinh viên.

## 4. Kết nối frontend

### Demo LAN

Giả sử server có IP `192.168.1.10`: đặt `API_BIND_ADDRESS=0.0.0.0`, `CORS_ORIGINS=http://192.168.1.10:5173`. Nếu chạy Vite trên server, đặt `VITE_API_BASE_URL=http://192.168.1.10:8000` trong frontend/.env.local rồi chạy:

```bash
cd frontend
npm run dev -- --host 0.0.0.0
```

Các máy cùng mạng vào `http://192.168.1.10:5173`; chỉ mở firewall cho mạng cần dùng. Nếu dùng origin hoặc port khác, thay đúng cả cấu hình frontend và CORS. Đổi cấu hình backend rồi chạy lại Compose để cập nhật container.

### Web deploy

Frontend dùng HTTPS, backend cũng cần HTTPS và WebSocket WSS qua reverse proxy/domain. Đặt `VITE_API_BASE_URL=https://api.example.edu` lúc build frontend; backend đặt `CORS_ORIGINS=https://example.edu`. Chỉ cấu hình `FORWARDED_ALLOW_IPS` cho proxy đáng tin. File Compose hiện cung cấp API HTTP nội bộ, chưa tự cấp domain/chứng chỉ HTTPS.

### Backend chạy ở máy khác

Nếu triển khai riêng backend, dùng mạng riêng/VPN giữa backend và PostgreSQL và cấu hình `SANDBOX_ADMIN_DATABASE_URL` trỏ tới server đó. Không publish PostgreSQL công khai. Với kết nối ngoài mạng Docker, cấu hình TLS phù hợp, ví dụ `sslmode=verify-full` cùng CA chứng chỉ. App giữ các tham số TLS từ URL. URL quản trị này chỉ ở backend; không cấp cho sinh viên.

## 5. DB mẫu và lượt làm

- Tạo DB mẫu trên giao diện: Supabase lưu tên/ghi chú, backend tạo DB vật lý trên server.
- Với tên DB đã có trên Supabase nhưng chưa có vật lý: mở **Xem & chạy SQL**, nhập script CREATE/INSERT được nhóm cung cấp rồi chọn **Chuẩn bị DB chưa có trên Docker**. Cách này không ghi lại metadata.
- Không bấm chuẩn bị với câu SELECT mặc định nếu muốn có bảng/dữ liệu; SELECT không dựng DB mẫu đầy đủ. Không tự đoán dữ liệu từ tên DB hoặc câu hỏi.
- DB thực hành cần schema đúng với SQL đề bài, ví dụ câu hỏi dùng `ecommerce_exam.customers` thì script phải tạo schema và bảng đó bên trong DB.
- Mỗi kết nối SQL tự đặt `search_path`: ưu tiên schema trùng tên DB mẫu, sau đó schema đã cấu hình cho role, hoặc schema riêng duy nhất của DB; `public` là schema dự phòng. Vì vậy có thể viết `SELECT * FROM customers` mà không cần thêm tên schema. Sandbox mới giữ schema chính của DB mẫu dù tên DB sandbox khác. Cấu hình áp dụng cho chạy trên DB mẫu, preview đáp án và lượt làm sinh viên; không sửa Supabase. Nếu DB có nhiều schema riêng và chưa có schema chính rõ ràng, giữ mặc định `public`, dùng tên đầy đủ hoặc `SET search_path` trong cùng lần chạy để chọn schema mong muốn. `CREATE TABLE` không ghi schema cũng dùng schema mặc định này.
- Backend clone mẫu thành DB riêng cho lượt, dùng role giới hạn quyền. Các câu trong lượt dùng cùng sandbox để giữ CREATE/INSERT từ câu trước.
- Kết thúc lượt dọn sandbox; DB mẫu được giữ. Câu trả lời được lưu trên Supabase. Với bài thi cần chấm sau, chỉ dọn sau khi module chấm đã lấy đủ dữ liệu.
- Không có tác vụ tự quét/xóa mọi DB cũ. Sandbox bị bỏ dở cần chính sách hết hạn được nhóm thống nhất, tránh xóa lượt đang làm.

Theo schema hiện tại, câu hỏi thuộc DB qua `sql_questions.database_id`; phòng chọn DB qua `practice_rooms.database_id`. Các phòng dùng cùng DB hiển thị bộ câu hỏi theo thứ tự cố định của DB đó. Không thêm liên kết mới vào Supabase khi cấu hình host.

## 6. Backup và khôi phục DB mẫu

Sau khi tạo/cập nhật mẫu và định kỳ, chạy:

```bash
./scripts/practice-db.sh backup ecommerce_exam
./scripts/practice-db.sh backup hr_management
```

Script dùng pg_dump trong container PostgreSQL 17, lưu archive cấu trúc + dữ liệu vào `deploy/backups/`. Chỉ công bố file hoàn chỉnh khi dump thành công. **Chép backup sang nơi khác server**; file trong thư mục này vẫn mất nếu hỏng ổ đĩa máy chủ. Script chỉ nhận tên DB mẫu, không kết nối Supabase.

Khôi phục vào **tên chưa tồn tại** để kiểm tra, không ghi đè mẫu đang dùng:

```bash
./scripts/practice-db.sh restore ecommerce_restore deploy/backups/ecommerce_exam_TIMESTAMP.dump
```

Script tạo DB và role bằng cơ chế của backend, restore trong một transaction với quyền sở hữu tương ứng. Restore vào DB đã tồn tại sẽ bị từ chối. Nếu restore lỗi, DB rỗng vừa tạo có thể còn lại; kiểm tra log, không tự xóa DB khác. Chỉ restore archive đáng tin do nhóm tạo. Restore không đăng ký tên mới lên Supabase.

Kiểm tra bảng/dữ liệu của bản khôi phục trước khi dùng thật. Khi khôi phục sau mất server, khôi phục DB với đúng tên đã đăng ký trong Supabase. Các backup này không bao gồm Supabase, sandbox đang làm, bài giảng, ảnh chụp kết quả SQL trong `storage/executions/` hay cấu hình secrets.

**Giữ mật khẩu quản trị ổn định:** role sandbox hiện được tạo mật khẩu từ secret quản trị và tên DB. Đổi secret cần kế hoạch đổi cả role đang tồn tại; chỉ đổi biến môi trường không tự đổi mật khẩu PostgreSQL trên volume cũ.

## 7. Dừng và giữ dữ liệu

```bash
docker compose --env-file deploy/.env -f docker-compose.server.yml down
```

Volume vẫn được giữ. Lần `up` sau dùng lại đúng project/volume. Không dùng `down -v`, xóa volume hay reset Docker Desktop khi chưa có backup. Volume không bảo vệ trước DROP DATABASE nhầm, hỏng ổ đĩa hoặc mất máy.
