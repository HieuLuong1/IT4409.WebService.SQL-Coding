#!/usr/bin/env bash
set -e

ROOM_ID=${1:-34}
VUS_LIST=${2:-"2 5 10"}
CONTAINER="sql-arena-sandbox-db-1"
OUT_DIR="tests/load/results"
CSV_FILE="$OUT_DIR/ram_trace.csv"

mkdir -p "$OUT_DIR"

# Tự động tạo quick-ram.js nếu thư mục chưa có
if [ ! -f tests/load/quick-ram.js ]; then
  cat << 'JSEOF' > tests/load/quick-ram.js
import http from 'k6/http';
import { sleep } from 'k6';
import { SharedArray } from 'k6/data';
import exec from 'k6/execution';

const baseUrl = (__ENV.BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
const vus = Number(__ENV.VUS || 2);
const roomId = Number(__ENV.ROOM_ID);
const roomCode = __ENV.ROOM_CODE || '';
const holdSeconds = Number(__ENV.HOLD_SECONDS || 25);

const accounts = new SharedArray('accounts', () =>
  JSON.parse(open('./accounts.json'))
);

export const options = {
  scenarios: {
    peak_ram: {
      executor: 'per-vu-iterations',
      vus,
      iterations: 1,
      maxDuration: '5m',
    },
  },
};

export default function () {
  const acc = accounts[exec.vu.idInTest - 1];
  const headers = { 'Content-Type': 'application/json' };

  const loginRes = http.post(
    `${baseUrl}/api/v1/auth/login`,
    JSON.stringify({ username: acc.username, password: acc.password, role: 'student' }),
    { headers }
  );
  if (loginRes.status >= 400) {
    console.error(`[VU ${exec.vu.idInTest}] Login lỗi ${loginRes.status}: ${loginRes.body}`);
    return;
  }
  const loginData = loginRes.json();
  const token = loginData.access_token;
  const userId = Number(loginData.user.id);
  const authHeaders = { ...headers, Authorization: `Bearer ${token}` };

  const joinRes = http.post(
    `${baseUrl}/api/v1/workspace/rooms/${roomId}/attempts`,
    JSON.stringify({ userId, code: roomCode }),
    { headers: authHeaders }
  );
  if (joinRes.status >= 400) {
    console.error(`[VU ${exec.vu.idInTest}] Join lỗi ${joinRes.status}: ${joinRes.body}`);
    return;
  }
  const attempt = joinRes.json();

  const detail = http.get(
    `${baseUrl}/api/v1/workspace/attempts/${attempt.id}?user_id=${userId}`,
    { headers: authHeaders }
  ).json();

  const firstQ = detail.questions?.[0];
  if (firstQ) {
    http.post(
      `${baseUrl}/api/v1/workspace/attempts/${attempt.id}/run`,
      JSON.stringify({ userId, questionId: Number(firstQ.id), query: 'SELECT 1;' }),
      { headers: authHeaders }
    );
  }

  sleep(holdSeconds);

  http.post(
    `${baseUrl}/api/v1/workspace/attempts/${attempt.id}/finish`,
    JSON.stringify({ userId }),
    { headers: authHeaders }
  );
}
JSEOF
fi

sample_once() {
  local phase=$1
  local vus=$2
  local ts=$(date '+%H:%M:%S')
  local d_raw=$(docker stats --no-stream --format "{{.MemUsage}},{{.CPUPerc}},{{.PIDs}}" "$CONTAINER" 2>/dev/null || echo "0MiB / 0MiB,0%,0")
  local pids=$(lsof -ti :8000 2>/dev/null | paste -sd, - || true)
  local be_mib="0.00"
  if [ -n "$pids" ]; then
    be_mib=$(ps -o rss= -p "$pids" | awk '{sum+=$1} END {printf "%.2f", sum/1024}')
  fi
  echo "$ts,$phase,$vus,$d_raw,$be_mib" >> "$CSV_FILE"
}

echo "timestamp,phase,vus,docker_mem,docker_cpu,docker_pids,backend_mib" > "$CSV_FILE"

echo ">>> [1/3] Đang đo mốc nền (Baseline) trong 3 giây..."
for i in 1 2 3; do
  sample_once "baseline" 0
  sleep 1
done

for VUS in $VUS_LIST; do
  echo ">>> [2/3] Đang chạy tải với VUS=$VUS (ROOM_ID=$ROOM_ID)..."
  (
    while true; do
      sample_once "load" "$VUS"
      sleep 1
    done
  ) &
  SAMPLER_PID=$!

  k6 run -e ROOM_ID="$ROOM_ID" -e VUS="$VUS" tests/load/quick-ram.js > "$OUT_DIR/k6_vus_${VUS}.log" 2>&1 || true

  kill "$SAMPLER_PID" 2>/dev/null || true
  wait "$SAMPLER_PID" 2>/dev/null || true

  echo "    Xong VUS=$VUS. Đợi 20s để hệ thống dọn sandbox..."
  sleep 20
done

echo ">>> [3/3] Tổng hợp kết quả:"
python3 - << 'PYEOF' | tee "$OUT_DIR/summary.txt"
import csv, re, math

def to_mib(s):
    m = re.search(r'([\d.]+)\s*([KMG]?i?B)', s.strip())
    if not m: return 0.0
    val, unit = float(m.group(1)), m.group(2)
    factors = {'B': 1/(1024**2), 'KiB': 1/1024, 'KB': 1000/(1024**2),
               'MiB': 1.0, 'MB': (1000**2)/(1024**2),
               'GiB': 1024.0, 'GB': (1000**3)/(1024**2)}
    return val * factors.get(unit, 1.0)

rows = list(csv.DictReader(open("tests/load/results/ram_trace.csv")))
base_rows = [r for r in rows if r["phase"] == "baseline"]

base_db = sum(to_mib(r["docker_mem"].split("/")[0]) for r in base_rows) / len(base_rows)
limit_db = to_mib(base_rows[0]["docker_mem"].split("/")[1])
base_be = sum(float(r["backend_mib"]) for r in base_rows) / len(base_rows)
base_pids = max(int(r["docker_pids"]) for r in base_rows)
base_total = base_db + base_be

print(f"\nMốc nền (Baseline): DB = {base_db:.2f} MiB | Backend = {base_be:.2f} MiB | Tổng = {base_total:.2f} MiB | PIDS = {base_pids}")
print(f"Giới hạn Docker DB: {limit_db:.2f} MiB (Khả dụng cho sinh viên: {limit_db - base_db:.2f} MiB)\n")

header = f"{'VUS (n)':<8} | {'DB Đỉnh':<10} | {'BE Đỉnh':<10} | {'Tổng Đỉnh':<11} | {'Tăng (ΔRAM)':<12} | {'k (MiB/SV)':<11} | {'PIDS Đỉnh':<9}"
print(header)
print("-" * len(header))

vus_values = sorted(set(int(r["vus"]) for r in rows if r["phase"] == "load"))
k_list = []
for v in vus_values:
    sub = [r for r in rows if r["phase"] == "load" and int(r["vus"]) == v]
    peak_db = max(to_mib(r["docker_mem"].split("/")[0]) for r in sub)
    peak_be = max(float(r["backend_mib"]) for r in sub)
    peak_tot = max(to_mib(r["docker_mem"].split("/")[0]) + float(r["backend_mib"]) for r in sub)
    peak_pids = max(int(r["docker_pids"]) for r in sub)
    delta = peak_tot - base_total
    k = delta / v
    k_list.append((v, k, peak_pids))
    warn = " (!)" if peak_pids - base_pids < v else ""
    print(f"{v:<8} | {peak_db:>7.2f} MB | {peak_be:>7.2f} MB | {peak_tot:>8.2f} MB | {delta:>9.2f} MB | {k:>8.2f} MB | {peak_pids:<4}{warn}")

if k_list:
    k_max = max(x[1] for x in k_list)
    if k_max > 0:
        n_max = math.floor((limit_db - base_db) / k_max)
        print(f"\n=> Hệ số xấu nhất k_max = {k_max:.2f} MiB/sinh viên")
        print(f"=> Sức chứa tối đa theo RAM Docker: N_max = floor({limit_db - base_db:.0f} / {k_max:.2f}) = {n_max} sinh viên đồng thời")
    print("Lưu ý: Nếu cột PIDS Đỉnh có dấu (!), kiểm tra file tests/load/results/k6_vus_<n>.log xem có VU nào báo lỗi không.")
PYEOF
