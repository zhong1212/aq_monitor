#!/usr/bin/env bash
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$ROOT/.venv/bin/python"
[ -x "$PY" ] || { echo "Chưa cài đặt. Chạy trước: kiem_tra_thiet_bi/cai_dat.sh"; exit 1; }
PORT="$("$ROOT/kiem_tra_thiet_bi/tim_cong.sh")" || { echo "Không thấy mạch. Cắm cáp vào cổng COM/UART rồi thử lại, hoặc đặt PORT=/dev/ttyACM0"; exit 1; }
[ -w "$PORT" ] || { echo "Chưa có quyền đọc $PORT, cần mật khẩu sudo:"; sudo chmod a+rw "$PORT"; }
LOG="$ROOT/kiem_tra_thiet_bi/logs/${1:-trong_nha}.csv"
CMD=("$PY" "$ROOT/kiem_tra_thiet_bi/tools/app_bridge.py" --port "$PORT" --ai-dir "$ROOT/ai" --out "$LOG")
if command -v systemd-inhibit >/dev/null && systemd-inhibit --what=idle true >/dev/null 2>&1; then
  exec systemd-inhibit --what=sleep:idle:handle-lid-switch --why="AirGuard-E9 dang ghi log" "${CMD[@]}"
fi
exec "${CMD[@]}"
