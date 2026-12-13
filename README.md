# Ứng dụng thi lập trình SQL có tích hợp AI

**Frontend QueryX:** [hướng dẫn giao diện tạo phòng, database và câu hỏi](docs/queryx-frontend.md).
**Phòng thi & thống kê:** [vào bằng mã, giới hạn WebSocket, điểm và hoạt động](docs/workspace-realtime.md).
Dùng Supabase quản lý chung, PostgreSQL Docker để chạy SQL, backend và frontend; mở `/workspace`.
Dữ liệu quản lý được lưu qua API vào các bảng hiện có. Không thay đổi cấu trúc SQL của nhóm.

## 1. Giới thiệu dự án

Đây là hệ thống web giúp sinh viên ôn tập lý thuyết, luyện viết truy vấn SQL (PostgreSQL) và thi SQL. Backend tự chấm truy vấn trả bảng bằng cách đối chiếu kết quả chạy đã xác thực với đáp án; giảng viên xem bài nộp và thống kê. Các câu thay đổi database được tự chấm bằng cách đối chiếu cấu trúc và dữ liệu đã ghi nhận khi chạy SQL đáp án.

| Vai trò | Chức năng chính |
|---|---|
| Admin | Tạo và quản lý tài khoản (không có đăng ký công khai) |
| Giảng viên | Tạo phòng luyện tập/phòng thi, câu hỏi và đáp án SQL; giám sát phòng thi; thống kê kết quả |
| Sinh viên | Ôn tập lý thuyết (AI sinh câu hỏi từ bài giảng), luyện tập theo kịch bản, dự thi |

Các yêu cầu kỹ thuật chính:

- **Chấm SQL an toàn:** câu lệnh của sinh viên chạy trên CSDL **sandbox riêng theo lượt làm**. Lần chạy thành công được commit để câu sau dùng tiếp; lỗi SQL rollback lần chạy đó. Kết thúc lượt thử sẽ dọn database.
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
│   ├── sql/                  # setup.sql, mockdata.sql, migration SQL thủ công, bộ dữ liệu mẫu
│   ├── app/
│   │   ├── main.py           # khởi tạo FastAPI, middleware, worker nền (lifespan)
│   │   ├── api/              # gom router các module dưới /api/v1
│   │   ├── core/             # hạ tầng dùng chung: config, database (rows, SqlRepository), transactions,
│   │   │                     #   security, paths, logging
│   │   ├── integrations/     # adapter ra hệ thống ngoài: mailer SMTP, Google Drive, Gemini
│   │   ├── realtime/         # WebSocket hub (phát sự kiện theo kênh)
│   │   ├── sandbox/          # chạy SQL trên PostgreSQL sandbox (runner, state, catalog, samples)
│   │   ├── modules/          # mỗi thư mục = một mảng nghiệp vụ
│   │   │   ├── rooms/        # ★ MODULE MẪU: models.py, schemas.py, service.py, router.py
│   │   │   ├── auth/         # đăng nhập (JWT), đổi/quên mật khẩu;
│   │   │   │                 #   dependencies.py: CurrentUser, require_roles, xác thực WebSocket
│   │   │   ├── users/        # bảng roles/users/teachers/students; Admin tạo tài khoản
│   │   │   ├── admin/        # hoạt động người dùng, realtime, nhật ký hệ thống
│   │   │   ├── lectures/     # bài giảng, trắc nghiệm
│   │   │   │   ├── router.py routers/ schemas.py               # presentation (endpoint mỏng, DTO)
│   │   │   │   ├── service.py *_service.py                     # nghiệp vụ (quản lý, ôn tập, đề AI)
│   │   │   │   └── repository.py                               # truy cập dữ liệu (SQL)
│   │   │   └── workspace/    # phòng luyện tập/thi, DB, câu hỏi SQL, lượt làm, chấm bài
│   │   │       ├── router.py realtime.py schemas.py   # presentation (REST, WebSocket, DTO)
│   │   │       ├── services/                          # nghiệp vụ: rooms, attempts, bank, databases, common
│   │   │       ├── repository/                        # truy cập dữ liệu (SQL) theo mảng: rooms, attempts,
│   │   │       │                                      #   bank, databases, definitions (đề đã chốt), common
│   │   │       ├── questions/                         # câu tiên quyết, nội dung cũ
│   │   │       ├── grading/                           # chấm điểm, biên nhận, lưu kết quả, bằng chứng điểm
│   │   │       ├── jobs/                              # worker nền: đóng bài hết giờ, Sepolia
│   │   │       └── analytics.py timing.py
│   │   └── cli.py            # lệnh quản trị: create-admin, set-password
│   ├── storage/              # file chạy local: log, kết quả chấm, cache slide (không commit)
│   └── tests/
└── frontend/
    ├── public/               # tài nguyên tĩnh
    └── src/
        ├── main.tsx          # chỉ khởi tạo provider (Ant Design, React Query, Router)
        ├── app/              # App.tsx, router.tsx (bảng route), theme.ts
        ├── api/              # axios client, lỗi API (errors.ts), hook WebSocket (realtime.ts)
        ├── components/       # component dùng chung
        ├── hooks/            # hook dùng chung
        ├── layouts/          # khung trang (QueryXLayout, AppShell)
        ├── styles/           # CSS toàn cục và CSS dùng chung nhiều feature
        ├── assets/
        ├── test/
        └── features/         # mỗi thư mục = một mảng nghiệp vụ, khớp module backend
            ├── workspace/    # domain dùng chung: types, api, helpers, prerequisites, realtime, useWorkspace
            ├── rooms/        # danh sách/chi tiết/soạn phòng; RoomsPage.tsx là TRANG MẪU (REST + WebSocket);
            │                 #   editor/: các bước, hook và logic thuần của RoomEditor
            ├── content/  databases/  practice/  teaching/  statistics/
            ├── auth/  admin/  review/  exams/
```

**Quy ước:** mỗi module backend làm theo mẫu `rooms`, theo luồng `models → schemas → service → router`. Sau đó thêm một dòng `include_router` vào `app/api/router.py` và import model vào `app/models.py`. Mỗi trang frontend nằm trong `features/<module>/` và được khai báo route trong `src/app/router.tsx`.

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

### Bật nhanh hằng ngày

Trên Mac, nhấp đúp **`start.command`** trong thư mục dự án. Hoặc mở Terminal tại thư mục dự án và chạy:

```bash
./start.command
```

Lệnh tự mở Docker Desktop nếu cần, bật PostgreSQL `sandbox-db`, chạy backend cổng 8000 và frontend cổng 5173, rồi mở web. Giữ cửa sổ Terminal này mở; nhấn **Ctrl+C** để dừng cả backend/frontend. Docker và dữ liệu DB được giữ lại cho lần sau. Nếu các cổng đang có tiến trình khác chạy, lệnh báo để bạn dừng phiên cũ, không tự tắt tiến trình đó.

Cần có Docker Desktop, uv, Node >= 22.12 và các file `.env` của nhóm. Thư viện frontend được cài bằng `npm ci` nếu chưa có; uv tự đồng bộ thư viện backend theo lockfile. Không chạy migration, nạp mockdata hay thay đổi Supabase chung.

`./start.command --check` chỉ kiểm tra công cụ, cấu hình và cổng; `./start.command --no-browser` chạy mà không tự mở trình duyệt.

### Dùng Mac làm host cho các máy cùng mạng

Nhấp đúp **`host.command`**, hoặc chạy tại thư mục dự án:

```bash
./host.command
```

Lệnh dùng lại Docker và DB local hiện có, tự nhận IP LAN và in link dạng `http://192.168.1.121:5173` để gửi cho các máy cùng mạng. Mỗi lần bật đều nhận diện lại IP; có thể chỉ định bằng `./host.command --lan-ip 192.168.1.121` nếu máy có nhiều kết nối mạng.

Giảng viên và sinh viên đăng nhập bình thường. Máy sinh viên chỉ cần trình duyệt. WebSocket và API đi qua cùng địa chỉ web; backend và PostgreSQL chỉ nghe trên localhost. Origin LAN được thêm cho phiên chạy, không ghi đè file `.env`.

Giữ Terminal và nắp Mac mở; chế độ host dùng `caffeinate` để tránh ngủ khi không thao tác. Ctrl+C hoặc đóng Terminal dừng backend/frontend và bỏ giữ thức; Docker vẫn giữ dữ liệu. Nếu macOS hỏi quyền nhận kết nối cho Node, chọn Allow. Project vẫn cần Internet để backend truy cập Supabase.

`./host.command --check` chỉ kiểm tra cấu hình. Để chuẩn bị cho một URL tunnel đã có, thêm `--origin https://ten-tunnel.example`: hostname cụ thể được cho phép ở Vite và backend, còn API vẫn dùng proxy trên máy host. Tùy chọn này không tự tạo hoặc bật tunnel.

### Cho nhóm test từ xa bằng tunnel

Cài công cụ một lần trên máy host: `brew install cloudflared`. Sau đó nhấp đúp **`tunnel.command`** hoặc chạy:

```bash
./tunnel.command
```

Lệnh bật Docker, backend, frontend và Cloudflare Quick Tunnel. Khi sẵn sàng, Terminal in `GỬI CHO NHÓM TEST: https://...trycloudflare.com`. Gửi link đó cho các thành viên; họ chỉ cần trình duyệt và tài khoản hệ thống, không cần cùng Wi-Fi hoặc cài Docker. Script tự thêm đúng hostname cho Vite và origin cho API/WebSocket trong phiên chạy, không sửa `.env`.

Chế độ tunnel build frontend rồi phục vụ thư mục `dist` bằng Vite preview, không mở dev server/HMR. Backend chạy không reload. Link chia sẻ chặn đường dẫn file ẩn, mã nguồn và tài liệu API; PostgreSQL và backend vẫn chỉ nghe localhost. Đây là cấu hình demo có kiểm tra phân quyền, chưa phải cam kết an toàn hoặc chịu tải cho kỳ thi chính thức. Chỉ gửi link và tài khoản test cho người trong nhóm; thao tác lưu của giảng viên vẫn ghi vào dữ liệu dùng chung.

Đây là link Internet công khai qua Cloudflare; các chức năng vẫn yêu cầu đăng nhập và phân quyền của ứng dụng. Dùng DB mẫu và Supabase hiện có trên host, không nạp lại dữ liệu. Giữ Terminal, mạng và nắp Mac mở. Ctrl+C dừng tunnel cùng backend/frontend; DB Docker được giữ lại. Link thay đổi mỗi lần bật. Không bật đồng thời với `start.command` hoặc `host.command` vì dùng chung cổng. Nếu cần cả LAN và tunnel, dùng `./tunnel.command --lan`.

`./tunnel.command --check` chỉ kiểm tra cấu hình và công cụ, không mở tunnel. Quick Tunnel dành cho test, chưa thay thế cấu hình triển khai chính thức. Xem [tài liệu Cloudflare](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/).

### Bật từng phần

```bash
git clone <repo> && cd sql-arena
# Dùng các file .env đã được nhóm cấp; không chép đè cấu hình đang dùng.
docker compose up -d sandbox-db
# Terminal 1 (từ thư mục gốc)
# Dùng tài khoản được Admin cấp trong Supabase; không nạp lại setup.sql/mockdata.sql.
cd backend && uv sync
uv run python -m app.sandbox.manage seed-samples
uv run fastapi dev app/main.py
# Terminal 2 (từ thư mục gốc)
cd frontend && npm install && npm run dev
```

Các DB thực hành có sẵn trong code: [hướng dẫn dữ liệu mẫu local](backend/sql/samples/README.md). Lệnh `seed-samples` chỉ tạo DB Docker chưa có, không ghi Supabase.

Database chính dùng Supabase theo `backend/.env`; không chạy migration lên database chung. Flow demo phần phòng/DB/câu hỏi: [docs/demo-hung.md](docs/demo-hung.md).

Mở http://localhost:5173 để xem web và http://localhost:8000/api/docs để xem tài liệu API. Kiểm tra code bằng `uv run ruff check . && uv run pytest` (backend) và `npm run lint && npm test` (frontend).


## 6. Deployment: Supabase + PostgreSQL Docker server chung

```text
Trình duyệt → Frontend → Backend FastAPI
                           ├─ Supabase: quản lý, câu hỏi, lượt và bài nộp
                           └─ PostgreSQL Docker: DB mẫu và sandbox riêng từng lượt
```

Cấu hình triển khai: `docker-compose.server.yml`. PostgreSQL có named volume bền vững và không mở cổng ra Internet. Backend dùng nguyên schema Supabase hiện có, **không chạy migration khi khởi động**. Một backend phục vụ toàn bộ trình duyệt; sinh viên không cài Docker. Giữ một instance backend vì realtime hiện lưu trong bộ nhớ.

Hướng dẫn chạy, kết nối từ máy khác, backup và khôi phục: [docs/postgresql-server.md](docs/postgresql-server.md).

```bash
cp deploy/.env.example deploy/.env
# Điền thông tin theo tài liệu trước khi chạy; không thay backend/.env.
docker compose --env-file deploy/.env -f docker-compose.server.yml up -d --build
```

Frontend có thể deploy riêng bằng `frontend/vercel.json`. Khi build, đặt `VITE_API_BASE_URL` là địa chỉ backend mà trình duyệt truy cập được; production dùng HTTPS/WSS. `CORS_ORIGINS` trên backend phải chứa đúng origin frontend. Không đưa tài khoản PostgreSQL hoặc URL Supabase quản trị vào biến `VITE_*`.

Quản lý DB giáo viên, xem dung lượng và đo Docker: [docs/teacher-databases.md](docs/teacher-databases.md).

Năm bộ SQL để tự thử chức năng giáo viên tạo DB: [manual-samples](backend/sql/manual-samples/README.md).
