# Ứng dụng thi lập trình SQL có tích hợp AI

**Frontend QueryX:** [hướng dẫn giao diện tạo phòng, database và câu hỏi](docs/queryx-frontend.md).
**Phòng thi:** [vào bằng mã, giới hạn WebSocket, thống kê điểm và hoạt động](docs/workspace-realtime.md).
Chạy PostgreSQL chính, backend và frontend rồi mở `/workspace`; dữ liệu được lưu qua API
vào các bảng hiện có. Không thay đổi cấu trúc SQL của nhóm.

## 1. Giới thiệu dự án

Đây là hệ thống web giúp sinh viên ôn tập lý thuyết, luyện viết truy vấn SQL (PostgreSQL) và thi SQL. Bài làm được chấm tự động bằng cách so kết quả truy vấn với đáp án của giảng viên.

| Vai trò | Chức năng chính |
|---|---|
| Admin | Tạo và quản lý tài khoản (không có đăng ký công khai) |
| Giảng viên | Tạo phòng luyện tập/phòng thi, câu hỏi và đáp án SQL; giám sát phòng thi; thống kê kết quả |
| Sinh viên | Ôn tập lý thuyết (AI sinh câu hỏi từ bài giảng), luyện tập theo kịch bản, dự thi |

Các yêu cầu kỹ thuật chính:

- **Chấm SQL an toàn:** câu lệnh của sinh viên chạy trên một CSDL **sandbox riêng**, mỗi lần chạy nằm trong một transaction rồi ROLLBACK.
- **Phòng thi:** thời gian thi và số lần vi phạm (đủ 3 lần thì tự kết thúc bài) do server quản lý. Bài đã nộp không ai được sửa.
- **Thời gian thực:** giảng viên theo dõi trạng thái thí sinh qua **WebSocket**, gồm chưa vào, đang làm, bị đánh dấu và đã nộp.

## 2. Stack công nghệ

| Thành phần | Công nghệ | Lý do |
|---|---|---|
| Backend | Python 3.13, **FastAPI** | Tự sinh tài liệu REST (Swagger) và hỗ trợ WebSocket sẵn; Python mạnh cho phần AI |
| CSDL | **PostgreSQL 17** | Đề bài yêu cầu PostgreSQL; lệnh tạo bảng/trigger rollback được nên chấm bài an toàn |
| ORM / migration | SQLAlchemy 2, Alembic | Phổ biến, migration tự sinh |
| Realtime | **WebSocket** (FastAPI + `RealtimeHub`) | Đẩy sự kiện tức thì thay vì hỏi lại server liên tục |
| Frontend | React 19, TypeScript, Vite, Ant Design | Phổ biến, nhiều component bảng/form có sẵn |
| Gọi API | TanStack Query, axios | Tự xử lý cache và trạng thái tải dữ liệu |
| Quản lý thư viện | uv (Python), npm (Node) | Có lockfile, cài nhanh |
| Chất lượng | Ruff, ESLint, Prettier, pytest, Vitest; GitHub Actions | Kiểm tra tự động mỗi Pull Request |
| Môi trường dev | Docker Compose | Mọi người dùng cùng phiên bản PostgreSQL |

## 3. Yêu cầu môi trường

| Công cụ | Phiên bản |
|---|---|
| Git | 2.28+ |
| Node.js + npm | 24 LTS (tối thiểu 22.12) |
| uv | Bản mới — https://docs.astral.sh/uv/getting-started/installation/ (tự tải Python 3.13 nếu máy chưa có) |
| Docker + Compose v2 | Để chạy PostgreSQL local |

Hệ điều hành: Linux, macOS, hoặc Windows qua **WSL2** (khuyến nghị) / Git Bash.

Cổng mặc định: API `8000`, web `5173`, CSDL chính `5433`, CSDL sandbox `5434`.

## 4. Cấu trúc thư mục

```text
sql-arena/
├── .github/workflows/        # CI: lint + test + build
├── docker/sandbox-db/init/   # script tạo role hạn chế cho CSDL sandbox
├── docs/                     # tài liệu kỹ thuật của nhóm
├── backend/
│   ├── alembic/versions/     # migration CSDL
│   ├── app/
│   │   ├── api/              # gom router các module dưới /api/v1
│   │   ├── core/             # cấu hình, kết nối CSDL, security.py (hash mật khẩu, JWT)
│   │   ├── realtime/         # WebSocket hub (phát sự kiện theo kênh)
│   │   ├── sandbox/          # chạy và chấm SQL của sinh viên
│   │   └── modules/          # mỗi thư mục = một mảng nghiệp vụ
│   │       ├── rooms/        # ★ MODULE MẪU: models.py, schemas.py, service.py, router.py
│   │       ├── auth/         # đăng nhập (JWT), đổi mật khẩu;
│   │       │                 #   dependencies.py: CurrentUser, require_roles, xác thực WebSocket
│   │       ├── users/        # bảng roles/users/teachers/students; Admin tạo tài khoản ("đăng ký")
│   │       ├── lectures/  ai/  practice/  exams/
│   │   └── cli.py            # lệnh quản trị: create-admin, set-password
│   ├── storage/              # file upload khi chạy local (không commit)
│   └── tests/
└── frontend/
    ├── public/               # tài nguyên tĩnh
    └── src/
        ├── api/              # axios client, hook WebSocket (realtime.ts)
        ├── components/       # component dùng chung
        ├── hooks/            # hook dùng chung
        ├── assets/
        ├── test/
        └── features/         # mỗi thư mục = một mảng nghiệp vụ, khớp module backend
            ├── rooms/        # ★ TRANG MẪU: RoomsPage.tsx (REST + WebSocket)
            ├── auth/  admin/  review/  practice/  exams/
```

**Quy ước:** mỗi module backend làm theo mẫu `rooms`, theo luồng `models → schemas → service → router`. Sau đó thêm một dòng `include_router` vào `app/api/router.py` và import model vào `app/models.py`. Mỗi trang frontend nằm trong `features/<module>/` và được khai báo route trong `src/main.tsx`.

**Phân quyền:** endpoint nghiệp vụ khai báo quyền bằng dependency trong `app/modules/auth/dependencies.py`:

```python
from app.modules.auth.dependencies import CurrentUser, TeacherUser, require_roles

def list_rooms(db: DbSession, user: CurrentUser): ...           # mọi người đã đăng nhập
def create_room(data: RoomCreate, db: DbSession, user: TeacherUser): ...  # giảng viên + admin
@router.delete("/{id}", dependencies=[Depends(require_roles(Role.ADMIN))])  # chỉ admin
```

Không có đăng ký công khai: Admin tạo tài khoản qua `POST /api/v1/users`, hệ thống ghi đồng thời vào `users` và `teachers`/`students` (bảng của `backend/sql/setup.sql`, không dùng Alembic). Đăng nhập (`POST /api/v1/auth/login`) bằng tên đăng nhập, mật khẩu và vai trò (tab trên màn hình `/login`); chọn sai vai trò cũng báo "Thông tin đăng nhập hoặc mật khẩu chưa chính xác". Token tự chứa, không lưu trong CSDL: sống 8 giờ, hoặc 7 ngày khi tick "Ghi nhớ đăng nhập"; đăng xuất là frontend xoá token. Frontend tự gắn token vào mọi request (`src/api/client.ts`), các route `/workspace` bọc trong `RequireAuth`. Mật khẩu trong `mockdata.sql` chỉ là chuỗi tượng trưng: muốn đăng nhập bằng tài khoản mẫu thì chạy `uv run python -m app.cli set-password <username>`.

Module mẫu `rooms` minh hoạ đủ cả REST lẫn WebSocket: tạo phòng qua `POST /api/v1/rooms`, mọi trình duyệt đang kết nối `/api/v1/rooms/ws` nhận sự kiện `room_created` và tự cập nhật.

## 5. Khởi tạo dự án

```bash
git clone <repo> && cd sql-arena
cp .env.example .env && cp backend/.env.example backend/.env && cp frontend/.env.example frontend/.env
docker compose up -d
# Terminal 1 (từ thư mục gốc)
# Chỉ lần đầu: nạp schema + dữ liệu mẫu của nhóm, rồi đặt mật khẩu thật cho tài khoản mẫu
docker compose exec -T db psql -U sqlarena -d sqlarena < backend/sql/setup.sql
docker compose exec -T db psql -U sqlarena -d sqlarena < backend/sql/mockdata.sql
cd backend && uv sync
uv run python -m app.cli set-password admin   # hoặc: uv run python -m app.cli create-admin
uv run fastapi dev app/main.py
# Terminal 2 (từ thư mục gốc)
cd frontend && npm install && npm run dev
```

Mở http://localhost:5173 để xem web và http://localhost:8000/api/docs để xem tài liệu API. Kiểm tra code bằng `uv run ruff check . && uv run pytest` (backend) và `npm run lint && npm test` (frontend).


## 6. Deployment

### 6.1. Kiến trúc đề xuất

```text
Trình duyệt ──HTTPS──► Vercel (frontend tĩnh)
     └──HTTPS + WSS──► Render (backend FastAPI, Docker) ──► Neon: CSDL chính
                                                         └─► Neon: CSDL sandbox (project riêng)
```

| Thành phần | Nền tảng | Ghi chú |
|---|---|---|
| Frontend | **Vercel** (đã có `frontend/vercel.json`) | Chỉ là file tĩnh. `VITE_API_BASE_URL` được nhúng **lúc build** |
| Backend | **Render** Web Service, runtime Docker (`backend/Dockerfile`) | Hỗ trợ WebSocket. Gói miễn phí tự ngủ sau 15 phút không có request HTTP **hoặc tin nhắn WebSocket**, đánh thức mất khoảng 1 phút. Gói Starter (~7 USD/tháng) không ngủ, nên dùng gói này trong buổi thi |
| CSDL | **Neon** | Gói Free: 1 GB/project, tự tạm dừng sau 5 phút rảnh. CSDL chính và sandbox nên là hai project riêng. Không dùng Postgres miễn phí của Render vì bị xoá sau 30 ngày |

Phương án thay thế: dùng **một VPS** hoặc máy chủ của trường chạy Docker Compose kèm Caddy (tự cấp HTTPS). Cách này rẻ và luôn bật, nhưng nhóm phải tự lo vận hành.

### 6.2. Lưu ý riêng cho WebSocket

- **Trình duyệt kết nối thẳng tới backend:** frontend tự đổi `https://` thành `wss://` dựa trên `VITE_API_BASE_URL`. Khi chạy local, Vite proxy chuyển cả WebSocket (`ws: true`) sang backend.
- **Không đặt backend WebSocket trên Vercel lúc này:** Vercel Functions mới hỗ trợ WebSocket ở mức *public beta* (6/2026) và hướng tới Node.js. Backend Python nên đặt ở Render.
- **CORS không áp dụng cho WebSocket:** backend tự kiểm tra header `Origin` theo `CORS_ORIGINS`.
- **Chỉ chạy được một instance:** `RealtimeHub` lưu kết nối trong bộ nhớ. Muốn chạy nhiều instance, cần chuyển việc phát sự kiện sang Redis pub/sub hoặc PostgreSQL LISTEN/NOTIFY.
- **Xác thực:** REST workspace yêu cầu JWT; client WebSocket gửi token trong **tin nhắn đầu tiên** sau khi kết nối. Sinh viên chỉ truy cập kênh phòng đã tham gia và chỉ thấy bài làm của mình.
- **Giới hạn cấu hình:** mặc định 1.000 kết nối/process và 200 tài khoản sinh viên trực tuyến/phòng, điều chỉnh bằng `WS_MAX_CONNECTIONS` và `WS_MAX_STUDENTS_PER_ROOM`. Đây là giới hạn bảo vệ; sức tải thực tế chưa benchmark.
- **Mất kết nối:** frontend tự kết nối lại (chờ 1s, 2s, 4s… tối đa 15s). Server cần gửi lại toàn bộ trạng thái (snapshot) khi client kết nối lại.

### 6.3. Các bước triển khai

1. **Neon:** tạo 2 project. Trong project sandbox, tạo role `sandbox_runner` với quyền hạn chế (giống `docker/sandbox-db/init/`). Lấy connection string, có `?sslmode=require`.
2. **Render:** New Web Service, chọn *Root Directory* `backend`, *Runtime* Docker, *Health Check Path* `/api/health`. Khai báo các biến môi trường:

   | Biến | Giá trị |
   |---|---|
   | `ENVIRONMENT` | `production` |
   | `DATABASE_URL` | `postgresql+psycopg://...neon.../neondb?sslmode=require` |
   | `SANDBOX_DATABASE_URL` | `postgresql://sandbox_runner:...@.../neondb?sslmode=require` |
   | `CORS_ORIGINS` | `https://<du-an>.vercel.app` |
   | `JWT_SECRET_KEY` | chuỗi ngẫu nhiên mới, ≥ 32 ký tự |

   Container tự chạy `alembic upgrade head` khi khởi động, phù hợp khi chỉ có một instance.
3. **Vercel:** chọn *Root Directory* `frontend`, đặt `VITE_API_BASE_URL=https://<service>.onrender.com`. Mỗi lần đổi biến này phải build lại.
4. **Domain riêng (tuỳ chọn):** thêm bản ghi CNAME theo hướng dẫn của từng nền tảng; HTTPS và WSS được cấp tự động. Nhớ thêm domain mới vào `CORS_ORIGINS`.
5. **Kiểm tra sau deploy:**
   - `curl https://<backend>/api/health` trả về `{"status":"ok"}`.
   - Mở 2 tab trang **Phòng**, tạo phòng ở tab 1 thì tab 2 phải tự hiện ra (WebSocket qua `wss://`).
   - Xem log trên dashboard Render.
   - Đặt một dịch vụ uptime monitor gọi `/api/health`.

### 6.4. Những điểm còn phải chuẩn bị

- **Secrets:** chỉ khai báo trên dashboard của từng nền tảng, không commit `.env`. Biến `VITE_*` là công khai.
- **File bài giảng:** ổ đĩa của Render không bền vững, cần object storage (S3/R2) trước khi bật chức năng upload.
- **Chi phí:** demo có thể 0 đồng. Buổi thi thật cần tối thiểu gói backend không ngủ, cộng phí gọi LLM cho phần AI.
- **Trạng thái hiện tại:** CI, `Dockerfile` và cấu hình deploy mới là cấu hình mẫu, chưa chạy trên nền tảng thật.
