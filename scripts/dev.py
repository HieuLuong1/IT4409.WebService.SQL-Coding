"""Run local development services together; never initialize the shared database."""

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

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"


def say(message):
    print(f"\n[QueryX] {message}", flush=True)


def require_command(name):
    command = shutil.which(name)
    if not command:
        raise RuntimeError(f"Chưa tìm thấy {name}. Hãy cài công cụ này rồi chạy lại.")
    return command


def port_available(port):
    for family, address in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(family, socket.SOCK_STREAM) as probe:
                # A just-stopped server may still have connections in TIME_WAIT.
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                probe.bind((address, port))
        except OSError as exc:
            # IPv6 may be unavailable on some machines.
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
    # Accessing port also validates its syntax and range.
    _ = parsed.port
    return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")


def lan_addresses(explicit=None):
    if explicit:
        addresses = [explicit]
    elif sys.platform == "darwin":
        addresses = []
        try:
            route = subprocess.check_output(["/sbin/route", "-n", "get", "default"], text=True)
            match = re.search(r"interface:\s*(\S+)", route)
            interfaces = subprocess.check_output(["/sbin/ifconfig", "-l"], text=True).split()
            # Prefer the default physical interface, then other Ethernet/Wi-Fi interfaces.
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
            # UDP connect selects a local interface without sending a packet.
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
    raw = os.environ.get("CORS_ORIGINS")
    if raw is None:
        for line in (BACKEND / ".env").read_text().splitlines():
            match = re.match(r"\s*(?:export\s+)?CORS_ORIGINS\s*=\s*(.*)", line)
            if match:
                raw = " ".join(shlex.split(match[1], comments=True))
    return [origin.strip() for origin in (raw or "").split(",") if origin.strip()]


def host_environments(origins):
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
    # All clients use the host's /api proxy instead of their own localhost backend.
    frontend_env = {**os.environ, "VITE_API_BASE_URL": ""}
    hosts = os.environ.get("__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS", "").split(",")
    hosts += [urlsplit(normalize_origin(origin)).hostname for origin in origins]
    frontend_env["__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS"] = ",".join(
        dict.fromkeys(host for host in hosts if host)
    )
    return backend_env, frontend_env


def spawn(children, label, command, cwd, env=None):
    say(f"Đang chạy {label}…")
    # Each service owns a process group, including its reloader and worker children.
    process = subprocess.Popen(command, cwd=cwd, env=env, start_new_session=True)
    children.append((label, process))
    return process


def ensure_running(children):
    for label, process in children:
        if process.poll() is not None:
            raise RuntimeError(f"{label} đã dừng (mã {process.returncode}). Xem lỗi phía trên.")


def tunnel_origin(output):
    match = re.search(r"https://[a-z0-9]+(?:-[a-z0-9]+)*\.trycloudflare\.com\b", output)
    return match[0] if match else None


def start_tunnel(children, command):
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
            output = os.pread(log.fileno(), 1024 * 1024, 0).decode(errors="replace")
            origin = tunnel_origin(output)
            if origin and process.poll() is None:
                return origin
            if process.poll() is not None:
                break
            time.sleep(0.5)
        raise RuntimeError(f"Chưa tạo được tunnel. Cloudflared: {output[-2000:]}")


def wait_for_http(url, children, timeout=90):
    deadline = time.monotonic() + timeout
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
        # Also clean up any workers surviving their parent process.
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()


def main():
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
        if args.check:
            say("Đủ công cụ và file cấu hình; cổng 8000, 5173 đang trống. Chưa bật dịch vụ nào.")
            for url in lan_urls:
                say(f"Địa chỉ LAN sẽ dùng: {url}")
            return 0
        start_docker(commands["docker"])
        say("Đang bật PostgreSQL Docker và chờ sẵn sàng…")
        subprocess.run([*compose, "up", "-d", "--wait", "sandbox-db"], cwd=ROOT, check=True)
        if not (FRONTEND / "node_modules" / ".bin" / "vite").is_file():
            say("Lần đầu: đang cài thư viện frontend…")
            subprocess.run([commands["npm"], "ci"], cwd=FRONTEND, check=True)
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
            for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                signal.signal(signum, signal.SIG_IGN)
            stop_children(children)
            say("Đã dừng backend/frontend. Docker và dữ liệu DB không bị xóa.")


if __name__ == "__main__":
    sys.exit(main())
