# WebSocket, vào phòng bằng mã và thống kê

## Luồng sử dụng

Sinh viên đăng nhập, mở **Phòng học** và nhập mã tại **Vào phòng bằng mã**. Server lấy tài khoản
sinh viên từ JWT, tìm mã không phân biệt hoa/thường và kiểm tra trạng thái/lịch phòng. Phòng riêng
không xuất hiện trong danh sách của người chưa tham gia; mã, đề và SQL đáp án không được tiết lộ
cho người chưa có quyền. API của sinh viên chỉ trả bài làm của chính mình.

Sau khi tham gia, mỗi lượt vẫn dùng database sandbox riêng theo luồng hiện tại của dự án. Vào lại,
reload hoặc reconnect dùng lại lượt đang làm, không tạo thêm database. Hai request vào cùng phòng
của cùng sinh viên được khóa bằng PostgreSQL advisory transaction lock. Các sinh viên khác không
bị tuần tự hóa bằng khóa ghi độc quyền toàn phòng.

- Phòng thi (có thời lượng): mở lại lượt gần nhất, kể cả đã kết thúc để xem kết quả; không bắt đầu
  lượt thi mới bằng cách tải lại trang hoặc xóa cache trình duyệt.
- Phòng luyện tập: tiếp tục lượt đang làm; có thể bắt đầu lượt mới sau khi kết thúc lượt trước.
- Giảng viên vẫn có thể dùng luồng chọn sinh viên để kiểm tra sandbox theo quyền đã có của dự án.
- Máy chủ kiểm tra thời điểm bắt đầu/kết thúc và thời lượng khi chạy SQL/nộp câu trả lời.
  Hạn làm là thời điểm sớm hơn giữa giờ kết thúc phòng và `bắt đầu lượt + thời lượng`.
- **Nộp toàn bộ & kết thúc** giữ lịch sử bài nộp và dọn sandbox theo cơ chế hiện tại.
  Chưa có tiến trình nền tự nộp/dọn tất cả sandbox khi hết giờ; bài trễ bị server từ chối.

Giảng viên vào **Phòng học → Phòng thi → Chi tiết phòng → Kết quả thi**, mở **Thống kê phòng**
(`/workspace/rooms/:id/statistics`) để xem kết quả và hoạt động của đúng phòng. Chi tiết phòng có
trạng thái trực tuyến và nút xem chi tiết trong bảng bài nộp. Thống kê không có mục riêng ở sidebar.

## Có thể phục vụ bao nhiêu thí sinh cùng lúc?

**Chưa có kết quả benchmark trên hạ tầng triển khai, nên chưa xác nhận được số thí sinh thi đồng
thời an toàn.** Số kết nối WebSocket, số lượt thi đã lưu và số thao tác SQL đồng thời là ba đại lượng
khác nhau. Không dùng một số cấu hình để khẳng định đã thử tải thành công.

Các giới hạn mặc định của một process backend:

| Biến môi trường | Mặc định | Phạm vi |
|---|---:|---|
| `WS_MAX_CONNECTIONS` | 1000 | Tổng socket đã xác thực, gồm sinh viên và giảng viên |
| `WS_MAX_STUDENTS_PER_ROOM` | 200 | Tài khoản sinh viên khác nhau đang mở socket kênh một phòng |
| `WS_QUEUE_SIZE` | 64 | Thông báo chờ tối đa cho mỗi socket |
| `SANDBOX_MAX_CONCURRENT_OPERATIONS` | 2 | Giới hạn thao tác sandbox có sẵn, gồm tạo bản sao/chạy SQL/dọn database |

Có thể đặt các biến trong `backend/.env`. Một tài khoản mở nhiều tab cùng phòng chỉ tính một
thí sinh trực tuyến, nhưng mỗi tab chiếm một socket trong giới hạn tổng. Tab danh sách phòng tính
vào tổng kết nối, không tính là đang mở kênh của một phòng. Giới hạn WebSocket không hạn chế số
thành viên/lượt làm trong database và không đảm bảo mọi sinh viên chạy SQL hoặc tạo sandbox đồng
loạt thành công. Các thao tác sandbox còn có khóa riêng theo database; khi bận API trả 429/409 để
thử lại. Tăng giới hạn realtime không tăng khả năng xử lý SQL.

Màn hình thống kê và `GET /workspace/realtime/metrics` hiển thị số kết nối hiện tại, đỉnh kết nối,
số sinh viên trực tuyến, giới hạn từng phòng, giới hạn thao tác sandbox và số socket chậm bị ngắt.
`benchmarkedCapacity` luôn là `null` trong bản này. Các số đo đỉnh/mức hiện diện mất khi process
khởi động lại; dữ liệu điểm và lịch sử nghiệp vụ được giữ trong PostgreSQL.

Để công bố mức phục vụ thực tế, cần đo trên đúng CPU/RAM/network/proxy/PostgreSQL triển khai với
nhiều tài khoản riêng: vào phòng đồng loạt, clone sandbox, làm bài, chạy SQL, nộp bài và reconnect.
Theo dõi độ trễ p95, lỗi 429/409/5xx, pool kết nối DB, tài nguyên sandbox và độ trễ thông báo.
Không chạy benchmark hoặc bộ test tải trong thay đổi này.

## Cơ chế WebSocket

- `/api/v1/workspace/ws`: danh sách phòng hoặc dashboard.
- `/api/v1/workspace/rooms/{room_id}/ws`: một phòng đã tham gia (hoặc giảng viên/admin).
- Client gửi tin đầu tiên `{"type":"auth","token":"<JWT>"}` trong 10 giây. Không đặt token trên URL.
  Server kiểm tra Origin, JWT và quyền phòng trước khi đăng ký; không giữ DB connection suốt
  vòng đời socket. JWT hết hạn thì socket bị đóng.
- Server gửi `auth_ok`, tiếp theo là `workspace_ready` hoặc `room_snapshot`. Snapshot/REST là
  nguồn trạng thái; heartbeat/reconnect không tạo lượt mới hay tự gửi lại câu trả lời.
- REST commit dữ liệu trước. Background task phát thông báo tới giảng viên và đúng sinh viên sở
  hữu bài làm. Sinh viên không nhận sự kiện bài làm của các thí sinh khác, tránh tải broadcast N².
- Mỗi socket có hàng đợi hữu hạn và một tác vụ gửi. Client chậm không giữ response nộp bài hoặc
  tác vụ gửi của người khác; hàng đợi đầy thì đóng để reconnect và đọc lại trạng thái từ DB.
- Frontend gộp thông báo dồn dập. Danh sách phòng chỉ tải số lượng lượt/bài nộp; chi tiết tải lịch sử
  của đúng phòng, lọc theo tài khoản. Dashboard có phân trang và tải lại định kỳ.
- Ping mỗi 20 giây, thiếu pong sau 10 giây thì reconnect. Server đóng socket im lặng sau 60 giây.
  Reconnect lùi 1, 2, 4, 8, tối đa 15 giây cộng jitter. Trở lại tab/có mạng sẽ yêu cầu đồng bộ.
- Chỉ nhận `ping` và `sync` sau xác thực; nghiệp vụ vẫn ghi qua REST.

Sự kiện: `workspace_ready`, `catalog_changed`, `room_snapshot`, `room_created`, `room_updated`,
`room_deleted`, `attempt_started`, `attempt_finished`, `submission_created`, `submission_graded`,
`presence_changed`, `pong`, `error`. Chỉ giảng viên/admin nhận danh sách ID trong `presence_changed`.
Hiện diện dựa trên socket, không dựa trên số lượt làm đã lưu. Ngắt mạng đột ngột có độ trễ đến timeout
trước khi chuyển ngoại tuyến. Nhiều tab cùng tài khoản được gộp theo sinh viên.

Close code: `4401` chưa đăng nhập/hết hạn; `4403` sai quyền/Origin; `4404` không có phòng; `4429`
đạt giới hạn cấu hình; `1009` payload quá lớn; `1013` lỗi tạm thời/client chậm. Client không retry vô
hạn các lỗi quyền hoặc 4429. Khi có chỗ trống, tải lại trang để thử kết nối.

**Chạy một worker/instance backend.** Docker đã có `--workers 1`. Hub và hiện diện nằm trong RAM
của process; nhiều worker cần bus sự kiện và kho hiện diện TTL dùng chung trước khi mở rộng.
[Tài liệu FastAPI về giới hạn hub trong bộ nhớ](https://fastapi.tiangolo.com/advanced/websockets/).

## Điểm và hoạt động

- Backend chấm ngay khi sinh viên nộp câu trả lời và trả điểm cùng trạng thái đúng/sai. Kết quả/lỗi SQL được lưu riêng trên host, không đổi schema database nhóm. SELECT được đối chiếu bảng kết quả; DDL/DML được đối chiếu ảnh chụp cấu trúc và dữ liệu ngay sau khi chạy. Không có chấm tay hoặc API sửa điểm.
- Thống kê lấy câu hỏi qua `database_id` của lượt làm theo cấu trúc mới của nhóm. Các phòng cùng
  database dùng chung ngân hàng câu hỏi, nhưng điểm/bài nộp vẫn gắn riêng theo lượt/phòng.
- Mỗi lần nộp tạo một bản ghi có điểm riêng. Tổng điểm lấy bản nộp mới nhất của từng cặp
  `attempt_id + question_id` theo `submitted_at, submission_id`.
- `score = NULL` là chưa chấm. Điểm tạm tính chỉ cộng các câu đã chấm và có nhãn riêng. Không lấy
  `practice_attempts.total_score` mặc định 0 làm bằng chứng rằng một lượt đã được chấm.
- Trung bình, cao nhất, xếp hạng, phân bố và tỉ lệ đạt từ 5/10 chỉ tính lượt đã chấm đủ các câu,
  có tổng điểm tối đa lớn hơn 0. Điểm được quy đổi `điểm / tổng điểm tối đa × 10` để so sánh.
- Hoạt động lấy từ bản ghi thật: tạo phòng, tham gia, bắt đầu lượt, kết thúc lượt và nộp câu trả lời.
  Không suy đoán người tạo phòng, thời gian chấm, đăng nhập hay sửa/xóa vì schema chưa có audit log.
- Thay đổi trực tiếp trong DB không phát thông báo; nút Làm mới/tải định kỳ vẫn đọc dữ liệu mới.

## API bổ sung

Các đường dẫn dưới `/api/v1/workspace`:

| API | Quyền |
|---|---|
| `POST /join` với `{"code":"QX-..."}` | Sinh viên đang đăng nhập |
| `GET /analytics?room_id=&page=1&page_size=25` | Giảng viên/admin |
| `GET /activities?room_id=&page=1&page_size=25` | Giảng viên/admin |
| `GET /realtime/metrics` | Giảng viên/admin |

Các API database, ngân hàng câu hỏi, chạy SQL và kết thúc sandbox hiện có được giữ lại.
Không tạo/sửa bảng, không chạy migration hoặc nạp lại schema/dữ liệu chung. TIMESTAMP cũ được hiểu
là giờ DB; API trả offset, frontend gửi lịch kèm timezone và backend đổi về timezone DB trước khi lưu.

## Cố định đề và tự chấm

- Không thêm bảng/cột. Phòng thi chốt danh sách câu hỏi vào `sql_question_in_rooms` khi tạo lượt đầu tiên; thống kê và kiểm tra bài nộp dùng danh sách của phòng.
- Nội dung, đáp án, điểm và thứ tự của câu đã gắn đề thi hoặc có bài nộp không được sửa/xóa. Có thể mở/khóa câu; muốn thay đổi đề thì tạo bản sao câu hỏi và dùng phòng thi mới.
- Phòng thi cũ có lượt làm nhưng thiếu liên kết đề được đánh dấu cần đối chiếu. Giảng viên xác nhận rõ bộ đề hiện tại qua giao diện; không tự suy đoán hoặc backfill khi đọc dữ liệu. Điểm chưa xác nhận không vào thống kê/xếp hạng chính thức.
- Hệ thống ghi `submissions.score` và `is_correct` khi nộp từng câu. Nộp toàn bộ ghi tổng điểm vào
  `practice_attempts.total_score` và kết thúc lượt. Câu bỏ trống sau hoàn tất hiển thị 0 điểm.
- API bắt buộc lịch bắt đầu/kết thúc cho phòng có thời lượng; luyện tập không có lịch thi. Phòng có lượt làm không đổi DB hoặc loại phòng. `canChangeDatabase` là trường API tính toán, không phải cột mới.

## Kết quả tự chấm SQL thay đổi database

- Giảng viên bắt buộc chạy SQL đáp án trước khi lưu. `expected_result` hiện có lưu bảng kết quả và chữ ký trạng thái database, không thêm bảng/cột.
- Preview chạy các đáp án trước làm baseline trên bản sao tạm, sau đó mới chạy câu hiện tại. `INSERT`, `UPDATE` và `DELETE` được kiểm tra bằng dữ liệu đọc qua `SELECT` sau khi chạy, gồm cả các dòng còn lại sau khi xóa. Với `ADD COLUMN`, hệ thống đọc catalog PostgreSQL để xác nhận cột mới. Với `DROP TABLE`, hệ thống kiểm tra bảng bằng `SELECT` và coi lỗi bảng không tồn tại là bằng chứng bảng đã biến mất. Nếu PostgreSQL chặn lệnh vì ràng buộc phụ thuộc, API chạy trả `executionCode: -1` và thông báo lỗi.
- Khi chấm, backend đối chiếu các kết quả kiểm tra sau khi chạy và trạng thái database với đáp án. Lệnh trả bảng đồng thời sửa database phải khớp cả kết quả trả về và thay đổi đã lưu.
- Dấu vân tay dữ liệu không phụ thuộc thứ tự vật lý và vẫn giữ số lượng dòng trùng; không dùng số dòng bị ảnh hưởng làm tiêu chí duy nhất. Số học 1 và 1.0 tương đương, chuỗi "1" khác số 1.
- Kết quả và trạng thái sinh viên được chụp ngay trong transaction thực thi, ký bằng token và lưu vào kho execution hiện có. Khi đã có kết quả xác thực cho SQL đang nộp, hệ thống dùng lại kết quả đó để chấm. Các câu tiếp theo không sửa được bằng chứng đã lưu của câu trước.
- Tối đa 200 bảng/view, 100.000 dòng/32 MB khi chụp; vượt giới hạn báo lỗi thay vì dùng ảnh chụp thiếu. Bảng tạm theo phiên chưa được hỗ trợ tự chấm. Bảng kết quả đáp án vượt 500 dòng không được lưu; kết quả sinh viên dư quá giới hạn của đáp án nhận 0.
- Đáp án DDL/DML cũ chỉ lưu thông báo thành công cần chạy thử/lưu lại trước khi sử dụng; không tự suy đoán thay cho kết quả gốc. Kết quả sinh viên cũ thiếu ảnh chụp trạng thái phải chạy/lưu lại; không chấm tay.
- Mỗi đáp án mới ghi cả fingerprint DB mẫu trước chuỗi câu hỏi. Khi bắt đầu lượt, bản clone phải khớp fingerprint này; DB mẫu thay đổi thì chặn bắt đầu và yêu cầu cập nhật đáp án. SQL quản lý DB mẫu bị chặn khi phòng thi còn sinh viên trong thời gian làm bài; xem cấu trúc/dữ liệu vẫn được phép.
