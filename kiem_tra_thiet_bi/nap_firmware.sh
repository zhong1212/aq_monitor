#!/usr/bin/env bash
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DIR="$ROOT/kiem_tra_thiet_bi/sensor_check/prebuilt"
PY="$ROOT/.venv/bin/python"
[ -x "$PY" ] || { echo "Chưa cài đặt. Chạy trước: kiem_tra_thiet_bi/cai_dat.sh"; exit 1; }
PORT="$("$ROOT/kiem_tra_thiet_bi/tim_cong.sh")" || { echo "Không thấy mạch. Cắm cáp vào cổng COM/UART rồi thử lại, hoặc đặt PORT=/dev/ttyACM0"; exit 1; }
APP="$DIR/sensor_check.bin"
[ "$1" = "thu" ] && APP="$DIR/sensor_check_thu.bin"
[ "$1" = "ai" ] && { BOOT="$ROOT/ai/firmware/release/bootloader.bin"; PART="$ROOT/ai/firmware/release/partitions.bin"; APP="$ROOT/ai/firmware/release/firmware.bin"; }
BOOT="${BOOT:-$DIR/bootloader.bin}"
PART="${PART:-$DIR/partition-table.bin}"
[ -w "$PORT" ] || { echo "Chưa có quyền ghi $PORT, cần mật khẩu sudo:"; sudo chmod a+rw "$PORT"; }
echo "Nạp $(basename "$APP") vào $PORT"
"$PY" -m esptool --chip esp32s3 -p "$PORT" -b 460800 write-flash 0x0 "$BOOT" 0x8000 "$PART" 0x10000 "$APP"
echo
echo "Xong. Rút cáp, cắm nguồn 5 V, điện thoại vào Wi-Fi AirGuard-E9 (mật khẩu airguard9) rồi mở http://192.168.4.1"
echo "Xem cảm biến nào đang chạy (vẫn cắm cáp): kiem_tra_thiet_bi/xem_cam_bien.sh"
