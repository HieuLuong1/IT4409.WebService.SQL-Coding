# Mô tả các thực thể và thuộc tính của cơ sở dữ liệu

Tài liệu này mô tả ý nghĩa nghiệp vụ của các bảng và thuộc tính trong hệ thống hỗ trợ học lý thuyết, ôn tập, thực hành SQL và quản lý lượt làm bài.

## Quy ước

| Ký hiệu | Ý nghĩa |
|---|---|
| PK (Primary Key) | Khóa chính, định danh duy nhất một bản ghi. |
| FK (Foreign Key) | Khóa ngoại, tham chiếu đến bản ghi ở bảng khác. |
| UK (Unique) | Giá trị không được trùng lặp. |
| NOT NULL | Bắt buộc có giá trị. |
| DEFAULT | Giá trị mặc định khi không cung cấp dữ liệu. |
| SERIAL | Kiểu số nguyên tự tăng trong PostgreSQL. |
| JSONB | Dữ liệu JSON được lưu theo định dạng hỗ trợ truy vấn của PostgreSQL. |
| TIMESTAMP | Ngày và giờ, không kèm thông tin múi giờ. |

## 1. Hệ thống người dùng và phân quyền

### 1.1. `roles` — Vai trò người dùng

Lưu danh sách các vai trò được phép sử dụng hệ thống. Mỗi tài khoản được gán một vai trò thông qua `role_id`.

| Thuộc tính | Kiểu dữ liệu | Ràng buộc | Ý nghĩa |
|---|---|---|---|
| `role_id` | `SERIAL` | PK | Mã định danh duy nhất của vai trò. |
| `role_name` | `VARCHAR(50)` | NOT NULL, UNIQUE | Tên vai trò, ví dụ: `admin`, `teacher`, `student`. |
| `note` | `TEXT` | — | Mô tả hoặc ghi chú về vai trò và phạm vi quyền hạn. |

### 1.2. `users` — Tài khoản người dùng

Lưu thông tin đăng nhập chung của tất cả người dùng. Thông tin riêng của giảng viên và sinh viên được lưu ở các bảng subtype tương ứng.

| Thuộc tính | Kiểu dữ liệu | Ràng buộc | Ý nghĩa |
|---|---|---|---|
| `user_id` | `SERIAL` | PK | Mã định danh duy nhất của tài khoản. |
| `username` | `VARCHAR(100)` | NOT NULL, UNIQUE | Tên đăng nhập của người dùng. |
| `password_hash` | `VARCHAR(255)` | NOT NULL | Mật khẩu đã được băm; không lưu mật khẩu dạng văn bản thuần. |
| `role_id` | `INT` | NOT NULL, FK → `roles.role_id` | Vai trò được gán cho tài khoản. |
| `created_at` | `TIMESTAMP` | DEFAULT `CURRENT_TIMESTAMP` | Thời điểm tài khoản được tạo. |

### 1.3. `teachers` — Thông tin giảng viên

Là thực thể con (subtype) của `users`, lưu các thông tin riêng dành cho tài khoản giảng viên. `teacher_id` đồng thời là khóa chính và khóa ngoại tham chiếu đến `users.user_id`.

| Thuộc tính | Kiểu dữ liệu | Ràng buộc | Ý nghĩa |
|---|---|---|---|
| `teacher_id` | `INT` | PK, FK → `users.user_id` | Mã giảng viên; đồng thời xác định tài khoản người dùng tương ứng. |
| `identity_id` | `VARCHAR(50)` | UNIQUE | Mã định danh cá nhân hoặc mã giấy tờ định danh của giảng viên. |
| `fullname` | `VARCHAR(150)` | NOT NULL | Họ và tên đầy đủ của giảng viên. |
| `gender` | `VARCHAR(10)` | — | Giới tính của giảng viên. |

### 1.4. `students` — Thông tin sinh viên

Là thực thể con (subtype) của `users`, lưu các thông tin riêng dành cho tài khoản sinh viên. `student_id` đồng thời là khóa chính và khóa ngoại tham chiếu đến `users.user_id`.

| Thuộc tính | Kiểu dữ liệu | Ràng buộc | Ý nghĩa |
|---|---|---|---|
| `student_id` | `INT` | PK, FK → `users.user_id` | Mã sinh viên trong hệ thống; đồng thời xác định tài khoản người dùng tương ứng. |
| `fullname` | `VARCHAR(150)` | NOT NULL | Họ và tên đầy đủ của sinh viên. |
| `major` | `VARCHAR(100)` | — | Ngành học hoặc chuyên ngành của sinh viên. |

**Quan hệ và lưu ý:** Một bản ghi `users` có thể có thông tin tương ứng trong `teachers` hoặc `students`, tùy vai trò. Cấu trúc hiện tại chưa tự động bảo đảm rằng tài khoản có `role_name = 'teacher'` chỉ xuất hiện trong `teachers`, hoặc tài khoản sinh viên chỉ xuất hiện trong `students`; quy tắc này cần được kiểm tra ở tầng ứng dụng hoặc bằng cơ chế ràng buộc bổ sung.

## 2. Học liệu: bài giảng, chương, slide và câu hỏi lý thuyết

### 2.1. `lectures` — Bài giảng

Lưu thông tin tổng quan của một bài giảng. Một bài giảng có thể gồm nhiều chương.

| Thuộc tính | Kiểu dữ liệu | Ràng buộc | Ý nghĩa |
|---|---|---|---|
| `lecturer_id` | `SERIAL` | PK | Mã định danh bài giảng. Tên cột hiện tại là `lecturer_id`, nhưng về mặt nghiệp vụ đây là mã bài giảng. |
| `title` | `VARCHAR(255)` | NOT NULL | Tiêu đề bài giảng. |
| `description` | `TEXT` | — | Nội dung mô tả hoặc giới thiệu bài giảng. |
| `created_by` | `INT` | FK → `users.user_id` | Tài khoản tạo bài giảng. Có thể để trống nếu không xác định người tạo. |
| `created_at` | `TIMESTAMP` | DEFAULT `CURRENT_TIMESTAMP` | Thời điểm bài giảng được tạo. |

### 2.2. `chapters` — Chương học

Lưu các chương thuộc một bài giảng. Mỗi chương thuộc về đúng một bài giảng và có thể chứa nhiều slide, câu hỏi lý thuyết.

| Thuộc tính | Kiểu dữ liệu | Ràng buộc | Ý nghĩa |
|---|---|---|---|
| `chapter_id` | `SERIAL` | PK | Mã định danh chương học. |
| `lecturer_id` | `INT` | NOT NULL, FK → `lectures.lecturer_id` | Bài giảng mà chương này trực thuộc. |
| `title` | `VARCHAR(255)` | NOT NULL | Tên chương học. |
| `chapter_order` | `INT` | NOT NULL | Thứ tự hiển thị của chương trong bài giảng. |

### 2.3. `slides` — Slide bài giảng

Lưu thông tin các slide thuộc một chương. Nội dung slide được tham chiếu thông qua đường dẫn URL.

| Thuộc tính | Kiểu dữ liệu | Ràng buộc | Ý nghĩa |
|---|---|---|---|
| `slide_id` | `SERIAL` | PK | Mã định danh slide. |
| `chapter_id` | `INT` | NOT NULL, FK → `chapters.chapter_id` | Chương học chứa slide này. |
| `title` | `VARCHAR(255)` | NOT NULL | Tiêu đề slide. |
| `url` | `TEXT` | NOT NULL | Đường dẫn đến tệp hoặc tài nguyên nội dung slide. |

### 2.4. `theory_questions` — Câu hỏi lý thuyết

Lưu các câu hỏi trắc nghiệm gắn với một chương học. Câu hỏi có thể do giảng viên biên soạn hoặc được tạo bằng AI; thông tin nguồn được lưu trong `source`.

| Thuộc tính | Kiểu dữ liệu | Ràng buộc | Ý nghĩa |
|---|---|---|---|
| `question_id` | `SERIAL` | PK | Mã định danh câu hỏi lý thuyết. |
| `chapter_id` | `INT` | NOT NULL, FK → `chapters.chapter_id` | Chương học chứa câu hỏi. |
| `content` | `TEXT` | NOT NULL | Nội dung câu hỏi. |
| `options` | `JSONB` | NOT NULL | Danh sách phương án trả lời, ví dụ các lựa chọn A, B, C, D. |
| `correct_option` | `VARCHAR(50)` | NOT NULL | Mã hoặc nội dung phương án đúng. Cần thống nhất cách lưu, chẳng hạn lưu mã A, B, C, D. |
| `source` | `VARCHAR(255)` | — | Nguồn gốc câu hỏi, ví dụ `manual`, `AI` hoặc tên mô hình/công cụ tạo câu hỏi. |
| `status` | `VARCHAR(50)` | DEFAULT `'active'` | Trạng thái câu hỏi, ví dụ `active`, `inactive`. |
| `slide_checkpoint` | `INT` | — | Vị trí slide hoặc mốc slide gắn với câu hỏi, dùng để xác định thời điểm hiển thị câu hỏi trong quá trình học. |

## 3. Phiên ôn tập lý thuyết

### 3.1. `session_revisions` — Phiên ôn tập

Ghi nhận một lần người dùng bắt đầu ôn tập một chương. Bảng lưu thời gian bắt đầu và kết thúc phiên, không lưu trực tiếp lịch sử từng đáp án người dùng đã chọn.

| Thuộc tính | Kiểu dữ liệu | Ràng buộc | Ý nghĩa |
|---|---|---|---|
| `session_id` | `SERIAL` | PK | Mã định danh phiên ôn tập. |
| `user_id` | `INT` | NOT NULL, FK → `users.user_id` | Người dùng thực hiện phiên ôn tập. |
| `chapter_id` | `INT` | NOT NULL, FK → `chapters.chapter_id` | Chương học được ôn tập trong phiên. |
| `start_at` | `TIMESTAMP` | DEFAULT `CURRENT_TIMESTAMP` | Thời điểm bắt đầu phiên ôn tập. |
| `end_at` | `TIMESTAMP` | — | Thời điểm kết thúc phiên; có thể NULL khi phiên chưa kết thúc. |

### 3.2. `session_revision_questions` — Câu hỏi trong phiên ôn tập

Là bảng trung gian biểu diễn quan hệ nhiều-nhiều giữa `session_revisions` và `theory_questions`. Bảng xác định những câu hỏi được đưa vào một phiên và thứ tự xuất hiện của chúng.

| Thuộc tính | Kiểu dữ liệu | Ràng buộc | Ý nghĩa |
|---|---|---|---|
| `session_id` | `INT` | PK (ghép), FK → `session_revisions.session_id` | Phiên ôn tập chứa câu hỏi. |
| `question_id` | `INT` | PK (ghép), FK → `theory_questions.question_id` | Câu hỏi được sử dụng trong phiên. |
| `question_order` | `INT` | — | Thứ tự câu hỏi xuất hiện trong phiên ôn tập. |

**Lưu ý:** Khóa chính ghép (`session_id`, `question_id`) không cho phép cùng một câu hỏi xuất hiện nhiều lần trong cùng một phiên. Nếu nghiệp vụ cần lặp lại một câu hỏi trong một phiên, có thể bổ sung `session_question_id` làm khóa chính riêng hoặc dùng một thuộc tính thứ tự làm thành phần khóa.

## 4. Phòng thực hành và bài tập SQL

### 4.1. `practice_rooms` — Phòng thực hành

Lưu thông tin một phòng thực hành. Phòng có thể được công khai hoặc giới hạn người tham gia bằng mã phòng. Các thuộc tính thời gian cũng cho phép cấu hình phòng có khung giờ hoặc thời lượng làm bài.

| Thuộc tính | Kiểu dữ liệu | Ràng buộc | Ý nghĩa |
|---|---|---|---|
| `room_id` | `SERIAL` | PK | Mã định danh phòng thực hành. |
| `room_code` | `VARCHAR(50)` | NOT NULL, UNIQUE | Mã phòng để người dùng tìm kiếm hoặc tham gia phòng. |
| `title` | `VARCHAR(255)` | NOT NULL | Tên phòng thực hành. |
| `description` | `TEXT` | — | Mô tả nội dung, chủ đề hoặc yêu cầu của phòng. |
| `visibility` | `VARCHAR(20)` | DEFAULT `'public'` | Phạm vi truy cập của phòng, ví dụ `public` hoặc `private`. |
| `status` | `VARCHAR(50)` | DEFAULT `'open'` | Trạng thái hoạt động của phòng, ví dụ `open`, `closed`. |
| `duration` | `INT` | — | Thời lượng làm bài tính bằng phút; có thể NULL nếu không giới hạn thời gian. |
| `start_time` | `TIMESTAMP` | — | Thời điểm phòng bắt đầu mở hoặc cho phép làm bài. |
| `end_time` | `TIMESTAMP` | — | Thời điểm phòng kết thúc hoặc đóng. |
| `created_at` | `TIMESTAMP` | DEFAULT `CURRENT_TIMESTAMP` | Thời điểm tạo phòng. |

### 4.2. `practice_room_members` — Thành viên phòng thực hành

Là bảng trung gian biểu diễn quan hệ nhiều-nhiều giữa người dùng và phòng thực hành. Một người dùng có thể tham gia nhiều phòng; một phòng có thể có nhiều người dùng.

| Thuộc tính | Kiểu dữ liệu | Ràng buộc | Ý nghĩa |
|---|---|---|---|
| `room_id` | `INT` | PK (ghép), FK → `practice_rooms.room_id` | Phòng mà người dùng tham gia. |
| `user_id` | `INT` | PK (ghép), FK → `users.user_id` | Người dùng tham gia phòng. |
| `joined_at` | `TIMESTAMP` | DEFAULT `CURRENT_TIMESTAMP` | Thời điểm người dùng tham gia phòng. |

### 4.3. `practice_databases` — Cơ sở dữ liệu mẫu

Lưu thông tin về cơ sở dữ liệu hoặc schema mẫu được sử dụng trong phòng thực hành SQL. Mỗi bản ghi gắn với một phòng cụ thể.

| Thuộc tính | Kiểu dữ liệu | Ràng buộc | Ý nghĩa |
|---|---|---|---|
| `database_id` | `SERIAL` | PK | Mã định danh cấu hình cơ sở dữ liệu mẫu. |
| `room_id` | `INT` | NOT NULL, FK → `practice_rooms.room_id` | Phòng thực hành sử dụng cơ sở dữ liệu mẫu này. |
| `schema_name` | `VARCHAR(100)` | NOT NULL | Tên schema được sử dụng trong môi trường thực hành. |
| `note` | `TEXT` | — | Mô tả cấu trúc, dữ liệu mẫu hoặc hướng dẫn sử dụng cơ sở dữ liệu. |

**Lưu ý:** Bảng này hiện lưu thông tin định danh và mô tả schema, chưa lưu trực tiếp cấu trúc bảng hay các bản ghi mẫu. Cấu trúc và dữ liệu thực tế có thể được khởi tạo trong PostgreSQL bằng script hoặc được quản lý ở một thành phần riêng của hệ thống.

### 4.4. `sql_questions` — Câu hỏi thực hành SQL

Lưu danh sách bài tập SQL thuộc một phòng thực hành. Mỗi câu hỏi có thể có câu lệnh tham chiếu, kết quả kỳ vọng, điểm số và điều kiện mở khóa.

| Thuộc tính | Kiểu dữ liệu | Ràng buộc | Ý nghĩa |
|---|---|---|---|
| `question_id` | `SERIAL` | PK | Mã định danh câu hỏi SQL. |
| `room_id` | `INT` | NOT NULL, FK → `practice_rooms.room_id` | Phòng thực hành chứa câu hỏi. |
| `content` | `TEXT` | NOT NULL | Nội dung đề bài hoặc yêu cầu cần giải quyết bằng SQL. |
| `reference_sql` | `TEXT` | — | Câu lệnh SQL tham chiếu do giảng viên cung cấp, dùng làm cơ sở đánh giá hoặc đối chiếu. |
| `expected_result` | `JSONB` | — | Kết quả kỳ vọng của câu hỏi, thường dùng để so sánh kết quả truy vấn. |
| `points` | `NUMERIC(5, 2)` | DEFAULT `0` | Số điểm tối đa hoặc điểm quy định cho câu hỏi. |
| `question_order` | `INT` | — | Thứ tự câu hỏi trong phòng. |
| `unlock` | `BOOLEAN` | DEFAULT `FALSE` | Cho biết câu hỏi có áp dụng cơ chế mở khóa hay không. |

**Lưu ý về chấm bài:** `expected_result` phù hợp với các câu hỏi yêu cầu truy vấn trả về dữ liệu. Với câu hỏi yêu cầu tạo bảng, view, function, trigger hoặc thay đổi dữ liệu, hệ thống có thể cần kiểm tra trạng thái schema, dữ liệu sau thực thi hoặc chạy các bộ kiểm thử thay vì chỉ so sánh kết quả JSON.

## 5. Lượt làm bài và bài nộp

### 5.1. `practice_attempts` — Lượt làm bài

Lưu thông tin một lượt người dùng tham gia làm bài trong một phòng. Một người dùng có thể có nhiều lượt làm bài trong cùng một phòng theo thiết kế hiện tại.

| Thuộc tính | Kiểu dữ liệu | Ràng buộc | Ý nghĩa |
|---|---|---|---|
| `attempt_id` | `SERIAL` | PK | Mã định danh lượt làm bài. |
| `room_id` | `INT` | NOT NULL, FK → `practice_rooms.room_id` | Phòng thực hành mà lượt làm bài thuộc về. |
| `user_id` | `INT` | NOT NULL, FK → `users.user_id` | Người dùng thực hiện lượt làm bài. |
| `database_id` | `INT` | FK → `practice_databases.database_id` | Cơ sở dữ liệu/schema được gắn với lượt làm bài. Có thể NULL nếu chưa gán hoặc không sử dụng. |
| `start_at` | `TIMESTAMP` | DEFAULT `CURRENT_TIMESTAMP` | Thời điểm bắt đầu lượt làm bài. |
| `total_score` | `NUMERIC(5, 2)` | DEFAULT `0` | Tổng điểm đạt được trong lượt làm bài. |
| `violation_count` | `INT` | DEFAULT `0` | Số lần vi phạm quy chế, ví dụ rời khỏi tab hoặc cửa sổ làm bài trong kỳ thi. |

### 5.2. `submissions` — Bài nộp SQL

Lưu các câu lệnh SQL mà người dùng gửi lên để trả lời câu hỏi trong một lượt làm bài, cùng kết quả chấm tương ứng. Một lượt làm bài có thể có nhiều bài nộp; một câu hỏi cũng có thể nhận nhiều lần nộp nếu hệ thống cho phép thử lại.

| Thuộc tính | Kiểu dữ liệu | Ràng buộc | Ý nghĩa |
|---|---|---|---|
| `submission_id` | `SERIAL` | PK | Mã định danh bài nộp. |
| `attempt_id` | `INT` | NOT NULL, FK → `practice_attempts.attempt_id` | Lượt làm bài chứa bài nộp này. |
| `question_id` | `INT` | NOT NULL, FK → `sql_questions.question_id` | Câu hỏi mà bài nộp trả lời. |
| `submitted_sql` | `TEXT` | NOT NULL | Nội dung câu lệnh SQL do người dùng gửi. |
| `is_correct` | `BOOLEAN` | DEFAULT `FALSE` | Kết quả đánh giá bài nộp: đúng hoặc không đúng. |
| `score` | `NUMERIC(5, 2)` | DEFAULT `0` | Điểm đạt được từ lần nộp này. |
| `submitted_at` | `TIMESTAMP` | DEFAULT `CURRENT_TIMESTAMP` | Thời điểm gửi bài. |

## 6. Các chỉ mục (Indexes)

Các chỉ mục dưới đây được tạo nhằm tăng tốc một số thao tác tìm kiếm và truy vấn thường xuyên. Do các cột được đánh chỉ mục có thể đã là khóa chính hoặc có ràng buộc UNIQUE, cần cân nhắc chỉ mục nào thực sự cần thiết.

| Chỉ mục | Bảng và cột | Mục đích |
|---|---|---|
| `idx_users_username` | `users(username)` | Hỗ trợ tìm tài khoản theo tên đăng nhập. Tuy nhiên, `username` đã có ràng buộc UNIQUE, PostgreSQL tự tạo chỉ mục tương ứng nên chỉ mục này thường dư thừa. |
| `idx_practice_attempts_user` | `practice_attempts(user_id)` | Tăng tốc truy vấn các lượt làm bài của một người dùng. |
| `idx_practice_attempts_room` | `practice_attempts(room_id)` | Tăng tốc truy vấn các lượt làm bài thuộc một phòng. |
| `idx_submissions_attempt` | `submissions(attempt_id)` | Tăng tốc truy vấn danh sách bài nộp trong một lượt làm bài. |
| `idx_submissions_question` | `submissions(question_id)` | Tăng tốc truy vấn các bài nộp của một câu hỏi. |
| `idx_chapters_lecture` | `chapters(lecturer_id)` | Tăng tốc truy vấn danh sách chương thuộc một bài giảng. |
| `idx_slides_chapter` | `slides(chapter_id)` | Tăng tốc truy vấn danh sách slide thuộc một chương. |

## 7. Tổng hợp các mối quan hệ chính

| Quan hệ | Kiểu quan hệ | Diễn giải |
|---|---|---|
| `roles` — `users` | 1—N | Một vai trò có thể được gán cho nhiều tài khoản; mỗi tài khoản có một vai trò. |
| `users` — `teachers` | 1—0..1 | Một tài khoản có thể có một hồ sơ giảng viên. |
| `users` — `students` | 1—0..1 | Một tài khoản có thể có một hồ sơ sinh viên. |
| `users` — `lectures` | 1—N (qua `created_by`) | Một người dùng có thể tạo nhiều bài giảng. |
| `lectures` — `chapters` | 1—N | Một bài giảng gồm nhiều chương. |
| `chapters` — `slides` | 1—N | Một chương gồm nhiều slide. |
| `chapters` — `theory_questions` | 1—N | Một chương có thể có nhiều câu hỏi lý thuyết. |
| `users` — `session_revisions` | 1—N | Một người dùng có thể thực hiện nhiều phiên ôn tập. |
| `chapters` — `session_revisions` | 1—N | Một chương có thể được ôn tập trong nhiều phiên khác nhau. |
| `session_revisions` — `theory_questions` | N—N | Một phiên có nhiều câu hỏi và một câu hỏi có thể xuất hiện trong nhiều phiên; được triển khai qua `session_revision_questions`. |
| `practice_rooms` — `practice_room_members` | 1—N | Một phòng có nhiều bản ghi thành viên. |
| `users` — `practice_room_members` | 1—N | Một người dùng có thể tham gia nhiều phòng. |
| `practice_rooms` — `practice_databases` | 1—N | Một phòng có thể gắn với một hoặc nhiều cấu hình schema/cơ sở dữ liệu mẫu theo thiết kế hiện tại. |
| `practice_rooms` — `sql_questions` | 1—N | Một phòng chứa nhiều câu hỏi SQL. |
| `practice_rooms` — `practice_attempts` | 1—N | Một phòng có nhiều lượt làm bài. |
| `users` — `practice_attempts` | 1—N | Một người dùng có thể có nhiều lượt làm bài. |
| `practice_databases` — `practice_attempts` | 1—N (qua FK nullable) | Một cấu hình cơ sở dữ liệu có thể được nhiều lượt làm bài tham chiếu; mỗi lượt có thể chưa được gán database. |
| `practice_attempts` — `submissions` | 1—N | Một lượt làm bài có thể có nhiều bài nộp. |
| `sql_questions` — `submissions` | 1—N | Một câu hỏi có thể nhận nhiều bài nộp từ các lượt làm bài khác nhau. |

---

## 8. Cập nhật thiết kế cơ sở dữ liệu ngày 05/11/2026

Phần này ghi nhận các thay đổi trong thiết kế hệ thống phòng thực hành SQL, nhằm hỗ trợ việc sử dụng chung cơ sở dữ liệu mẫu giữa nhiều phòng và tạo môi trường thực thi SQL độc lập cho từng lượt làm bài của sinh viên.

### 8.1. Điều chỉnh quan hệ giữa `practice_databases` và `practice_rooms`

**Thay đổi thiết kế:**

Chuyển khóa ngoại `room_id` từ bảng `practice_databases` sang bảng `practice_rooms` dưới dạng `database_id`.

- Một cơ sở dữ liệu mẫu có thể được sử dụng bởi nhiều phòng thực hành.
- Mỗi phòng thực hành sử dụng một cơ sở dữ liệu mẫu.
- Bảng `practice_databases` không còn lưu `room_id`.

**Cấu trúc cập nhật:**

**`practice_databases` — Cơ sở dữ liệu mẫu**

| Thuộc tính | Kiểu dữ liệu | Ý nghĩa |
|---|---|---|
| `database_id` | `SERIAL` | Mã định danh cơ sở dữ liệu mẫu. |
| `database_name` | `VARCHAR(100)` | Tên cơ sở dữ liệu mẫu được quản lý trong môi trường thực hành. |
| `note` | `TEXT` | Mô tả cấu trúc, dữ liệu mẫu hoặc hướng dẫn sử dụng. |

**`practice_rooms` — Phòng thực hành**

Bổ sung thuộc tính:

| Thuộc tính | Kiểu dữ liệu | Ý nghĩa |
|---|---|---|
| `database_id` | `INT` | Cơ sở dữ liệu mẫu được sử dụng bởi phòng thực hành. |

### 8.2. Bổ sung thông tin quản lý sandbox cho `practice_attempts`

Mỗi khi sinh viên bắt đầu một lượt làm bài, hệ thống tạo một bản sao độc lập từ cơ sở dữ liệu mẫu. Bản sao này được sử dụng làm môi trường thực thi SQL riêng cho sinh viên trong lượt làm bài tương ứng.

Bảng `practice_attempts` được bổ sung các thuộc tính:

| Thuộc tính | Kiểu dữ liệu | Ý nghĩa |
|---|---|---|
| `sandbox_db_name` | `VARCHAR(100)` | Tên cơ sở dữ liệu sandbox riêng được tạo cho lượt làm bài trên PostgreSQL. |
| `end_at` | `TIMESTAMP` | Thời điểm kết thúc lượt làm bài. |
| `status` | `VARCHAR(30)` | Trạng thái lượt làm bài, mặc định là `in_progress`. Có thể sử dụng các giá trị như `in_progress`, `submitted`, `expired`. |

Thuộc tính `database_id` đã có trong bảng tiếp tục được sử dụng để tham chiếu đến cơ sở dữ liệu mẫu mà lượt làm bài sử dụng. Thuộc tính này được giữ lại nhằm xác định nguồn dữ liệu ban đầu, kể cả khi cấu hình cơ sở dữ liệu của phòng thực hành thay đổi sau đó.

### 8.3. Cơ chế lưu trữ cơ sở dữ liệu thực hành

Hệ thống phân chia dữ liệu thành hai thành phần:

- **Supabase:** Lưu dữ liệu quản lý hệ thống như tài khoản, phòng thực hành, câu hỏi, lượt làm bài và bài nộp SQL. Bảng `practice_databases` chỉ lưu thông tin định danh và mô tả cơ sở dữ liệu mẫu.
- **PostgreSQL chạy trong Docker:** Lưu cấu trúc bảng và dữ liệu thực tế của các cơ sở dữ liệu mẫu do giảng viên tạo, cùng các bản sao sandbox dành cho sinh viên.

Backend chịu trách nhiệm tạo, sao chép, kết nối và xóa các cơ sở dữ liệu sandbox.

Sau khi sinh viên nộp bài hoặc hết thời gian làm bài, hệ thống lưu kết quả và lịch sử câu lệnh SQL vào Supabase. Sandbox có thể được xóa sau khi quá trình chấm bài hoàn tất và không còn cần thiết cho việc kiểm tra.

### 8.4. Cập nhật các mối quan hệ chính

| Quan hệ | Kiểu quan hệ | Diễn giải |
|---|---|---|
| `practice_databases` — `practice_rooms` | 1—N | Một cơ sở dữ liệu mẫu có thể được nhiều phòng thực hành sử dụng; mỗi phòng tham chiếu đến một cơ sở dữ liệu mẫu. |
| `practice_databases` — `practice_attempts` | 1—N | Một cơ sở dữ liệu mẫu có thể được nhiều lượt làm bài sử dụng; mỗi lượt làm bài tham chiếu đến cơ sở dữ liệu mẫu tương ứng. |
| `practice_attempts` — Sandbox | 1—1 | Mỗi lượt làm bài có một môi trường sandbox riêng, được xác định thông qua `sandbox_db_name`. |

**Lưu ý:** Sandbox là cơ sở dữ liệu vật lý được quản lý trong PostgreSQL, không phải một bảng riêng trong Supabase. Vì vậy, hệ thống chỉ lưu tên sandbox và thông tin lượt làm bài trong `practice_attempts`, còn dữ liệu thực tế được lưu tại PostgreSQL.