# Quản lý database thực hành dành cho giáo viên

Phạm vi: tạo DB, tạo bảng/nạp dữ liệu, khám phá cấu trúc, xem dữ liệu phân trang và đo dung lượng trên PostgreSQL Docker. Không thay schema Supabase, không thay quy tắc thi/chấm điểm, không bổ sung SQL Question trong đợt này.

## Chạy và demo

1. Bật PostgreSQL local: `docker compose up -d sandbox-db`.
2. Backend: `cd backend && uv sync`, sau đó `uv run fastapi dev app/main.py`.
3. Frontend: `cd frontend && npm install && npm run dev`.
4. Đăng nhập giảng viên, mở **DB & Câu hỏi → Tạo database**. Để trống DDL/seed nếu muốn DB rỗng; hoặc nhập/file SQL tạo bảng và dữ liệu.
5. **Kiểm tra SQL đầu vào** chạy trong DB tạm, tự dọn. **Tạo database** mới tạo DB vật lý và lưu metadata. Tên trùng không bị ghi đè.
6. Mở **Xem & chạy SQL**. Ba tab dùng chung font, nút, màu và bố cục modal hiện tại:
   - **Bảng & dữ liệu**: danh sách bảng theo schema, cột/kiểu/NULL/default, khóa/ràng buộc, index; dữ liệu 10 dòng/trang, có nút Trước/Tiếp.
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

SQL local dùng cùng cấu trúc mới trên main: sql_questions liên kết trực tiếp với practice_databases qua database_id, không có room_id. Phòng chưa cố định đề hiển thị ngân hàng của DB đang sử dụng. Phòng thi đã cố định đọc bản câu hỏi và đáp án riêng trong `sql_question_in_rooms.origin_question`. Lưu/xóa phòng không xóa câu hỏi khỏi ngân hàng. Câu hỏi nộp được kiểm tra theo DB đã ghi trong lượt làm. Không đổi DB của phòng đã có lượt làm để tránh thay đổi lịch sử. Không chạy setup/mockdata này lên Supabase đang dùng.


## Quản lý câu hỏi theo database

- Vào **DB & Câu hỏi → Database**, chọn **Câu hỏi (N)** trên DB cần thao tác. Cửa sổ chi tiết DB cũng có mục **Câu hỏi** cạnh Bảng & dữ liệu, Chạy SQL, Dung lượng.
- Bấm **Thêm câu hỏi**, nhập nội dung, điểm, thứ tự, trạng thái mở/khóa và SQL đáp án. DB được cố định theo DB đang mở. Ngân hàng câu hỏi cũng có nút thêm và bộ lọc DB; khi tạo tại đây phải chọn DB trước.
- **Chạy SQL và dùng kết quả làm đáp án** chạy trên bản sao tạm của DB mẫu, thực thi các đáp án đứng trước theo thứ tự để hỗ trợ bài CREATE/INSERT/SELECT nối tiếp. DB mẫu không bị thay đổi. Câu mới chỉ được lưu khi bấm **Lưu câu hỏi**.
- Xem đáp án, chỉnh sửa và khóa/mở ngay trong danh sách. Có thể sửa câu đã dùng trong phòng thi vì phòng giữ bản riêng. Không còn nút Xóa: dùng Khóa/Mở khóa (`sql_questions.unlock`). Câu khóa vẫn hiện trong ngân hàng để chỉnh sửa/mở lại, nhưng không được đưa vào bản đề của lượt mới. Các lượt đã lưu đề không bị đổi trạng thái, nội dung hay thang điểm. Lượt cũ chưa có bản đề vẫn cần đối chiếu trước khi thay đổi ngân hàng.
- Form phòng gồm thông tin phòng, chọn DB và tích chọn câu hỏi đang mở cho phòng thi. Không tạo DB, soạn hay chỉnh sửa câu hỏi tại phòng; liên kết Ngân hàng câu hỏi chuyển sang tab DB & Câu hỏi đã lọc đúng DB. Trong phòng chỉ xem đề/đáp án đã lưu. API gán câu (`/questions/{id}/use`) cũng từ chối nếu phòng thi đã cố định đề hoặc có lượt làm. Thêm/sửa câu hỏi chỉ cập nhật phòng chưa cố định đề và ngân hàng luyện tập hiện tại; không ghi đè đề đã giao của phòng thi.
- Giữ nguyên schema chung: câu hỏi lưu trong `sql_questions.database_id`, metadata DB trong `practice_databases`; cấu trúc và dữ liệu bảng vẫn nằm ở PostgreSQL Docker. Không cần migration hoặc chạy SQL thiết lập lên Supabase.


## Đề thi cố định theo phòng, không đổi schema

- Với phòng mới có chọn câu, khi lưu phòng sẽ chốt các câu đã tích thành JSON có nhãn `exam.question.v1` trong `origin_question` hiện có. Các phòng/client cũ chưa truyền lựa chọn vẫn giữ luồng tương thích cố định đề khi lượt thi đầu tiên bắt đầu. Bản lưu chứa nội dung, SQL đáp án, kết quả chuẩn (bao gồm dấu vân tay bảng/trạng thái DB), điểm, thứ tự, trạng thái mở câu và ID nguồn.
- Mọi sinh viên cùng phòng dùng cùng bản này. Phòng A có thể giữ V1, phòng B bắt đầu sau khi sửa ngân hàng giữ V2. Nhãn định dạng `exam.question.v1` là phiên bản cấu trúc JSON, không phải số lần giảng viên chỉnh sửa.
- Hiển thị câu hỏi, quyền làm câu, đáp án khi nộp, điểm quy đổi, thống kê và thứ tự câu trong lịch sử hoạt động đều đọc bản theo phòng. Sửa hoặc thêm câu trong ngân hàng không làm thay đổi các mục này của phòng đã cố định.
- Không ghi đè bản đầy đủ khi xác nhận lại. Các bản `origin_question` cũ chỉ có chữ hoặc phòng có lượt thi nhưng chưa lưu đề được đánh dấu cần kiểm tra. Giảng viên phải đối chiếu và xác nhận trong phòng trước khi sửa ngân hàng hoặc tiếp tục chấm bài. Xác nhận giữ nội dung gốc đã lưu và dùng đáp án/thang điểm hiện tại; không thể tự khôi phục đáp án đã mất.
- Khóa theo DB bảo đảm thao tác lưu bản đề đầu tiên và chỉnh sửa ngân hàng không xen kẽ. Snapshot cùng lượt làm nằm trong transaction; tạo sandbox hoặc kiểm tra đề lỗi sẽ rollback bản đề mới.
- Mọi câu hỏi được giữ trong DB. API `PUT /questions/{id}/availability` nhận `unlock: true/false`; API DELETE cũ cũng chỉ khóa mềm, không xóa hoặc ẩn câu khỏi ngân hàng. Những bản ghi đã lưu trữ theo định dạng `archived.question.v1` trước đây được hiển thị như câu khóa, lấy lại đáp án gốc và có thể mở lại. Các lượt luyện tập đã có bản đề riêng như mô tả bên dưới. Chưa bổ sung bản lưu dữ liệu mẫu V1/V2/V3. Nếu dữ liệu DB mẫu bị thay đổi, kiểm tra `templateDigest` vẫn chặn lượt mới có dữ liệu không khớp đáp án.


## Bản đề bất biến cho từng lượt luyện tập

- Cùng trường `origin_question`, phòng luyện tập lưu JSON định dạng `practice.question.v1`; khóa `attempts` chứa bản câu hỏi đầy đủ theo `attempt_id`. Không thêm bảng/cột, không phụ thuộc file lưu trữ ngoài DB. Thời điểm nhận đề là `practice_attempts.start_at`.
- Bắt đầu lượt mới: lấy ngân hàng hiện tại dưới khóa DB, lưu bản đề cùng transaction tạo lượt, rồi clone sandbox. Lượt đang làm hoặc đã nộp không ghi đè; lượt mới của cùng sinh viên có thể nhận đề mới.
- Khi ngân hàng thêm/sửa/khóa, câu đã dùng được giữ làm bản ghi liên kết. Các khóa JSON của lượt cũ vẫn giữ nguyên. Khóa chỉ loại câu khỏi đề của lượt mới, không ẩn khỏi ngân hàng.
- API lượt làm trả `questions` và `definitionSaved`; sinh viên chỉ nhận đề bài/thang điểm, không nhận SQL đáp án hay kết quả chuẩn. API chi tiết phòng cho giảng viên nhận đề riêng của từng lượt trong `attempts[].questions` để xem lại bài.
- Chạy SQL, lưu/nộp, chấm điểm, thống kê, lịch sử hoạt động và giao diện bài làm đều đọc đề theo lượt. Thang điểm của lượt trước không đổi khi ngân hàng hoặc lượt sau có số câu/điểm khác.
- Lượt cũ không có bản đề được đánh dấu `unverified`; không tự coi ngân hàng hiện tại là đề lịch sử và không tự ghi đè lịch sử. Những câu còn liên quan lượt luyện tập chưa có bản đề được bảo vệ trước thao tác sửa/xóa.


### Xác nhận lượt luyện tập cũ

`POST /api/v1/workspace/attempts/{attempt_id}/definition/confirm` chỉ dành cho giảng viên/admin. Sau khi người quản lý đối chiếu và đồng ý, endpoint chốt bộ câu hỏi/đáp án hiện tại cho lượt luyện tập chưa lưu đề. Bản được xác nhận có `_definitionSource=legacy_confirmed_current` và `_definitionConfirmedAt`, không được trình bày như bản đã chụp tại thời điểm bắt đầu. Không sửa SQL đã nộp, điểm, trạng thái hoặc thời gian lượt làm; không tự chấm lại. Gọi lại không ghi đè bản đã lưu. Từ đó việc sửa/xóa ngân hàng không ảnh hưởng bản này. Bộ đề rỗng hoặc thiếu đáp án hợp lệ vẫn không thể xác nhận.


## Chọn câu cho từng phòng thi và xử lý thao tác đồng thời

- Bước Database của phòng thi chỉ hiện câu đang mở. Tích các câu cần dùng, xem số câu và tổng điểm; câu khóa không xuất hiện trong danh sách chọn mới. Phòng đã lưu đề chỉ hiển thị bản đã lưu, các checkbox và chọn DB bị khóa.
- Frontend gửi `questionIds` và `questionRevisions` khi lưu phòng. Backend lấy nội dung/đáp án/điểm thật từ ngân hàng, không nhận bản câu hỏi do client tự tạo. Kiểm tra ID trùng, sai DB, câu bị khóa hoặc phiên bản đã đổi; lỗi không tạo phòng dở dang.
- Backend chạy thử lần lượt đáp án của đúng tập câu đã chọn trên các bản sao tạm. Câu thiếu điều kiện/câu phụ thuộc hoặc không còn khớp kết quả chuẩn sẽ chặn lưu. DB gốc không bị chạy SQL kiểm tra.
- Lưu phòng và bản đề trong cùng transaction, dùng khóa theo DB với các thao tác sửa/khóa ngân hàng. Hai giảng viên có thể chọn hai tập câu khác nhau từ cùng DB; lưu phòng không đổi trạng thái câu trong ngân hàng.
- API ngân hàng trả `revision` được tính từ nội dung, đáp án, điểm, thứ tự và trạng thái. Giao diện gửi lại revision khi sửa hoặc khóa/mở; dữ liệu cũ bị từ chối HTTP 409, không ghi đè thay đổi của người khác. Các client cũ chưa gửi revision vẫn được hỗ trợ tương thích.

## Chủ sở hữu database — đã bật phân quyền backend và giao diện

Ngày 09/12/2026 đã chạy script `backend/sql/migrations/20261209_database_created_by.sql` lên DB quản lý chung: thêm `practice_databases.created_by` kiểu integer nullable, khóa ngoại tới `users.user_id` với ON DELETE SET NULL và index. 12 DB hiện có giữ nguyên metadata; sau khi thêm cột để NULL, đã được gán cho tài khoản giảng viên `hung.test` (user_id=7) theo xác nhận của người dùng ngày 09/12/2026. `setup.sql` đã đồng bộ để dựng DB mới. Backend và giao diện đã áp dụng quyền chỉ-chủ-DB như bảng bên dưới.

| Thao tác | Chủ DB | Giảng viên khác |
|---|---|---|
| Xem DB/câu hỏi đang chia sẻ, chọn câu vào phòng của mình | Có | Có |
| Thêm/sửa câu, khóa/mở câu trong ngân hàng | Có | Không |
| Sửa ghi chú DB, chạy DDL/DML trên DB mẫu, khởi tạo DB | Có | Không |
| Chỉnh bản đề đã cố định của một phòng | Không | Không |

Backend tự lấy `created_by` từ tài khoản đăng nhập khi tạo DB; không tin giá trị chủ sở hữu do client gửi. Kiểm tra quyền qua database_id thực của câu hỏi trên mọi endpoint ghi, không chỉ ẩn nút frontend; kiểm tra cả API DELETE tương thích (khóa mềm). Khi ghi, khóa hàng DB bằng FOR NO KEY UPDATE để không đổi chủ giữa lúc kiểm tra quyền và cập nhật. API trả `canEdit` và tên chủ DB để giao diện hiển thị đúng quyền. Việc chạy thử trên bản sao tạm có thể tiếp tục cho giảng viên khác, vì không sửa DB gốc.

DB cũ không có bằng chứng ai tạo: để NULL và nhờ admin/nhóm gán chủ sau khi đối chiếu; không tự gán cho người mở DB hoặc sửa đầu tiên. Không có ngoại lệ tự động cho admin: nếu không phải chủ DB thì cũng bị chặn ghi. Chuyển chủ cần một luồng quản trị riêng, chưa được bổ sung. Không dùng `note` hoặc tên DB để xác định quyền.

Quyền sở hữu ngăn giảng viên khác sửa ngân hàng, còn revision vẫn cần để ngăn hai tab của cùng chủ DB hoặc thao tác quản trị ghi đè nhau. Backend đã ghi created_by từ tài khoản đăng nhập khi tạo DB, trả creatorName/creatorUsername bằng JOIN tài khoản và hiển thị Người tạo ở danh sách/chi tiết DB và bước chọn DB. Không lưu bản sao tên trong practice_databases. Các DB cũ đã gán cho hung.test theo xác nhận. API trả canEdit theo người đăng nhập. Chỉ chủ DB được tạo/sửa/khóa/mở câu, sửa ghi chú, chạy SQL nguồn hoặc khởi tạo DB. DB chưa gán chủ được bảo vệ, không ai tự nhận quyền bằng cách mở DB. Giảng viên khác vẫn được xem cấu trúc/dữ liệu/đáp án, chạy thử trên bản sao tạm và tích câu đang mở vào phòng riêng.


## Đáp án cũ có số thập phân lưu thành chuỗi

Một số ngân hàng cũ lưu giá trị PostgreSQL numeric thành chuỗi JSON (ví dụ `"12.50"`) mà chưa có `tableDigest` giữ kiểu dữ liệu. Khi kiểm tra SQL đáp án để chọn đề, backend đối chiếu toàn bộ bảng đã tuần tự hóa bằng `displayTableDigest`/`displayNamedTableDigest` cho riêng định dạng cũ, bao gồm số dòng và số lần lặp, không chỉ 10 dòng xem trước. Nếu khớp, bản đề mới lưu lại kết quả chạy thật cùng typed digest và database state. Không cập nhật ngân hàng, không sửa bản đề hoặc điểm lịch sử. Đáp án đã có typed digest vẫn kiểm tra nghiêm ngặt, không dùng nhánh tương thích này.

Hàm chấm SQL sinh viên không dùng display digest; numeric và text vẫn phân biệt. Việc thiếu câu phụ thuộc, sai giá trị/cột/số dòng hoặc SQL thay đổi DB trái đáp án vẫn bị từ chối. Nếu SQL đáp án thật sự khác kết quả đã lưu, thông báo chỉ rõ cần kiểm tra dữ liệu mẫu, đáp án và phụ thuộc.

## Câu tiên quyết khi soạn câu hỏi và chọn đề

Migration `backend/sql/migrations/20261209_question_dependencies.sql` thêm bảng `sql_question_dependencies`. Giữ `is_required` và `dependency_status` để tương thích dữ liệu cũ; chúng không khóa lựa chọn hoặc yêu cầu một quy trình rà soát riêng.

- Khai báo quan hệ theo ID câu hỏi thật, cùng database và theo thứ tự ngân hàng. Backend kiểm tra self-dependency, trùng lặp, chu trình, câu bị khóa và đáp án không hợp lệ.
- Khi chọn câu có tiên quyết, popup hiển thị toàn bộ chuỗi cần thiết, kể cả đã chọn đủ. Khi bỏ câu làm ảnh hưởng nhóm phụ thuộc, popup cho giữ nguyên hoặc bỏ cả nhóm. Không có bước rà soát ngân hàng trước khi chọn/lưu đề.
- Khi soạn câu mới hoặc sửa SQL/ngữ cảnh, chạy SQL đáp án trên clone thiết lập từ tiên quyết. Backend ký biên nhận 30 phút gắn với người chạy, SQL, thứ tự và revision các tiên quyết, dùng kết quả đã ký khi lưu.
- Chọn đề chỉ tải danh sách nhẹ theo database. Lưu đề kiểm tra quan hệ/revision và giữ nguyên đáp án ngân hàng; không chạy lại SQL, không tự suy diễn quan hệ từ cờ cũ.
- Snapshot mới lưu các ID tiên quyết và thứ tự riêng trong JSON origin_question. Snapshot lịch sử không đổi. Cách chấm sinh viên và sandbox liên hoàn giữ nguyên.
- Chưa tự phân tích SQL để gợi ý quan hệ hoặc kiểm thử tự động toàn bộ tổ hợp câu hỏi. Backend bảo đảm các quan hệ đã khai báo; tác động SQL chưa khai báo không được tự suy ra.
- Bộ mẫu retail_required_demo: câu 2 cần 1; câu 3 cần 2; câu 4/5/6 cần 3. Không áp dụng quan hệ này cho database khác.

Rollback không DROP dữ liệu cạnh hoặc tự khôi phục đáp án/snapshot.

## Thay bộ đề trước lượt làm đầu tiên

Lưu phòng tạo snapshot, nhưng chỉ có lượt làm thực tế mới khóa lựa chọn database/câu hỏi. Khi phòng chưa có lượt làm, giảng viên được đổi database hoặc chọn lại câu hỏi; backend kiểm tra dependency/revision rồi thay snapshot trong cùng transaction. Giữ nguyên snapshot khi chỉ cập nhật metadata qua request không thay lựa chọn. Sau lượt làm đầu tiên, không thay database, loại phòng hoặc bộ câu hỏi.

Backend khóa độc quyền dòng phòng trước khi kiểm tra lượt làm; join dùng khóa chia sẻ trên cùng dòng. Vì vậy thao tác lưu và lượt vào đầu tiên không thể đồng thời thay/chụp hai bộ đề khác nhau.

## Số câu giữa ngân hàng, form chọn đề và danh sách phòng

Giữ số câu gốc khi chọn subset: chọn 1,2,3,5 thì phòng cũng hiển thị 1,2,3,5. Snapshot mới không đánh lại số liên tục. Với snapshot đã có source_question_order, API đọc số đã chụp này; nếu snapshot cũ thiếu thì dùng question_order trong chính snapshot, không lấy số từ ngân hàng hiện tại. Không cập nhật nội dung/điểm/bài nộp lịch sử.
