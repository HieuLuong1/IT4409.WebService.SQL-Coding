# Bài giảng (slide Google Drive) & Ôn tập trắc nghiệm

## Slide

- Cột `slides.url` lưu link Google Drive (`/file/d/<ID>/view`), Google Slides (`/presentation/d/<ID>/edit`)
  hoặc file PDF tĩnh (`/slides/...`). File Drive phải chia sẻ "Bất kỳ ai có đường liên kết".
- Backend tải PDF từ Drive hộ trình duyệt: `GET /api/v1/lectures/drive/{file|slides|document}/{id}.pdf`
  (cache 1 giờ ở `backend/storage/drive_cache/`), nên không phụ thuộc tài khoản Google của người xem.
- Vào bài học tự mở popup trình chiếu kiểu Google Slides (pdf.js): thumbnail, ←/→, F toàn màn hình, Esc đóng.
- Trang Bài giảng có tab "Tất cả chương" gộp chương của mọi bài giảng.

## Ôn tập trắc nghiệm

- Sinh viên làm đợt 5 câu ngẫu nhiên, kiểm tra từng câu, xem đúng/sai và tổng kết. **Không lưu điểm.**
- Mỗi đợt ghi 1 phiên vào bảng có sẵn `session_revisions` (user, chương, `start_at`, `end_at` = lúc xem
  kết quả) và các câu của đợt vào `session_revision_questions` (theo `question_order`).
  Không tạo bảng mới. Ghi log lỗi cũng không ảnh hưởng việc ôn tập.
- Admin xem ở menu **Log ôn tập** (`/workspace/quiz-sessions`): lọc theo sinh viên, chương, trạng thái
  (Hoàn thành / Đang làm / Bỏ dở = quá 30 phút chưa xem kết quả), xem danh sách câu, xoá log.
- API: `POST /lectures/revision-sessions`, `POST /lectures/revision-sessions/{id}/end`,
  `GET /lectures/revision-sessions` (admin), `DELETE /lectures/revision-sessions/{id}` (admin).