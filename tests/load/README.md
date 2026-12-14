# Kiểm thử tải luồng sinh viên bằng k6

Kịch bản gọi API thật: đăng nhập → tải phòng → tạo lượt riêng → xem cấu trúc → chạy/nộp từng câu → nộp toàn bộ. Không mở trình duyệt và không đo thời gian render giao diện/WebSocket. Chưa chạy kiểm thử tải.

## Chuẩn bị

1. Cài k6 trên máy tạo tải: `brew install k6`.
2. Tạo 40 tài khoản **sinh viên test riêng** bằng lệnh `backend/.venv/bin/python tests/load/create_accounts.py` từ thư mục gốc. Lệnh dùng cấu hình database backend, không gửi email, sinh một mật khẩu chung và lưu vào `accounts.json` (quyền đọc/ghi riêng chủ file). Chạy lại không đổi mật khẩu hay tài khoản cũ; nếu trùng username khác mật khẩu sẽ hủy transaction. File ví dụ không tự tạo tài khoản.
3. Tạo **phòng luyện tập riêng để test tải**, chọn database `CHUAN_CHAM_SQL_20`, đủ 20 câu mở theo thứ tự gốc và mở phòng. Không dùng phòng/lượt của sinh viên thật. SQL ví dụ có INSERT/UPDATE/DELETE/DDL, chỉ tác động sandbox riêng nhưng sẽ tạo lịch sử bài nộp thật.
4. Từ thư mục gốc project:

```bash
cp tests/load/scenario.example.json tests/load/scenario.json
```

`accounts.json` đã được lệnh tạo tài khoản điền sẵn username/password. Nếu tự tạo tài khoản qua quản trị, dùng `accounts.example.json` làm mẫu. Điền ID phòng test vào `roomId` của `scenario.json`, mã phòng vào `code` nếu riêng tư. Hai file này và thư mục kết quả đã được ignore Git. Không gửi file tài khoản hoặc kết quả thô lên báo cáo công khai.

SQL ví dụ lấy từ `backend/sql/scenario-samples/CHUAN_CHAM_SQL_20/answers.sql`. Nếu bộ câu hỏi đã sửa, cập nhật scenario tương ứng. Kịch bản đối chiếu **số câu gốc (`order`)**, không hardcode ID câu. Không tự lấy đáp án qua tài khoản sinh viên. Không tự tạo/xóa tài khoản hay phòng.

## Chạy 10 → 20 → 40 sinh viên đồng thời

Chạy trên máy khác cùng LAN là tốt nhất. Thay `192.168.1.10:8000` bằng IP/cổng backend máy host; bật backend lắng nghe LAN bằng start command của project. Với tên miền tunnel, BASE_URL là `https://app.queryx-demo.online`, không thêm `/api/v1`.

```bash
mkdir -p tests/load/results
k6 run -e BASE_URL=http://192.168.1.10:8000 -e VUS=10 -e SCENARIO_FILE=./scenario.json --summary-export tests/load/results/10.json tests/load/student-flow.js
k6 run -e BASE_URL=http://192.168.1.10:8000 -e VUS=20 -e SCENARIO_FILE=./scenario.json --summary-export tests/load/results/20.json tests/load/student-flow.js
k6 run -e BASE_URL=http://192.168.1.10:8000 -e VUS=40 -e SCENARIO_FILE=./scenario.json --summary-export tests/load/results/40.json tests/load/student-flow.js
```

Đường dẫn ACCOUNTS_FILE/SCENARIO_FILE được tính từ thư mục script `tests/load`, còn đường dẫn xuất kết quả tính từ thư mục terminal.

Mỗi mức khởi động đúng số VU, mỗi VU làm một lượt, dùng một tài khoản khác nhau. Không đặt thêm `--duration`/`--iterations`. Đây là đợt người dùng đồng thời, **không phải duy trì đủ số người hoạt động liên tục trong ba phút**. Sau khi một người làm xong, người đó dừng. Mặc định nghỉ 1 giây giữa các câu; đổi bằng `-e THINK_TIME=3`. Muốn tạo tải dồn có thể đặt `THINK_TIME=0`.

Chờ lần trước kết thúc rồi chạy lần sau, không chạy ba lệnh đồng thời. Phòng luyện tập cho phép tạo lượt tiếp theo sau khi lượt trước đã kết thúc. Nếu ca lỗi giữa chừng, kịch bản dừng VU đó, **không chạy lại lệnh SQL hoặc tự nộp toàn bộ**. Kiểm tra/kết thúc lượt dang dở trước khi chạy lại; `resumed` sẽ bị từ chối để tránh INSERT/DDL lặp trên dữ liệu cũ. Lượt tạo ra trong lần kiểm thử vẫn được lưu trong hệ thống.

## Đọc kết quả

| Chỉ số | Ý nghĩa |
| --- | --- |
| student_flow_completed | Tỷ lệ sinh viên hoàn thành cả luồng và kết thúc lượt |
| student_flow_duration | Thời gian cả luồng, gồm thời gian nghỉ mô phỏng |
| attempt_join_duration | Thời gian vào phòng/tạo sandbox |
| sql_run_duration | Thời gian API chạy SQL, p95 là thời gian mà 95% lượt gọi không vượt quá |
| attempt_finish_duration | Thời gian nộp toàn bộ/chốt lượt |
| incorrect_answers | Số câu không được chấm đúng; kiểm tra phụ thuộc/đáp án nếu khác 0 |
| http_req_failed | Tỷ lệ HTTP lỗi/timeout; không thay thế kiểm tra nghiệp vụ |

Thời gian `submit_answer` và các API khác xem theo tag `name` nếu xuất dữ liệu chi tiết bằng `--out json=tests/load/results/requests.json`. File này có thể lớn.

Ngưỡng ban đầu: lỗi HTTP <1%, hoàn thành 100%, các check đạt 100%, không có câu chấm sai, SQL p95 <10 giây, nộp toàn bộ p95 <30 giây. Đây là **mục tiêu tham khảo**, không phải kết quả đo hay cam kết của hệ thống. Đổi bằng `SQL_P95_MS`, `FINISH_P95_MS`; timeout từng API mặc định 120 giây (`REQUEST_TIMEOUT`), mỗi VU tối đa 15 phút (`MAX_DURATION`). k6 trả exit code khác 0 nếu không đạt ngưỡng.

Đồng thời mở Activity Monitor trên máy host để ghi CPU/RAM và `docker stats` để ghi tài nguyên PostgreSQL. Ghi cấu hình máy, commit, mạng LAN/tunnel, số câu và thời điểm chạy để so sánh đúng điều kiện. Chạy ba lần mỗi mức nếu muốn báo cáo độ ổn định. Không suy ra khả năng cân bằng tải nhiều máy từ phép đo một host.

| Số người | Hoàn thành | HTTP lỗi | p95 tạo lượt | p95 SQL | p95 nộp toàn bộ | CPU/RAM cao nhất |
| --- | --- | --- | --- | --- | --- | --- |
| 10 | Chưa đo | Chưa đo | Chưa đo | Chưa đo | Chưa đo | Chưa đo |
| 20 | Chưa đo | Chưa đo | Chưa đo | Chưa đo | Chưa đo | Chưa đo |
| 40 | Chưa đo | Chưa đo | Chưa đo | Chưa đo | Chưa đo | Chưa đo |
