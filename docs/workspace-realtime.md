# Phòng thi: vào bằng mã, WebSocket và thống kê

## Sử dụng

- Sinh viên đăng nhập, vào `/workspace`, nhập mã giảng viên cung cấp tại **Vào phòng bằng mã**.
  Mã được bỏ khoảng trắng hai đầu và so sánh không phân biệt chữ hoa/thường.
- Hệ thống lấy sinh viên từ JWT. Không chọn tài khoản khác để làm hoặc nộp bài.
- Một sinh viên dùng lại lượt làm gần nhất của phòng khi tải lại trang, mất mạng hoặc nhập lại mã.
  Hai request vào phòng đồng thời của cùng sinh viên không tạo thêm lượt.
- Sinh viên thấy đề sau khi tham gia, lưu từng câu trả lời, rồi chọn **Kết thúc bài**.
  Câu trả lời đã lưu được giữ lại; kết thúc bài sẽ khóa việc nộp thêm.
- Giảng viên mở **Quản lý phòng** để lấy mã, theo dõi lượt làm, trạng thái trực tuyến và chấm điểm
  trực tiếp tại bảng bài nộp. Có thể chấm điểm một phần từ 0 đến điểm tối đa của câu.
- **Điểm & Hoạt động** tại `/workspace/statistics` thống kê toàn hệ thống hoặc một phòng,
  có phân trang bảng điểm và lịch sử hoạt động. Từ chi tiết phòng có liên kết tới thống kê phòng đó.

## Có bao nhiêu thí sinh thi đồng thời?

WebSocket không ấn định một số thí sinh cố định. Giới hạn an toàn thực tế phụ thuộc CPU, RAM,
network, reverse proxy, pool PostgreSQL và tần suất vào phòng/nộp bài/chấm bài. Dự án chưa có kết quả
benchmark nên **không khẳng định 200 hay 1.000 người là sức tải đã được chứng minh**.

Bản triển khai này có các giới hạn bảo vệ cấu hình trong `backend/.env`:

```dotenv
WS_MAX_CONNECTIONS=1000
WS_MAX_STUDENTS_PER_ROOM=200
WS_QUEUE_SIZE=64
```

| Tham số | Mặc định | Ý nghĩa |
|---|---:|---|
| `WS_MAX_CONNECTIONS` | 1000 | Tổng kết nối socket đã xác thực của một process, gồm sinh viên và giảng viên |
| `WS_MAX_STUDENTS_PER_ROOM` | 200 | Số tài khoản sinh viên khác nhau đang kết nối kênh một phòng |
| `WS_QUEUE_SIZE` | 64 | Số thông báo chờ tối đa cho mỗi kết nối |

Một sinh viên mở nhiều tab trong cùng phòng chỉ tính một thí sinh trực tuyến nhưng mỗi tab vẫn
chiếm một kết nối của giới hạn tổng. Tab danh sách phòng không tính vào hiện diện của một phòng.
Giới hạn phòng chỉ áp dụng cho kết nối realtime, không phải sĩ số thành viên đã tham gia hay số
lượt làm được lưu. Vượt giới hạn trả lỗi và đóng socket với code `4429`; đóng tab không dùng hoặc
tải lại sau khi có chỗ trống. Không tự retry vô hạn khi bị từ chối vì quyền hoặc giới hạn.

Màn hình thống kê hiển thị số kết nối hiện tại, số thí sinh trực tuyến, đỉnh kết nối từ lúc khởi động,
giới hạn cấu hình và số kết nối chậm bị ngắt. API `/workspace/realtime/metrics` chỉ cho giảng viên/admin;
`benchmarkedCapacity` là `null` cho tới khi có số đo thực tế. Tăng biến cấu hình không tự làm tăng sức tải.

**Chạy một worker/instance backend.** Docker đã chỉ định `--workers 1`. Kết nối và hiện diện nằm trong
RAM của process; nhiều worker sẽ tạo các hub độc lập, làm sai số đếm và bỏ lỡ thông báo.
Muốn mở rộng nhiều instance, cần bus chung (Redis pub/sub hoặc PostgreSQL LISTEN/NOTIFY) và kho
hiện diện chung có TTL trước. [Tài liệu FastAPI xác nhận giới hạn của hub trong bộ nhớ](https://fastapi.tiangolo.com/advanced/websockets/).

Để công bố một mức phục vụ, cần đo trên đúng hạ tầng triển khai với tài khoản riêng cho từng
thí sinh, gồm handshake đồng loạt, nộp bài đồng loạt, heartbeat và reconnect; theo dõi độ trễ p95,
tỉ lệ lỗi, CPU/RAM và pool DB. Chưa chạy benchmark hoặc bộ test tải trong thay đổi này.

## Cơ chế realtime

1. Mỗi tab mở một socket, dùng `/workspace/ws` khi xem danh sách/thống kê hoặc
   `/workspace/rooms/{room_id}/ws` khi xem/làm bài trong phòng đã tham gia.
2. Client gửi tin nhắn đầu tiên `{"type":"auth","token":"<JWT>"}` trong 10 giây.
   Token không đặt trên URL. Server kiểm tra Origin, JWT và quyền thành viên trước khi đăng ký kênh.
3. Server trả `auth_ok`, rồi `workspace_ready` hoặc `room_snapshot` đọc từ PostgreSQL.
   Sinh viên chỉ nhận dữ liệu bài làm của mình, không nhận SQL đáp án, kết quả tham chiếu hoặc bài của người khác.
4. REST lưu dữ liệu và commit. Background task phát thông báo tới giảng viên và sinh viên sở hữu bài làm.
   Cập nhật cấu hình phòng được phát tới các thành viên đang kết nối.
5. Client gộp các thông báo dồn dập, tải lại dữ liệu bằng REST và đồng bộ lại khi reconnect.
   Danh sách phòng trả số lượng bài nộp/lượt làm; chỉ chi tiết phòng tải lịch sử của phòng đó.
6. Mỗi kết nối có hàng đợi hữu hạn và một tác vụ gửi. Client chậm không giữ response nộp bài
   hoặc việc gửi cho client khác. Hàng đợi đầy thì đóng `1013`, reconnect sẽ lấy snapshot mới.

Heartbeat `ping` mỗi 20 giây, chờ `pong` tối đa 10 giây. Server đóng kết nối không gửi gì trong
60 giây hoặc khi JWT hết hạn. Reconnect chờ 1, 2, 4, 8, tối đa 15 giây cộng jitter để giảm kết nối
đồng loạt. Reconnect không tạo lượt hay gửi lại câu trả lời. Client cũng đồng bộ khi trở lại tab/có mạng.

Hiện diện dựa trên socket đã xác thực đang mở; một lượt làm trong DB không chứng minh sinh viên
đang online. Mất mạng đột ngột có thể cần tới timeout để cập nhật ngoại tuyến. Số đếm gộp nhiều tab
của cùng tài khoản và chỉ giảm sau khi tab cuối cùng rời phòng.

| Sự kiện | Mục đích |
|---|---|
| `workspace_ready`, `catalog_changed` | Đồng bộ danh sách phòng theo quyền |
| `room_snapshot` | Trạng thái phòng, lượt làm và bài nộp được phép xem |
| `room_created`, `room_updated`, `room_deleted` | Thay đổi cấu hình phòng |
| `attempt_started`, `attempt_finished` | Bắt đầu hoặc kết thúc lượt làm |
| `submission_created`, `submission_graded` | Lưu câu trả lời hoặc cập nhật điểm |
| `presence_changed` | Danh sách ID sinh viên trực tuyến; chỉ giảng viên/admin nhận |
| `pong`, `error` | Heartbeat hoặc thông báo lỗi |

Kênh của sinh viên nhận thông báo bài làm của chính mình, tránh phát mỗi lần nộp của một người
cho toàn bộ thí sinh. Kênh giảng viên nhận thay đổi cả phòng để giám sát. Socket chỉ hỗ trợ `ping`
và `sync` sau xác thực; không ghi dữ liệu nghiệp vụ qua socket.

## Điểm và hoạt động

- Mỗi cặp **lượt làm + câu hỏi** chỉ lấy bài nộp mới nhất theo `submitted_at`, rồi `submission_id`.
  Nộp lại một câu tạo bản ghi mới đang chờ chấm; điểm cũ không được tính hai lần hoặc giữ làm điểm mới.
- `score = null` là chưa chấm. Không biến thành điểm 0. Điểm tạm tính chỉ cộng những câu đã chấm
  và được đánh dấu riêng với lượt đã chấm đủ tất cả câu.
- Trung bình, cao nhất, xếp hạng, phân bố và số đạt từ 5/10 chỉ dùng lượt đã chấm đủ, có tổng điểm
  tối đa lớn hơn 0. Quy đổi `điểm / tổng điểm tối đa × 10` để so sánh các phòng khác thang điểm.
- Hệ thống lưu/chấm điểm thủ công theo giảng viên; chưa tích hợp bộ thực thi/chấm SQL tự động.
  `practice_attempts.total_score` được cập nhật từ các câu trả lời mới nhất khi nộp/chấm.
- Lịch sử hoạt động lấy từ bản ghi có thật: tạo phòng, tham gia phòng, bắt đầu lượt, kết thúc lượt,
  nộp câu trả lời. Đây không phải audit log đăng nhập/chỉnh sửa/xóa/chấm điểm: schema hiện tại không
  lưu tác giả và thời điểm cho các thao tác đó. Không gán người tạo phòng hoặc thời gian chấm giả.
- Thay đổi trực tiếp trong DB không phát thông báo. Dashboard tự tải lại định kỳ và có nút Làm mới.

## API và phân quyền

Tất cả đường dẫn dưới `/api/v1/workspace`; REST dùng `Authorization: Bearer <JWT>`.

| API | Quyền |
|---|---|
| `GET /rooms`, `GET /rooms/{id}` | Đăng nhập; sinh viên chỉ thấy phòng công khai hoặc đã tham gia, dữ liệu cá nhân được lọc |
| `POST /join` với `{"code":"QX-..."}` | Sinh viên; tạo/khôi phục lượt và thành viên theo JWT |
| `POST /rooms/{id}/attempts` | Sinh viên; vào phòng công khai hoặc xác minh mã phòng riêng |
| `POST /attempts/{id}/submissions` | Sinh viên sở hữu lượt; kiểm tra trạng thái, lịch, thời lượng và mở khóa câu |
| `POST /attempts/{id}/finish` | Sinh viên sở hữu lượt; kết thúc lặp lại an toàn |
| `PUT /submissions/{id}/grade` với `{"score":2.5}` | Giảng viên/admin; kiểm tra điểm tối đa của câu |
| `GET /analytics?room_id=&page=1&page_size=25` | Giảng viên/admin; bảng điểm và thống kê |
| `GET /activities?room_id=&page=1&page_size=25` | Giảng viên/admin; lịch sử nghiệp vụ |
| `GET /realtime/metrics` | Giảng viên/admin; số kết nối và giới hạn của process |
| Tạo/sửa/xóa phòng, `GET /students` | Giảng viên/admin |

Khóa giao dịch PostgreSQL theo cặp phòng/sinh viên ngăn tạo trùng lượt. Ghi bài nộp chỉ khóa riêng
lượt làm và dùng khóa chia sẻ trên phòng, không tuần tự hóa mọi thí sinh bằng `FOR UPDATE` cả phòng.
Trạng thái phòng và lịch được kiểm tra tại máy chủ; hạn nộp là thời điểm sớm hơn giữa giờ đóng phòng
và `bắt đầu lượt + thời lượng`. Lượt hết giờ được hiển thị `expired`; máy chủ từ chối bài nộp trễ.

Không cần tạo bảng, chạy migration hoặc nạp lại `setup.sql`. Sử dụng các cột `status`, `end_at`,
`database_id`, `total_score` đã có ở cuối `backend/sql/setup.sql`. Mỗi phòng gắn một database qua
`practice_rooms.database_id`; adapter tạo/sửa phòng dùng `practice_databases.database_name`.

TIMESTAMP hiện có được hiểu theo `TimeZone` của DB. API trả timestamp có offset; frontend gửi
lịch cấu hình kèm timezone và backend đổi về giờ DB trước khi lưu. Không đổi timezone hoặc chỉnh
lại timestamp cũ trong database.
