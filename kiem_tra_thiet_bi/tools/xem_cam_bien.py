import sys
import time

import serial

TEN = {10: "PMS7003 (5V)", 11: "SCD41 (3.3V)", 12: "SHT31 (3.3V)"}


def main():
    s = serial.Serial(sys.argv[1], 115200, timeout=2)
    print("Đang đọc", sys.argv[1], "- thoát bằng Ctrl+C")
    truoc = {}
    while True:
        d = s.readline().decode("utf-8", "replace").strip()
        if d.startswith("INFO,"):
            print("   ", d[5:])
        if not d.startswith("DATA,"):
            continue
        p = d.split(",")[1:]
        if len(p) < 13:
            continue
        gio = time.strftime("%H:%M:%S")
        trang = []
        for i, n in TEN.items():
            ok = p[i] == "1"
            trang.append(f"{n}: {'CHẠY' if ok else 'TẮT '}")
            if i in truoc and truoc[i] != ok:
                print(f"*** {gio} {n} vừa {'CHẠY LẠI' if ok else 'MẤT TÍN HIỆU'} ***")
            truoc[i] = ok
        print(gio, " | ".join(trang), f"| PM2.5 {p[2]} CO2 {p[5]} T {p[8]}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
