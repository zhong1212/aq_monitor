#!/usr/bin/env bash
# misra_check.sh - Kiem tra MISRA C:2012 cho phan loi firmware (cppcheck + addon misra)
# Phan aq_net/main goi ESP-IDF: can include cua ESP-IDF moi quet duoc (xem docs).
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
command -v cppcheck >/dev/null || { echo "Chua cai cppcheck"; exit 2; }
mapfile -t FILES < <(find "$ROOT/components/aq_core/src" -name '*.c' | sort)
BD=$(mktemp -d)
trap 'rm -r -- "$BD"' EXIT
OUT=$(cppcheck --addon=misra --cppcheck-build-dir="$BD" --enable=style,warning,portability --std=c11 -q \
      --suppress=missingIncludeSystem -I"$ROOT/components/aq_core/include" \
      --suppressions-list="$ROOT/tools/misra_suppressions.txt" \
      --template='{file}:{line}: [{id}] {message}' "${FILES[@]}" 2>&1)
N=$(printf '%s\n' "$OUT" | grep -c '\[' || true)
echo "MISRA C:2012 - so file: ${#FILES[@]} (cppcheck $(cppcheck --version | awk '{print $2}'))"
printf '%s\n' "$OUT" | grep '\[' | sed "s|$ROOT/||"
if [[ "$N" -eq 0 ]]; then echo "KET QUA: 0 vi pham ngoai danh sach ngoai le da duyet."; exit 0; fi
echo "KET QUA: $N vi pham can sua hoac xin ngoai le."; exit 1
