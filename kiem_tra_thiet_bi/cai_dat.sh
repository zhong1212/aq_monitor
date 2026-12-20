#!/usr/bin/env bash
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PY="${PYTHON:-python3}"
if ! command -v "$PY" >/dev/null; then
  echo "Chưa có python3. Chạy: sudo apt install -y python3 python3-venv python3-pip"
  exit 1
fi
echo "Dùng $("$PY" --version)"
if [ ! -x .venv/bin/python ]; then
  "$PY" -m venv .venv || { echo "Thiếu python3-venv. Chạy: sudo apt install -y python3-venv"; exit 1; }
fi
.venv/bin/pip install --upgrade pip >/dev/null
.venv/bin/pip install -r kiem_tra_thiet_bi/requirements.txt
if ! .venv/bin/pip install -r kiem_tra_thiet_bi/requirements-ai.txt; then
  echo "Không cài được ai-edge-litert (thường do Python quá mới)."
  echo "Phần số đo và dự báo vẫn chạy; phát hiện bất thường sẽ tắt."
  echo "Muốn đủ AI: cài Python 3.12 rồi chạy lại: PYTHON=python3.12 kiem_tra_thiet_bi/cai_dat.sh (xóa thư mục .venv trước)"
fi
if ! id -nG | grep -qw dialout; then
  echo
  echo "Tài khoản chưa có quyền dùng cổng USB. Chạy: sudo usermod -aG dialout \$USER"
  echo "rồi đăng xuất và đăng nhập lại Linux."
fi
echo
echo "Cài xong. Bước tiếp: kiem_tra_thiet_bi/nap_firmware.sh rồi kiem_tra_thiet_bi/chay.sh"
