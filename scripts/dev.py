"""Khởi động QueryX trên máy cá nhân, trong LAN hoặc qua Cloudflare Tunnel.

Luồng: kiểm tra công cụ/cổng → bật PostgreSQL Docker → cấu hình địa chỉ truy cập
→ bật backend/frontend → chờ dịch vụ sẵn sàng → theo dõi và dừng khi được yêu cầu.

Cách chạy:
    ./start.command          Chỉ sử dụng trên máy đang chạy ứng dụng.
    ./host.command           Cho các máy trong mạng LAN truy cập web.
    ./tunnel.command         Tạo link HTTPS để nhóm truy cập từ Internet.
    ./tunnel.command --lan   Cho phép đồng thời truy cập qua LAN và tunnel.

Dùng lại volume và cấu hình hiện có; không nạp dữ liệu mẫu, không chạy migration
và không khởi tạo lại database chung trên Supabase.
"""

import argparse
import errno
import ipaddress
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from urllib.parse import urlsplit

# Đường dẫn theo vị trí script để nhấp đúp file .command từ Finder vẫn chạy đúng.
ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"


def say(message):
    """In thông báo có tiền tố QueryX và hiển thị ngay trên Terminal."""
    print(f"\n[QueryX] {message}", flush=True)


def require_command(name):
    """Tìm công cụ trong PATH; báo lỗi nếu máy chưa cài hoặc chưa cấu hình PATH."""
    command = shutil.which(name)
    if not command:
        raise RuntimeError(f"Chưa tìm thấy {name}. Hãy cài công cụ này rồi chạy lại.")
    return command


def port_available(port):
    """Thử giữ cổng trên IPv4/IPv6 rồi trả lại ngay; không tự tắt tiến trình chiếm cổng."""
    for family, address in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(family, socket.SOCK_STREAM) as probe:
                # Server vừa dừng có thể còn kết nối TIME_WAIT; tránh báo nhầm cổng bận.
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                probe.bind((address, port))
        except OSError as exc:
            # Bỏ qua kiểm tra IPv6 nếu máy không hỗ trợ hoặc chưa bật IPv6.
            if family == socket.AF_INET6 and exc.errno in (
                errno.EAFNOSUPPORT,
                errno.EPROTONOSUPPORT,
                errno.EADDRNOTAVAIL,
            ):
                continue
            if exc.errno == errno.EADDRINUSE:
                return False
            raise RuntimeError(f"Không kiểm tra được cổng {port}: {exc.strerror}") from exc
    return True


def prerequisites():
    """Kiểm tra công cụ, file .env, phiên bản Node và đường dẫn Docker Compose.

    Chỉ kiểm tra sự tồn tại của file cấu hình, không in tài khoản hoặc mật khẩu.
    Trả về đường dẫn công cụ và lệnh Compose trỏ đúng thư mục dự án."""
    commands = {name: require_command(name) for name in ("docker", "uv", "node", "npm")}
    for path in (ROOT / ".env", BACKEND / ".env"):
        if not path.is_file():
            raise RuntimeError(f"Thiếu {path.relative_to(ROOT)}. Dùng file cấu hình nhóm đã cấp.")
    node_version = subprocess.check_output([commands["node"], "--version"], text=True).strip()
    version = tuple(int(part) for part in node_version.lstrip("v").split(".")[:2])
    if version < (22, 12):
        raise RuntimeError(f"Node hiện tại {node_version}; frontend cần Node >= 22.12.")
    result = subprocess.run(
        [commands["docker"], "compose", "version"], check=False, capture_output=True, timeout=15
    )
    if result.returncode == 0:
        compose = [commands["docker"], "compose"]
    else:
        bundled = Path("/Applications/Docker.app/Contents/Resources/cli-plugins/docker-compose")
        if not bundled.is_file():
            raise RuntimeError("Chưa có Docker Compose. Hãy cài Docker Desktop.")
        compose = [str(bundled)]
    return commands, [
        *compose,
        "--project-directory",
        str(ROOT),
        "-f",
        str(ROOT / "docker-compose.yml"),
    ]


def docker_ready(command):
    """Kiểm tra Docker Engine có phản hồi, không chỉ kiểm tra Docker CLI đã được cài."""
    try:
        return (
            subprocess.run(
                [command, "info"],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
            ).returncode
            == 0
        )
    except subprocess.TimeoutExpired:
        return False


def start_docker(command):
    """Dùng Docker đang chạy hoặc mở Docker Desktop trên Mac và chờ tối đa 3 phút."""
    if docker_ready(command):
        return
    if sys.platform != "darwin":
        raise RuntimeError("Docker chưa chạy. Hãy bật Docker rồi chạy lại lệnh này.")
    say("Đang mở Docker Desktop…")
    subprocess.run(["open", "-a", "Docker"], check=True)
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        if docker_ready(command):
            return
        time.sleep(2)
    raise RuntimeError("Docker chưa sẵn sàng sau 3 phút. Hãy kiểm tra Docker Desktop.")


def normalize_origin(value):
    """Kiểm tra và chuẩn hóa origin gồm giao thức, hostname và cổng nếu có.

    Không chấp nhận tài khoản, đường dẫn riêng, tham số, fragment hoặc wildcard."""
    parsed = urlsplit(value)
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or "*" in parsed.netloc
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError(
            "Origin cần dạng http://IP:5173 hoặc https://ten-mien, không có đường dẫn."
        )
    # Đọc port để kiểm tra cú pháp và giới hạn số cổng hợp lệ.
    _ = parsed.port
    return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")


def lan_addresses(explicit=None):
    """Lấy IPv4 để các máy trong LAN truy cập host; ưu tiên giá trị --lan-ip.

    Trên Mac, tìm IP của Ethernet/Wi-Fi; hệ điều hành khác dùng bảng định tuyến.
    Loại địa chỉ loopback, link-local, chưa xác định và multicast. Việc tìm được
    IP không thay thế kiểm tra firewall hoặc khả năng liên lạc trong mạng Wi-Fi."""
    if explicit:
        addresses = [explicit]
    elif sys.platform == "darwin":
        addresses = []
        try:
            route = subprocess.check_output(["/sbin/route", "-n", "get", "default"], text=True)
            match = re.search(r"interface:\s*(\S+)", route)
            interfaces = subprocess.check_output(["/sbin/ifconfig", "-l"], text=True).split()
            # Ưu tiên giao diện vật lý của tuyến mặc định, sau đó các Ethernet/Wi-Fi khác.
            preferred = [match[1]] if match and match[1].startswith("en") else []
            for interface in dict.fromkeys(
                [*preferred, *(i for i in interfaces if i.startswith("en"))]
            ):
                result = subprocess.run(
                    ["/usr/sbin/ipconfig", "getifaddr", interface],
                    check=False,
                    capture_output=True,
                    text=True,
                )
                if result.returncode == 0:
                    addresses.append(result.stdout.strip())
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        addresses = []
        try:
            # Socket UDP chọn giao diện qua bảng định tuyến, không gửi gói dữ liệu.
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
                probe.connect(("192.0.2.1", 80))
                addresses.append(probe.getsockname()[0])
        except OSError:
            pass
    valid = []
    for address in addresses:
        try:
            ip = ipaddress.IPv4Address(address)
        except ipaddress.AddressValueError:
            continue
        if not (ip.is_loopback or ip.is_link_local or ip.is_unspecified or ip.is_multicast):
            valid.append(str(ip))
    if not valid:
        raise RuntimeError(
            "Không tìm được IP LAN. Kết nối Wi-Fi/LAN hoặc thêm --lan-ip <IP-máy-Mac>."
        )
    return list(dict.fromkeys(valid))


def configured_origins():
    """Đọc CORS_ORIGINS, ưu tiên biến môi trường hơn backend/.env.

    shlex xử lý dấu nháy và chú thích cuối dòng; không đọc/in các biến bí mật khác."""
    raw = os.environ.get("CORS_ORIGINS")
    if raw is None:
        for line in (BACKEND / ".env").read_text().splitlines():
            match = re.match(r"\s*(?:export\s+)?CORS_ORIGINS\s*=\s*(.*)", line)
            if match:
                raw = " ".join(shlex.split(match[1], comments=True))
    return [origin.strip() for origin in (raw or "").split(",") if origin.strip()]


def host_environments(origins):
    """Tạo biến môi trường cho backend/frontend của phiên host, không sửa .env.

    Giữ origin cũ, thêm localhost và địa chỉ LAN/tunnel. Backend dùng danh sách
    cho CORS và kiểm tra Origin WebSocket. Vite chỉ nhận thêm hostname cụ thể.
    API dùng cùng địa chỉ web để máy thành viên không gọi nhầm localhost của họ."""
    allowed = list(
        dict.fromkeys(
            [
                *configured_origins(),
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                *(normalize_origin(origin) for origin in origins),
            ]
        )
    )
    backend_env = {**os.environ, "CORS_ORIGINS": ",".join(allowed)}
    # Máy thành viên gọi /api trên host, không gọi backend localhost trên máy của họ.
    frontend_env = {**os.environ, "VITE_API_BASE_URL": ""}
    hosts = os.environ.get("__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS", "").split(",")
    hosts += [urlsplit(normalize_origin(origin)).hostname for origin in origins]
    frontend_env["__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS"] = ",".join(
        dict.fromkeys(host for host in hosts if host)
    )
    return backend_env, frontend_env


def spawn(children, label, command, cwd, env=None):
    """Bật dịch vụ trong nhóm tiến trình riêng và lưu lại để theo dõi, dọn dẹp."""
    say(f"Đang chạy {label}…")
    # Nhóm riêng giúp dừng cả dịch vụ cùng các tiến trình con reloader/worker.
    process = subprocess.Popen(command, cwd=cwd, env=env, start_new_session=True)
    children.append((label, process))
    return process


def ensure_running(children):
    """Báo lỗi nếu dịch vụ của phiên đã dừng, tránh duy trì một host thiếu thành phần."""
    for label, process in children:
        if process.poll() is not None:
            raise RuntimeError(f"{label} đã dừng (mã {process.returncode}). Xem lỗi phía trên.")


def tunnel_origin(output):
    """Tách link HTTPS do Cloudflare Quick Tunnel cấp từ nội dung log."""
    match = re.search(r"https://[a-z0-9]+(?:-[a-z0-9]+)*\.trycloudflare\.com\b", output)
    return match[0] if match else None


def start_tunnel(children, command):
    """Bật cloudflared, chờ tối đa 60 giây để nhận link HTTPS và trả về origin.

    Cloudflared kết nối ra Cloudflare và chuyển tiếp yêu cầu đến web localhost:5173.
    Không công khai trực tiếp PostgreSQL hoặc cổng backend. main() sẽ dùng URL
    nhận được để cấu hình đúng hostname/origin trước khi khởi động web."""
    say("Đang tạo đường dẫn Cloudflare Tunnel…")
    with tempfile.TemporaryFile(mode="w+") as log:
        process = subprocess.Popen(
            [
                command,
                "tunnel",
                "--url",
                "http://127.0.0.1:5173",
                "--protocol",
                "http2",
                "--no-autoupdate",
            ],
            cwd=ROOT,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        children.append(("Cloudflare Tunnel", process))
        deadline = time.monotonic() + 60
        output = ""
        while time.monotonic() < deadline:
            # Đọc log mà không đổi vị trí ghi file của tiến trình cloudflared.
            output = os.pread(log.fileno(), 1024 * 1024, 0).decode(errors="replace")
            origin = tunnel_origin(output)
            if origin and process.poll() is None:
                return origin
            if process.poll() is not None:
                break
            time.sleep(0.5)
        raise RuntimeError(f"Chưa tạo được tunnel. Cloudflared: {output[-2000:]}")


def wait_for_http(url, children, timeout=90):
    """Chờ HTTP 200 và kiểm tra các tiến trình còn chạy trong lúc chờ dịch vụ."""
    deadline = time.monotonic() + timeout
    # Kiểm tra localhost trực tiếp, bỏ qua cấu hình HTTP proxy của môi trường máy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    while time.monotonic() < deadline:
        ensure_running(children)
        try:
            with opener.open(url, timeout=1) as response:
                if response.status == 200:
                    return
        except (OSError, urllib.error.URLError):
            pass
        time.sleep(0.5)
    raise RuntimeError(f"Chưa truy cập được {url}. Xem lỗi phía trên.")


def stop_children(children):
    """Dừng các nhóm tiến trình của phiên; không tắt Docker hoặc xóa volume.

    Gửi SIGTERM để dịch vụ đóng kết nối; chờ rồi dùng SIGKILL dọn tiến trình
    còn sót, kể cả worker hoặc reloader chưa dừng theo tiến trình cha."""
    for _, process in children:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    for _, process in children:
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        # Dọn cả worker còn tồn tại sau khi tiến trình cha đã thoát.
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()


def main():
    """Điều phối chế độ chạy, khởi động, kiểm tra sẵn sàng và dừng phiên QueryX."""
    # Bước 1: đọc chế độ chạy; --origin chỉ thêm origin, không tự tạo tunnel.
    parser = argparse.ArgumentParser(description="Bật QueryX local bằng một lệnh; Ctrl+C để dừng.")
    parser.add_argument(
        "--check", action="store_true", help="Chỉ kiểm tra công cụ và cổng, không bật dịch vụ"
    )
    parser.add_argument("--no-browser", action="store_true", help="Không tự mở trình duyệt")
    parser.add_argument("--lan", action="store_true", help="Cho các máy cùng LAN truy cập web")
    parser.add_argument("--tunnel", action="store_true", help="Tạo link HTTPS cho nhóm test từ xa")
    parser.add_argument("--lan-ip", help="IP LAN của máy host nếu không tự nhận diện được")
    parser.add_argument(
        "--origin",
        action="append",
        default=[],
        help="Cho phép thêm origin web, ví dụ URL tunnel; không tự tạo tunnel",
    )
    args = parser.parse_args()
    if args.lan_ip and not args.lan:
        parser.error("--lan-ip dùng cùng --lan hoặc host.command")
    children = []

    def interrupted(_signum, _frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGHUP, interrupted)
    try:
        # Bước 2: kiểm tra công cụ, địa chỉ LAN/origin và cổng đang sử dụng.
        commands, compose = prerequisites()
        if args.tunnel:
            commands["cloudflared"] = require_command("cloudflared")
        lan_urls = (
            [f"http://{address}:5173" for address in lan_addresses(args.lan_ip)] if args.lan else []
        )
        extra_origins = [normalize_origin(origin) for origin in args.origin]
        backend_env = frontend_env = None
        if args.lan or extra_origins:
            backend_env, frontend_env = host_environments([*lan_urls, *extra_origins])
        occupied = [str(port) for port in (8000, 5173) if not port_available(port)]
        if occupied:
            raise RuntimeError(
                f"Cổng {', '.join(occupied)} đang được dùng. "
                "Dừng phiên backend/frontend cũ bằng Ctrl+C rồi chạy lại; không tự tắt tiến trình khác."
            )
        # --check dừng trước khi bật Docker, backend/frontend hoặc tunnel.
        if args.check:
            say("Đủ công cụ và file cấu hình; cổng 8000, 5173 đang trống. Chưa bật dịch vụ nào.")
            for url in lan_urls:
                say(f"Địa chỉ LAN sẽ dùng: {url}")
            return 0
        # Bước 3: bật PostgreSQL Docker, giữ nguyên volume và dữ liệu hiện có.
        start_docker(commands["docker"])
        say("Đang bật PostgreSQL Docker và chờ sẵn sàng…")
        subprocess.run([*compose, "up", "-d", "--wait", "sandbox-db"], cwd=ROOT, check=True)
        if not (FRONTEND / "node_modules" / ".bin" / "vite").is_file():
            say("Lần đầu: đang cài thư viện frontend…")
            subprocess.run([commands["npm"], "ci"], cwd=FRONTEND, check=True)
        # Bước 4: build bản frontend để chia sẻ, lấy link tunnel rồi cấu hình origin.
        public_url = None
        if args.tunnel:
            say("Đang build frontend để chia sẻ bản đã đóng gói, không mở dev server…")
            subprocess.run(
                [commands["npm"], "run", "build"],
                cwd=FRONTEND,
                env=host_environments([])[1],
                check=True,
            )
            public_url = start_tunnel(children, commands["cloudflared"])
            backend_env, frontend_env = host_environments([*lan_urls, *extra_origins, public_url])
        # Bước 5: backend chỉ nghe localhost, Vite sẽ chuyển tiếp /api đến đây.
        # Tunnel chạy không reload; local/LAN dùng dev để thuận tiện lập trình.
        spawn(
            children,
            "backend",
            [
                commands["uv"],
                "run",
                "--locked",
                "fastapi",
                "run" if args.tunnel else "dev",
                "app/main.py",
                "--host",
                "127.0.0.1",
                "--port",
                "8000",
            ],
            BACKEND,
            env=backend_env,
        )
        # Bước 6: LAN nghe 0.0.0.0 để nhận kết nối qua IP của Mac.
        # Tunnel chỉ cần localhost vì cloudflared chạy cùng máy; dùng bản dist qua preview.
        # --strictPort ngăn Vite tự đổi cổng khi 5173 đang bận.
        spawn(
            children,
            "frontend",
            [
                commands["npm"],
                "run",
                "preview" if args.tunnel else "dev",
                "--",
                "--host",
                "0.0.0.0" if args.lan else "127.0.0.1",
                "--port",
                "5173",
                "--strictPort",
            ],
            FRONTEND,
            env=frontend_env,
        )
        # Bước 7: giữ Mac thức, chờ API/web sẵn sàng và in link truy cập.
        # caffeinate -i không thay thế việc giữ nắp Mac mở và duy trì mạng.
        if (args.lan or args.tunnel) and sys.platform == "darwin":
            spawn(children, "Giữ Mac thức khi làm host", ["/usr/bin/caffeinate", "-i"], ROOT)
        wait_for_http("http://127.0.0.1:8000/api/health", children)
        wait_for_http("http://127.0.0.1:5173", children)
        say("Đã sẵn sàng: http://localhost:5173 | API: http://localhost:8000/api/docs")
        for url in lan_urls:
            say(f"Máy cùng LAN mở: {url}")
        if public_url:
            say(f"GỬI CHO NHÓM TEST: {public_url}")
        for origin in extra_origins:
            say(f"Đã cho phép origin: {origin}; tunnel cần được bật riêng.")
        say("Giữ cửa sổ này mở. Nhấn Ctrl+C để dừng backend và frontend; DB Docker vẫn được giữ.")
        if not args.no_browser:
            webbrowser.open("http://localhost:5173")
        # Bước 8: theo dõi dịch vụ cho đến khi người dùng nhấn Ctrl+C.
        while True:
            ensure_running(children)
            time.sleep(0.5)
    except KeyboardInterrupt:
        say("Đang dừng các dịch vụ do cửa sổ này khởi chạy…")
        return 0
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        say(f"Không khởi động được: {exc}")
        return 1
    finally:
        if children:
            # Bỏ qua tín hiệu dừng lặp lại để hoàn tất việc dọn tiến trình.
            for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                signal.signal(signum, signal.SIG_IGN)
            stop_children(children)
            say("Đã dừng backend/frontend. Docker và dữ liệu DB không bị xóa.")


if __name__ == "__main__":
    sys.exit(main())
