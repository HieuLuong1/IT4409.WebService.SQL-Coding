"""Run local development services together; never initialize the shared database."""

import argparse
import errno
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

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


def spawn(children, label, command, cwd):
    say(f"Đang chạy {label}…")
    # Each service owns a process group, including its reloader and worker children.
    process = subprocess.Popen(command, cwd=cwd, start_new_session=True)
    children.append((label, process))
    return process


def ensure_running(children):
    for label, process in children:
        if process.poll() is not None:
            raise RuntimeError(f"{label} đã dừng (mã {process.returncode}). Xem lỗi phía trên.")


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
    args = parser.parse_args()
    children = []

    def interrupted(_signum, _frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGHUP, interrupted)
    try:
        commands, compose = prerequisites()
        occupied = [str(port) for port in (8000, 5173) if not port_available(port)]
        if occupied:
            raise RuntimeError(
                f"Cổng {', '.join(occupied)} đang được dùng. "
                "Dừng phiên backend/frontend cũ bằng Ctrl+C rồi chạy lại; không tự tắt tiến trình khác."
            )
        if args.check:
            say("Đủ công cụ và file cấu hình; cổng 8000, 5173 đang trống. Chưa bật dịch vụ nào.")
            return 0
        start_docker(commands["docker"])
        say("Đang bật PostgreSQL Docker và chờ sẵn sàng…")
        subprocess.run([*compose, "up", "-d", "--wait", "sandbox-db"], cwd=ROOT, check=True)
        if not (FRONTEND / "node_modules" / ".bin" / "vite").is_file():
            say("Lần đầu: đang cài thư viện frontend…")
            subprocess.run([commands["npm"], "ci"], cwd=FRONTEND, check=True)
        spawn(
            children,
            "backend",
            [
                commands["uv"],
                "run",
                "--locked",
                "fastapi",
                "dev",
                "app/main.py",
                "--host",
                "127.0.0.1",
                "--port",
                "8000",
            ],
            BACKEND,
        )
        spawn(
            children,
            "frontend",
            [
                commands["npm"],
                "run",
                "dev",
                "--",
                "--host",
                "127.0.0.1",
                "--port",
                "5173",
                "--strictPort",
            ],
            FRONTEND,
        )
        wait_for_http("http://127.0.0.1:8000/api/health", children)
        wait_for_http("http://127.0.0.1:5173", children)
        say("Đã sẵn sàng: http://localhost:5173 | API: http://localhost:8000/api/docs")
        say("Giữ cửa sổ này mở. Nhấn Ctrl+C để dừng backend và frontend; DB Docker vẫn được giữ.")
        if not args.no_browser:
            webbrowser.open("http://localhost:5173")
        while True:
            ensure_running(children)
            time.sleep(0.5)
    except KeyboardInterrupt:
        say("Đang dừng các dịch vụ do cửa sổ này khởi chạy…")
        return 0
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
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
