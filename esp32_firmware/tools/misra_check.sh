#!/usr/bin/env bash
# misra_check.sh - Kiem tra MISRA C:2012 cho TOAN BO firmware (cppcheck + addon misra)
#
#   Phan 1: aq_core  - C thuan, quet doc lap (khong can ESP-IDF).
#   Phan 2: aq_net + main - quet voi include/macro that cua ESP-IDF, lay tu
#           compile_commands.json cua lan "idf.py build" (doi so 1, mac dinh
#           /tmp/aq_idf_build). Chua build -> bao loi, khong bao "dat".
#
# Ngoai le da duyet: tools/misra_suppressions.txt (theo file) va chu thich
# "cppcheck-suppress ... ; DEV-xx" ngay tai dong (giai thich: docs/MISRA_C.md).
# Khong quet: host_test/, host_demo/ (cong cu chay tren laptop, khong nap vao chip)
# va ma nguon ESP-IDF / managed_components (cua Espressif).
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
IDF_BUILD="${1:-/tmp/aq_idf_build}"
command -v cppcheck >/dev/null || { echo "Chua cai cppcheck"; exit 2; }
[[ -f "$IDF_BUILD/compile_commands.json" ]] || {
    echo "Thieu $IDF_BUILD/compile_commands.json - chay: idf.py -B $IDF_BUILD build"; exit 2; }

BD=$(mktemp -d)
trap 'rm -r -- "$BD"' EXIT
# cppcheck 2.19 bo qua chu thich cppcheck-suppress khi duong dan co ky tu
# ngoai ASCII (thu muc "HUST- NHÚNG") -> quet qua symlink co ten ASCII.
FW="$BD/fw"
ln -s "$ROOT" "$FW"

COMMON=(--addon=misra --enable=style,warning,portability --std=c11 --inline-suppr -q
        --suppress=missingIncludeSystem
        --suppressions-list="$FW/tools/misra_suppressions.txt"
        --template='{file}:{line}: [{id}] {message}')

mapfile -t CORE < <(find "$FW/components/aq_core/src" -name '*.c' | sort)
OUT1=$(cppcheck "${COMMON[@]}" --cppcheck-build-dir="$(mkdir "$BD/b1" && echo "$BD/b1")" \
       -I"$FW/components/aq_core/include" "${CORE[@]}" 2>&1)

sed "s|$ROOT|$FW|g" "$IDF_BUILD/compile_commands.json" > "$BD/cc.json"
mapfile -t NET < <(find "$FW/components/aq_net/src" "$FW/main" -name '*.c' | sort)
OUT2=$(cppcheck "${COMMON[@]}" --cppcheck-build-dir="$(mkdir "$BD/b2" && echo "$BD/b2")" \
       --project="$BD/cc.json" --library=posix \
       --file-filter='*/aq_net/src/*.c' --file-filter='*/main/*.c' 2>&1)

# Chi giu ket qua thuoc ma nguon cua nhom (bo header ESP-IDF, managed_components).
RES=$(printf '%s\n%s\n' "$OUT1" "$OUT2" | grep -F "$FW/" | grep -v '/managed_components/' \
      | grep '\[' | sed "s|$FW/||" | sort -u)
N=0
[[ -n "$RES" ]] && N=$(printf '%s\n' "$RES" | wc -l)

echo "MISRA C:2012 - cppcheck $(cppcheck --version | awk '{print $2}')"
echo "  aq_core       : ${#CORE[@]} file (.c)"
echo "  aq_net + main : ${#NET[@]} file (.c), cau hinh tu $IDF_BUILD"
[[ -n "$RES" ]] && printf '%s\n' "$RES"
if [[ "$N" -eq 0 ]]; then echo "KET QUA: 0 vi pham ngoai danh sach ngoai le da duyet."; exit 0; fi
echo "KET QUA: $N vi pham can sua hoac xin ngoai le."; exit 1
