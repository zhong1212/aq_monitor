#!/usr/bin/env bash
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$ROOT/.venv/bin/python"
[ -x "$PY" ] || { echo "Chưa cài đặt. Chạy trước: kiem_tra_thiet_bi/cai_dat.sh"; exit 1; }
PORT="${PORT:-$("$ROOT/kiem_tra_thiet_bi/tim_cong.sh")}" || { echo "Không thấy mạch. Cắm cáp USB hoặc đặt PORT=/dev/ttyACM0"; exit 1; }
[ -w "$PORT" ] || { echo "Chưa có quyền ghi $PORT, cần mật khẩu sudo:"; sudo chmod a+rw "$PORT"; }
exec "$PY" "$ROOT/kiem_tra_thiet_bi/tools/xem_cam_bien.py" "$PORT"
