# QueryX — giao diện phòng, database và câu hỏi

Giao diện `/workspace` gọi API FastAPI `/api/v1/workspace`, dùng đăng nhập và phân quyền hiện có. Không cần thay đổi schema Supabase để dùng luồng này.

## Khởi động

Dùng `.env` hiện có của nhóm. Từ gốc dự án:

```bash
docker compose up -d sandbox-db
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

Mở http://localhost:5173/workspace. API docs: http://localhost:8000/api/docs. Không nạp lại setup.sql/mockdata.sql trên Supabase đang dùng.

## Tạo DB và câu hỏi

1. Đăng nhập giảng viên/admin, mở **DB & Câu hỏi → Database → Tạo database**.
2. Nhập tên, ghi chú, SQL cấu trúc/dữ liệu bằng editor hoặc tệp `.sql`. **Kiểm tra SQL đầu vào** chạy trên DB tạm; **Tạo database** lưu DB mẫu thật trên PostgreSQL Docker và metadata trên Supabase.
3. Trên thẻ DB bấm **Câu hỏi (N)**. Trong cửa sổ **Xem & chạy SQL** cũng có tab **Câu hỏi** cạnh Bảng & dữ liệu, Chạy SQL, Dung lượng.
4. Bấm **Thêm câu hỏi**, nhập nội dung, điểm, thứ tự, trạng thái và SQL đáp án. DB được cố định theo DB đang mở. **Chạy SQL và dùng kết quả làm đáp án** hiện bảng kết quả; **Lưu câu hỏi** mới ghi câu hỏi lên hệ thống.
5. Câu hỏi nối tiếp được chạy trên bản sao mới của DB mẫu: backend chạy SQL đáp án của các câu đứng trước rồi mới chạy câu hiện tại. DB mẫu thật không bị sửa bởi chạy đáp án.
6. Có thể xem đáp án, sửa hoặc xóa ngay tại danh sách DB. Câu đã có bài nộp được bảo vệ để giữ lịch sử.
7. **Ngân hàng câu hỏi** có tìm kiếm, lọc theo DB và cùng các thao tác thêm/sửa/xóa. Khi thêm từ ngân hàng phải chọn DB trước.

## Phòng và lượt làm

- Form phòng gồm hai bước: thông tin phòng và chọn DB có sẵn. Không tạo DB/soạn câu hỏi trong form phòng. Nút **Quản lý câu hỏi** dẫn tới ngân hàng đã lọc đúng DB.
- Một phòng chọn tối đa một DB. Các phòng dùng cùng DB dùng chung danh sách câu hỏi; thay đổi câu hỏi thông báo cập nhật phòng qua WebSocket. Không đổi DB của phòng đã có lượt làm.
- Có thời lượng là phòng thi; không có thời lượng là luyện tập. Phòng thi cần lịch bắt đầu/kết thúc và thời lượng khi cấu hình.
- Sinh viên nhập mã tại **Vào phòng bằng mã** trên trang Phòng học. Backend xác minh tài khoản qua JWT và clone DB mẫu sang sandbox riêng. Vào lại hoặc tải lại trang tiếp tục lượt đã lưu. SQL chạy thành công được giữ cho các câu tiếp theo; SQL lỗi rollback lần chạy đó.
- **Nộp câu trả lời** tạo bản ghi mới, lưu kết quả chạy đã xác thực và hiện điểm cùng trạng thái đúng/sai ngay. Sinh viên có thể sửa SQL và nộp lại trong khi lượt làm còn mở. Server chặn chạy/nộp trễ hoặc sau khi kết thúc. Sinh viên không xem được SQL đáp án hoặc bài của người khác.
- **Nộp toàn bộ & kết thúc** chốt tổng điểm từ bài nộp mới nhất của mỗi câu, khóa lượt làm và dọn sandbox. Giảng viên theo dõi trực tuyến, đối chiếu bài làm với đáp án và xem **Thống kê kết quả** trong từng phòng. Điểm đang làm bài là điểm tạm tính. Chưa có tiến trình nền tự nộp/dọn tất cả lượt hết giờ.
- Giới hạn WebSocket mặc định là 1.000 kết nối/process và 200 tài khoản trực tuyến/phòng; thao tác sandbox có giới hạn riêng (mặc định 2). Đây là cấu hình bảo vệ, không phải kết quả benchmark. Xem [giới hạn triển khai và cách đo sức tải](workspace-realtime.md).

## Lưu trữ

| Thông tin | Nơi lưu |
|---|---|
| Tên và ghi chú DB | Supabase `practice_databases` |
| Nội dung, SQL đáp án, kết quả, điểm, thứ tự, trạng thái | Supabase `sql_questions`, liên kết DB qua `database_id` |
| Thông tin phòng và DB được chọn | Supabase `practice_rooms.database_id` |
| Lượt làm, tên sandbox, bài nộp | Supabase `practice_attempts`, `submissions` |
| Bảng, cột, dữ liệu DB mẫu và sandbox | PostgreSQL Docker trên máy chủ |

Không lưu SQL khởi tạo vào note/description để thay thế quan hệ DB. Kết quả đáp án dùng JSONB theo schema hiện có nhưng hiển thị dạng bảng trên giao diện.

## Code và API

- `frontend/src/features/content`: danh sách DB, ngân hàng và form soạn câu hỏi dùng chung.
- `frontend/src/features/databases/DatabaseInspector.tsx`: bảng/dữ liệu, SQL, dung lượng và danh sách câu hỏi của DB.
- `frontend/src/features/rooms/RoomEditor.tsx`: modal metadata phòng và chọn DB; phần thân nằm trong `rooms/editor/` (`roomDraft.ts` logic thuần và validate, `useDatabaseTemplates.ts`, `questionSelection.tsx` hộp thoại câu tiên quyết, `RoomInfoStep.tsx`, `RoomDatabaseStep.tsx`, `DatabaseDetailModal.tsx`).
- `frontend/src/features/content/DatabaseEditor.tsx`, `QuestionEditor.tsx`: form soạn DB và câu hỏi.
- `frontend/src/features/practice/StudentWorkspace.tsx`: luồng làm bài; `AttemptPanels.tsx` (khối giao diện), `attemptScore.ts`, `executionReceipts.ts` (lưu biên nhận chạy SQL để nộp lại không phải chạy lại).
- `frontend/src/features/workspace/`: domain dùng chung — `types.ts` (kiểu dữ liệu), `api.ts` (adapter API; payload lưu phòng không chứa câu hỏi), `helpers.ts`, `prerequisites.ts`, `realtime.ts`, `useWorkspace.ts`.
- `backend/app/modules/workspace/repository/`: truy vấn SQL theo mảng (rooms, attempts, bank, databases, definitions, common); `services/` (rooms, attempts, bank, databases): nghiệp vụ; `router.py`: xác thực và sự kiện sau commit.
- `POST /workspace/questions/preview`: chạy đáp án câu mới hoặc đang sửa, hỗ trợ các câu đứng trước.
- `POST /workspace/questions`: tạo câu, bắt buộc `databaseId`. `PUT/DELETE /workspace/questions/{id}`: sửa/xóa.
- `POST/PUT /workspace/rooms`: thông tin phòng và DB đã tồn tại; không nhận danh sách câu hỏi để ghi.

Xem [hướng dẫn DB giáo viên](teacher-databases.md), [flow demo](demo-hung.md) và [realtime](workspace-realtime.md).

## Kiểm tra

```bash
cd frontend
npm run lint
npm test
npm run build
```

```bash
cd backend
uv run ruff check app tests
uv run pytest
```

Kiểm thử tích hợp PostgreSQL cần `WORKSPACE_INTEGRATION=1` và `WORKSPACE_TEST_DATABASE_URL` trỏ tới Docker local. Dùng schema/DB tạm rồi dọn; không trỏ cấu hình kiểm thử này tới Supabase chung.

## Giao diện điều phối thi dành cho giảng viên

Theo mục 3 của `WebService.pdf`, thống kê và xem bài làm nằm trong quản lý phòng thi. Mở **Phòng học → Phòng thi** (`/workspace?type=exam`); không có mục quản lý thi hoặc thống kê riêng trên sidebar. Luồng thao tác:

1. **Phòng thi**: tìm kiếm, lọc trạng thái, tạo phòng thi hoặc mở phòng đã có.
2. **Chuẩn bị phòng**: kiểm tra DB được chọn, bộ câu hỏi, SQL đáp án và lịch phòng. Đây là kiểm tra cấu hình; không thay thế kiểm tra kết nối DB vật lý.
3. **Theo dõi sinh viên** (`/workspace/rooms/:id?view=monitor`): dùng lượt làm và hiện diện thật; tìm kiếm, lọc trạng thái và mở bài làm của một lượt.
4. **Kết quả thi** (`?view=results`): chỉ tính bản nộp mới nhất của mỗi câu trong lượt, phân biệt chưa chấm và điểm 0; ghi rõ điểm tạm tính nếu chưa chấm đủ. Mở **Thống kê phòng** (`/workspace/rooms/:id/statistics`) để xem phân bố điểm, bảng điểm và hoạt động của đúng phòng. Từ bảng điểm mở đúng lượt bài làm sinh viên.
5. **Bài làm & đáp án** (`?view=answers&attempt=:attemptId`): chọn lượt để xem bảng từng câu, điểm và trạng thái. Nút **Xem chi tiết** mở nội dung câu hỏi, SQL sinh viên, kết quả chạy, SQL đáp án và kết quả đáp án. Chỉ đọc bài đã nộp, không thực thi lại SQL.

Các tab này dành cho giảng viên/admin. Chưa có lượt làm sẽ hiện trạng thái chờ dữ liệu; không tạo dữ liệu sinh viên giả. Module sinh viên có thể tiếp tục tích hợp vào `Room.attempts`, `Room.submissions` và sự kiện phòng hiện có. Dữ liệu đang soạn, vi phạm và danh sách chưa vào thi vẫn cần hợp đồng API riêng; giao diện không suy đoán các thông tin đó.

### Tự chấm từ kết quả chạy đã xác thực

Không đổi schema, DB mẫu hoặc đáp án gốc của nhóm. Backend chỉ ghi bài nộp và điểm vào các cột sẵn có của `submissions`/`practice_attempts`; ảnh chụp kết quả chạy nằm riêng tại `backend/storage/executions/` (Docker server: volume `/app/storage`).

1. `POST /attempts/:id/run` thực thi SQL trên sandbox, trả bảng kết quả, `executionError` nếu SQL lỗi và `executionToken` có chữ ký backend. Kết quả không chứa đáp án giảng viên.
2. Frontend giữ kết quả và token theo lượt/câu/SQL, kể cả trong sessionStorage để tiếp tục sau reload. Khi nộp mà chưa có kết quả đúng SQL hiện tại, frontend chạy một lần trước; nếu đã chạy thì không thực thi lại INSERT/CREATE.
3. `POST /attempts/:id/submissions` gửi `questionId`, `query`, `executionToken`. Backend kiểm tra chữ ký, tài khoản, lượt, câu, nội dung SQL, database/schema và hạn làm; không nhận bảng kết quả hoặc điểm do trình duyệt tự khai báo.
4. Backend lấy `expected_result` hiện có của câu hỏi, đối chiếu phía server và lưu `score`/`is_correct`. SQL đã nộp được giữ nguyên. `total_score` được cập nhật từ bản nộp mới nhất của mỗi câu; thống kê cũng dùng các bản mới nhất này.
5. Backend lưu ảnh chụp kết quả/lỗi riêng trên host; API chi tiết phòng trả `executionResult` và `executionError` cho từng bài nộp. Dọn sandbox không xóa ảnh chụp. Xem chi tiết không chạy lại SQL.

Quy tắc: SELECT so sánh tên/thứ tự cột và đa tập dòng, giữ dòng trùng và kiểu giá trị. DDL/DML so sánh cấu trúc/dữ liệu sau chạy đã lưu từ SQL đáp án. Lệnh có RETURNING phải khớp cả bảng trả về và trạng thái database. Khớp nhận toàn bộ điểm; sai hoặc SQL lỗi nhận 0.

Giảng viên phải chạy SQL đáp án trước khi lưu. Không còn giao diện hoặc API chấm tay/sửa điểm. Thiếu đáp án hoặc ảnh chụp không hợp lệ thì báo rõ và yêu cầu chạy/lưu lại, không chạy lại SQL khi chấm và không tự coi là 0.

Cần giữ ổn định `JWT_SECRET_KEY` để token kết quả vẫn hợp lệ sau khi backend khởi động lại. Token kết quả có hạn 7 ngày; backend vẫn kiểm tra lịch phòng/thời lượng khi nộp. Đổi SQL phải chạy lại để lấy token mới. Token sai/hết hạn không tự chạy lại SQL vì có thể tạo tác dụng phụ.

**Backup `backend/storage/executions/` hoặc volume `/app/storage` cùng database quản lý.** Nếu đổi host mà không chuyển thư mục này, điểm/SQL bài nộp vẫn còn trong DB quản lý, nhưng không xem được ảnh chụp kết quả chạy cũ. Bài nộp trước khi có tính năng này cũng không có ảnh chụp; không tự thực thi lại để bù dữ liệu.
