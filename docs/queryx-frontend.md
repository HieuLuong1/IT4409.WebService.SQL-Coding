# QueryX — tích hợp database hiện có

Giao diện `/workspace` dùng API FastAPI và PostgreSQL cho dữ liệu nghiệp vụ hiện có.
Không thêm phòng hoặc bài nộp giả. Không sửa `backend/sql/*.sql`, không thêm cột/migration.
Các trường nghiệp vụ chưa có trong database được soạn dưới dạng **bản thiết kế trên máy này**
trong localStorage, tách riêng khỏi payload API. Không tự nhập dữ liệu local cũ vào database.

## Chạy

Cần `.env` ở gốc cho Docker và `backend/.env` chứa DATABASE_URL. PostgreSQL chính đã được
nạp setup.sql và mockdata.sql; không nạp lại các script nếu đã có bảng/dữ liệu.

Tại gốc:

```bash
docker compose up -d --wait
```

Terminal backend:

```bash
cd backend
uv sync --locked
uv run fastapi dev app/main.py
```

Terminal frontend:

```bash
cd frontend
npm ci
npm run dev
```

Mở http://localhost:5173/workspace. API docs: http://localhost:8000/api/docs.
Không chạy Alembic autogenerate/upgrade để tạo bộ bảng này: ORM mẫu cũ chưa đại diện
cho toàn bộ schema SQL mà nhóm cung cấp.

## Ánh xạ giao diện

| Phần | Bảng |
|---|---|
| Tạo/sửa/xóa phòng, trạng thái, lịch, công khai/riêng tư | practice_rooms |
| Tên schema và ghi chú | practice_databases |
| Nội dung, SQL đáp án, JSON kết quả, điểm, thứ tự, mở khóa | sql_questions |
| Tài khoản sinh viên đã xác thực | students, users, JWT |
| Tham gia phòng và bắt đầu lượt | practice_room_members, practice_attempts |
| Nộp SQL, xem lịch sử | submissions |

Một phòng gắn một database qua practice_rooms.database_id theo schema hiện tại. Lưu phòng và
các bản ghi con trong cùng transaction; lỗi sẽ rollback toàn bộ. Không xóa phòng đã có
lượt làm. Câu đã có bài nộp không được xóa hoặc đổi nội dung, đáp án, điểm. Schema đã gắn
với lượt làm không được xóa hoặc đổi tên. Không cung cấp API sửa bài nộp.

## Thử luồng

1. Trang chủ đọc hai phòng từ dữ liệu mẫu SQL.
2. Chọn Luyện tập/Phòng thi. Nhập chủ đề, người tạo vào bản thiết kế; nhập tên, mã,
   mô tả, quyền truy cập, trạng thái vào dữ liệu phòng. Với chế độ thi, form bắt buộc
   thời lượng, giờ bắt đầu và kết thúc. Nhãn loại phòng không được suy ra từ lịch/tên.
3. Khai báo schema, ghi chú. Nhập hoặc tải .sql cho cấu trúc và dữ liệu mẫu (tối đa 500 KB/tệp).
   SQL này là bản thiết kế, không được thực thi hoặc tải lên API.
4. Khai báo số câu dự kiến nếu cần, thêm nội dung, SQL đáp án, điểm, thứ tự, mở khóa.
   Có nút chuyển câu lên/xuống. Số câu dự kiến phải khớp danh sách khi lưu. Kết quả mong
   đợi có thể nhập JSON; nút Chạy đáp án đang vô hiệu hóa vì chưa có API thực thi.
5. Lưu rồi tải lại: phần hỗ trợ được đọc từ PostgreSQL; loại phòng, chủ đề, người tạo và
   SQL khởi tạo được đọc từ bản thiết kế trên chính trình duyệt này. Có nút Xuất bản thiết kế
   (JSON) để lưu lại/gửi nhóm, không phải thao tác xuất bản phòng lên hệ thống khác.
6. Sinh viên đăng nhập tài khoản riêng, nhập mã tại Vào phòng bằng mã trên trang danh sách.
   Hệ thống lấy danh tính từ JWT; tải lại trang tiếp tục lượt đã có.
7. Nhập SQL và bấm Nộp câu trả lời. Bài mới có is_correct=NULL, score=NULL,
   hiển thị Chưa chấm; dữ liệu mẫu có điểm/đúng sai được hiển thị nguyên kết quả đã lưu.
8. Chọn Kết thúc bài để khóa nộp thêm. Giảng viên xem/chấm bài trong chi tiết phòng,
   xem Điểm & Hoạt động để theo dõi kết quả và hiện diện. Tạm dừng/đóng chặn lượt mới và nộp bài;
   sinh viên đã tham gia vẫn có thể mở lại để xem kết quả.

## Những phần chưa tích hợp

WebSocket đã tích hợp vào luồng workspace thật: xem [workspace-realtime.md](workspace-realtime.md)
cho endpoint, sự kiện, reconnect và giới hạn triển khai. Trang chi tiết phòng cập nhật
lượt làm/bài nộp trực tiếp sau khi API ghi PostgreSQL thành công.

- Chưa có room_type, chủ đề, người tạo hoặc SQL khởi tạo trong database. Các trường này
  nằm ở bản thiết kế local `queryx.room-designs.v1`; luôn có nhãn chưa đồng bộ máy chủ.
  Trang /workspace/practice và /workspace/exams lọc theo bản thiết kế đó. Phòng từ database
  chưa được người dùng phân loại vẫn nằm ở Tất cả phòng, không tự gán theo tên/thời lượng.
- SQL nhập/upload chỉ hiển thị lại nguyên văn, không sinh dữ liệu truy vấn giả. Có thể xem
  trong trang database và chi tiết phòng. Chưa tạo schema sandbox hoặc xem dữ liệu bảng thật.
- Bản thiết kế không đồng bộ giữa các máy/trình duyệt. Xóa dữ liệu trình duyệt sẽ mất bản
  thiết kế. Nếu localStorage đầy/bị chặn, UI cảnh báo và giữ bản thiết kế trong phiên để xuất file.
  Phần dữ liệu đã lưu PostgreSQL không bị ảnh hưởng.
- Chưa thực thi/chấm SQL tự động. Giảng viên chấm điểm thủ công; SQL đáp án và expected_result
  được lưu nguyên trạng và không gửi cho sinh viên.
- Lịch/thời lượng được kiểm tra khi tham gia/nộp; máy chủ chặn bài trễ hoặc đã kết thúc.
  Chưa có tiến trình tự nộp tất cả lượt hoặc đếm vi phạm.
  unlock là trạng thái chung của câu hỏi, chưa có mở khóa riêng theo tiến trình sinh viên.
- REST và WebSocket workspace yêu cầu JWT, quản lý/chấm điểm/thống kê dành cho giảng viên/admin;
  sinh viên chỉ xem bài của mình và tham gia phòng riêng bằng mã. Hướng dẫn giới hạn và đo sức tải
  nằm trong [workspace-realtime.md](workspace-realtime.md).
- Công cụ demo Docker cũ đã được gỡ khỏi frontend và backend. API/ORM /api/v1/rooms cũ
  vẫn là module mẫu từ codebase ban đầu, không đại diện cho bộ bảng mới.

## Code và API

Backend: `backend/app/modules/workspace/{schemas,service,router}.py`. SQL có tham số qua
SQLAlchemy Session, không tạo metadata/migration. Frontend: `features/rooms/model.ts` là
adapter API; `layouts/QueryXLayout.tsx` quản lý tải và cập nhật dữ liệu. Các màn hình vẫn chia
ở features/rooms, practice, exams, databases, questions. Icon/CSS nằm ở components và layouts.
`features/rooms/design.ts` quản lý bản thiết kế riêng; `SqlSourceEditor.tsx` đọc tệp .sql;
`DatabaseDesignPreview.tsx` hiển thị SQL chưa thực thi. `roomPayload` chỉ gửi các trường được
backend hỗ trợ, không gói bản thiết kế vào note/description hay cột khác để lách schema.

Prefix `/api/v1/workspace`:

- GET /rooms, GET /rooms/{id}
- POST /rooms, PUT /rooms/{id}, DELETE /rooms/{id}
- GET /students (không trả password_hash)
- POST /rooms/{id}/attempts: userId, databaseId, code
- POST /attempts/{id}/submissions: userId, questionId, query

## Kiểm thử

```bash
cd frontend
npm run lint
npm test
npm run build
```

```bash
cd backend
uv run ruff check .
uv run pytest
WORKSPACE_INTEGRATION=1 uv run pytest tests/test_workspace.py -v
```

Test tích hợp đọc DATABASE_URL từ backend/.env hoặc WORKSPACE_TEST_DATABASE_URL. Dùng
schema tạm trong transaction rồi rollback, không đổi dữ liệu public. Chỉ chạy test này ở local.
Stash giao diện gốc vẫn giữ nguyên; nhánh tích hợp là xhung-db-integration. Không commit/push.
