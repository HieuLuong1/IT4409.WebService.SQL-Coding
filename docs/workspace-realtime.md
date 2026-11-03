# WebSocket cho phòng và bài nộp SQL

WebSocket được tích hợp vào module workspace đang đọc/ghi PostgreSQL. Không có server
demo, dữ liệu RAM thay thế database, tài khoản giả hoặc điểm giả. REST vẫn tạo lượt làm
và lưu câu trả lời; WebSocket thông báo sau khi commit thành công.

## Kết nối

| Endpoint | Công dụng |
|---|---|
| `/api/v1/workspace/ws` | Theo dõi thay đổi khi đang xem danh sách phòng, database hoặc câu hỏi |
| `/api/v1/workspace/rooms/{room_id}/ws` | Theo dõi riêng một phòng có trong PostgreSQL |

Mỗi tab workspace mở một kết nối. Chuyển sang trang chi tiết/làm bài sẽ đóng kết nối cũ
và mở kết nối theo phòng đó. Server không gửi sự kiện của phòng khác vào kênh phòng.
Đường dẫn `/api/v1/rooms/ws` cũ vẫn là module mẫu, không dùng cho dữ liệu workspace.

Frontend dùng `VITE_API_BASE_URL` hiện có, tự đổi HTTP/HTTPS thành WS/WSS. Local dùng
Vite proxy `/api` với `ws: true`. Không cần thêm env hoặc thư viện Socket.IO.

## Sự kiện server gửi

Mọi sự kiện có `type`, `roomId` (chuỗi hoặc null), `occurredAt` (ISO UTC), `data`.

| `type` | Khi nào | `data` |
|---|---|---|
| `workspace_ready` | Kết nối kênh danh sách hoặc yêu cầu đồng bộ | null; client tải danh sách mới qua REST |
| `room_snapshot` | Kết nối/kết nối lại kênh phòng hoặc yêu cầu đồng bộ | Room đọc từ PostgreSQL, gồm `attempts` và `submissions` |
| `room_created` | Tạo phòng thành công | null |
| `room_updated` | Sửa phòng/câu hỏi/schema hoặc trạng thái phòng thành công | null |
| `room_deleted` | Xóa phòng thành công | null |
| `attempt_started` | API vào phòng đã commit lượt làm | `id`, `roomId`, `userId` của lượt làm |
| `submission_created` | API nộp câu trả lời đã commit | `submissionId`, `attemptId`, `questionId`, `userId` |
| `pong` | Nhận ping | null |
| `error` | Tin nhắn sai hoặc không lấy được snapshot | Object có `message` |

Các sự kiện thay đổi chỉ báo rằng dữ liệu đã thay đổi, không phải lệnh ghi đè toàn bộ
trạng thái phía client. Client lấy dữ liệu mới qua REST; các lần tải được gộp và chạy
tuần tự, có lượt tải tiếp theo nếu xuất hiện sự kiện trong lúc GET đang chạy. Snapshot
được dùng để cập nhật phòng và tiếp tục đối chiếu với REST để tránh snapshot đang đọc
ghi đè một commit mới hơn.

Các client chỉ nhận dữ liệu đã commit. API bị từ chối/rollback không phát thông báo
thành công. Lỗi phát thông báo không biến bài đã lưu thành lỗi nộp; client kết nối lại
sẽ đọc trạng thái thực từ database. Cơ chế này không phải hàng đợi sự kiện bền vững.
Việc phát chạy bằng background task sau response, để kết nối chậm của client khác
không giữ lại response nộp bài của sinh viên.

## Tin nhắn client gửi

- `{"type":"ping"}`: nhận `pong`; hook gửi mỗi 20 giây, thiếu phản hồi sau 10 giây sẽ
  đóng kết nối và thử nối lại.
- `{"type":"sync"}`: xin snapshot mới của phòng, hoặc nhận `workspace_ready` để tải
  lại danh sách.

Không gửi `join_room`/`submit` để ghi dữ liệu qua socket. Dùng API hiện có:

- `POST /api/v1/workspace/rooms/{room_id}/attempts`.
- `POST /api/v1/workspace/attempts/{attempt_id}/submissions`.

Hook tự kết nối lại với thời gian chờ 1, 2, 4, 8, tối đa 15 giây; khi trình duyệt có
mạng lại hoặc quay lại tab, nó cũng yêu cầu đồng bộ. Reconnect không tạo thêm lượt làm
hoặc gửi lại bài nộp. Bản nháp và lượt làm trong component đang mở không bị reset.

Origin không được cho phép bị từ chối ngay lúc handshake (HTTP 403). Sau khi kết nối,
phòng không tồn tại dùng close code 4404; lỗi database tạm thời dùng 1013 để client thử
lại. Tin nhắn không hợp lệ trả `error`; payload quá 4096 ký tự đóng với 1009, frame nhị
phân đóng với 1003. Các close code từ chối cố định 1008/1009/4401/4403/4404 không được
retry liên tục. Trình duyệt không cung cấp HTTP status của handshake thất bại cho
JavaScript; cần kiểm tra URL và `CORS_ORIGINS` nếu kết nối liên tục bị từ chối.

## Dữ liệu và giao diện

REST Room bổ sung `attempts`: ID lượt/phòng/sinh viên, tên sinh viên, ID database,
thời điểm bắt đầu, số bài nộp và thời điểm nộp gần nhất. Response nộp câu trả lời bổ sung
`roomId`, giữ nguyên `id` và `message`.

Trang chi tiết phòng hiển thị các lượt làm thực và lịch sử bài nộp; chúng tự cập nhật
khi client khác vào phòng hoặc nộp câu trả lời. Đây là dữ liệu đã lưu, không phải trạng
thái online: một lượt làm không chứng minh sinh viên vẫn đang mở trình duyệt. Nộp một
câu trả lời cũng không có nghĩa đã kết thúc cả bài thi.

## Ranh giới tích hợp

- Chưa có module xác thực/phân quyền. WebSocket tuân theo phạm vi truy cập hiện tại của
  REST workspace, kiểm tra Origin nhưng không coi Origin hay `userId` là xác thực.
  Khi tích hợp module auth, phải bảo vệ cả REST lẫn socket theo cùng quyền truy cập;
  không được coi bản hiện tại là hệ thống thi công khai đã có phân quyền.
- Không thực thi/chấm SQL, đếm vi phạm, tự kết thúc bài thi hoặc thay đổi schema SQL.
- Chỉ chạy một process/worker backend: hub lưu kết nối trong bộ nhớ. Nhiều worker hoặc
  nhiều instance cần bus phát sự kiện chung trước khi triển khai.
- Thay đổi dữ liệu trực tiếp bằng SQL/Supabase dashboard không tự phát sự kiện; thông
  báo hiện được phát từ các API ghi của workspace. Kết nối lại/`sync` vẫn đọc dữ liệu DB.
- Không cần chạy migration hay nạp lại `setup.sql`/`mockdata.sql` cho thay đổi này.
