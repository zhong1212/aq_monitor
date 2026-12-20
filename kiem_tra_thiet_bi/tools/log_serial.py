import argparse
import datetime as dt
import os
import time

import serial

TZ = dt.timezone(dt.timedelta(hours=7))
COLS = ("host_time,uptime_s,pm1,pm25,pm10,pm25_cf1,co2,temp_scd,rh_scd,"
        "temp_sht,rh_sht,pms_ok,scd_ok,sht_ok,pms_frames,pms_bad,scd_crc_bad")
N_FIELDS = len(COLS.split(",")) - 1


def fmt(v, nd=0):
    try:
        x = float(v)
    except ValueError:
        return "--"
    if x != x:
        return "--"
    return f"{x:.{nd}f}"


def open_port(port):
    while True:
        try:
            link = serial.Serial()
            link.port = port
            link.baudrate = 115200
            link.timeout = 2
            link.dtr = False
            link.rts = False
            link.open()
            print(f"Đã mở {port}")
            return link
        except serial.SerialException as e:
            print(f"Chưa mở được {port} ({e}); thử lại sau 3 giây")
            time.sleep(3)


def main():
    ap = argparse.ArgumentParser(description="Ghi số đo từ firmware sensor_check ra CSV")
    ap.add_argument("--port", required=True, help="ví dụ /dev/ttyACM0 hoặc /dev/ttyUSB0")
    ap.add_argument("--out", help="file CSV; mặc định logs/sensor_<ngày_giờ>.csv")
    ap.add_argument("--note", default="", help="ghi chú cho lần đo, ví dụ 'ngoai_ban_cong'")
    a = ap.parse_args()
    out = a.out or os.path.join("logs", f"sensor_{dt.datetime.now(TZ):%Y%m%d_%H%M}.csv")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    marks = out[:-4] + "_marks.csv"
    new = not os.path.exists(out)
    rows = 0
    with open(out, "a", encoding="utf-8") as f, open(marks, "a", encoding="utf-8") as fm:
        if new:
            f.write(COLS + "\n")
            f.flush()
        print(f"Ghi vào {out} (Ctrl+C để dừng)")
        link = open_port(a.port)
        while True:
            try:
                raw = link.readline()
            except serial.SerialException:
                print("Mất kết nối cổng, đang nối lại...")
                link.close()
                link = open_port(a.port)
                continue
            except KeyboardInterrupt:
                print(f"\nDừng. Đã ghi {rows} dòng vào {out}")
                return
            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            now = dt.datetime.now(TZ).isoformat(timespec="seconds")
            if line.startswith("DATA,"):
                p = line.split(",")[1:]
                if len(p) != N_FIELDS:
                    continue
                f.write(now + "," + ",".join(p) + "\n")
                f.flush()
                rows += 1
                ok = "OK" if p[10:13] == ["1", "1", "1"] else f"LỖI pms={p[10]} scd={p[11]} sht={p[12]}"
                print(f"{now[11:19]} PM2.5 {fmt(p[2]):>4} PM10 {fmt(p[3]):>4} | CO2 {fmt(p[5]):>5} | "
                      f"T sht {fmt(p[8],1)} scd {fmt(p[6],1)} | RH sht {fmt(p[9])} scd {fmt(p[7])} | {ok}")
            elif line.startswith("MARK,"):
                fm.write(f"{now},{line.split(',')[1]},{a.note}\n")
                fm.flush()
                print(f"{now[11:19]} *** ĐÃ ĐÁNH DẤU (nút SW2) ***")
            elif line.startswith("INFO,") or line.startswith("HEADER,"):
                print(line)


if __name__ == "__main__":
    main()
