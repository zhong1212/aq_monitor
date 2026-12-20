import argparse
import datetime as dt
import http.server
import json
import math
import os
import socket
import sys
import threading
import time
import urllib.parse
from collections import deque

import serial

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from log_serial import COLS, N_FIELDS, fmt, open_port

TZ = dt.timezone(dt.timedelta(hours=7))
WARMUP_S = 60.0
MIN_SAMPLES = 8
HIST_MAX = 7 * 1440
LEVEL_NAMES = ["Tốt", "Trung bình", "Kém (nhóm nhạy cảm)", "Xấu", "Rất xấu", "Nguy hại"]
BOUNDS = {
    "pm25": [9.0, 35.4, 55.4, 125.4, 225.4],
    "pm10": [54, 154, 254, 354, 424],
    "co2": [799, 1000, 1500, 2000, 5000],
}
PROFILES = {
    "binh_thuong": {"pm25": 3, "pm10": 3, "co2": 3},
    "tre_em": {"pm25": 2, "pm10": 2, "co2": 3},
    "nguoi_cao_tuoi": {"pm25": 2, "pm10": 2, "co2": 2},
    "hen_suyen": {"pm25": 2, "pm10": 3, "co2": 3},
    "phong_hoc": {"pm25": 3, "pm10": 3, "co2": 3},
}
DEBOUNCE_MIN = 3
METRICS = ("pm1", "pm25", "pm10", "co2", "temp", "rh")


def level_of(key, v):
    for i, b in enumerate(BOUNDS[key]):
        if v <= b:
            return i + 1
    return 6


def num(s):
    try:
        x = float(s)
    except ValueError:
        return None
    return None if math.isnan(x) else x


def iso(t):
    return t.isoformat(timespec="seconds")


class Hub:
    def __init__(self, forecaster, edge=None, events_path=None):
        self.lock = threading.Lock()
        self.topics = {}
        self.hist = deque(maxlen=HIST_MAX)
        self.run = deque(maxlen=80)
        self.bucket_min = None
        self.bucket = []
        self.profile = "binh_thuong"
        self.over = 0
        self.t0 = time.time()
        self.samples = 0
        self.mark_ts = None
        self.edge = edge
        self.events = []
        self.fc_hist = deque(maxlen=HIST_MAX)
        self.ai_hist = deque(maxlen=HIST_MAX)
        self.events_path = events_path
        self.forecaster = forecaster
        self.publish("aq/sys/airguard-e9", {"status": "online"})
        self.publish("aq/config/profile", {"ts": iso(dt.datetime.now(TZ)), "profile": self.profile, "source": "bridge"})
        self.publish("aq/ota/status", {"version": "sensor_check", "result": "không có OTA"})

    def publish(self, topic, data):
        self.topics[topic] = data

    def sample(self, t, p, live=True):
        up = num(p[0])
        pms_ok, scd_ok, sht_ok = p[10] == "1", p[11] == "1", p[12] == "1"
        temp = num(p[8]) if sht_ok else num(p[6])
        rh = num(p[9]) if sht_ok else num(p[7])
        s = {
            "t": t, "up": up, "pms_ok": pms_ok, "scd_ok": scd_ok, "sht_ok": sht_ok,
            "pm1": num(p[1]), "pm25": num(p[2]), "pm10": num(p[3]), "co2": num(p[5]),
            "temp_sht": num(p[8]), "rh_sht": num(p[9]), "temp_scd": num(p[6]), "rh_scd": num(p[7]),
        }
        with self.lock:
            self.samples += 1
            if live:
                raw = {"ts": iso(t), "flags": {"pms_ok": pms_ok, "scd_ok": scd_ok, "sht_ok": sht_ok}}
                for k in ("pm1", "pm25", "pm10", "co2"):
                    raw[k] = s[k] if (pms_ok if k != "co2" else scd_ok) else None
                raw["temp"] = temp
                raw["rh"] = rh
                self.publish("aq/sensor/raw", raw)
            m = t.replace(second=0, microsecond=0)
            if self.bucket_min is not None and m != self.bucket_min:
                self.close_minute(live)
            self.bucket_min = m
            if up is not None and up >= WARMUP_S:
                self.bucket.append(s)

    def close_minute(self, live):
        b = self.bucket
        m = self.bucket_min
        self.bucket = []
        pm = [x for x in b if x["pms_ok"] and x["pm25"] is not None]
        sc = [x for x in b if x["scd_ok"] and x["co2"] is not None]
        sh = [x for x in b if x["sht_ok"] and x["temp_sht"] is not None]
        if len(pm) < MIN_SAMPLES or len(sc) < MIN_SAMPLES:
            self.run.clear()
            if self.edge is not None:
                self.edge.reset()
            return
        avg = lambda rows, k: round(sum(r[k] for r in rows) / len(rows), 2)
        rec = {
            "ts": int(m.timestamp()),
            "pm1": avg(pm, "pm1"), "pm25": avg(pm, "pm25"), "pm10": avg(pm, "pm10"),
            "co2": avg(sc, "co2"),
        }
        if len(sh) >= MIN_SAMPLES:
            rec["temp"], rec["rh"] = avg(sh, "temp_sht"), avg(sh, "rh_sht")
        else:
            rec["temp"], rec["rh"] = avg(sc, "temp_scd"), avg(sc, "rh_scd")
        if self.run and rec["ts"] - self.run[-1]["ts"] != 60:
            self.run.clear()
            if self.edge is not None:
                self.edge.reset()
        self.run.append(rec)
        self.hist.append(rec)
        minute = {"ts": iso(m), **{k: rec[k] for k in METRICS}, "flags": {"pms_ok": True, "scd_ok": True}}
        self.publish("aq/sensor/minute", minute)
        self.update_state(rec, m)
        recent = live or time.time() - rec["ts"] < 86400
        if recent and self.forecaster is not None and len(self.run) == 80:
            fc = self.forecaster(list(self.run))
            if fc is not None:
                self.publish("aq/forecast", fc)
                self.fc_hist.append([rec["ts"], fc["pm25"][0], fc["pm25"][1], fc["co2"][0], fc["co2"][1]])
        if recent and self.edge is not None and len(self.run) == 80:
            self.run_edge(m, live)

    def run_edge(self, m, live=True):
        try:
            res, new = self.edge.step(list(self.run))
        except Exception as e:
            print("Lỗi AI biên:", e)
            return
        if res is None:
            return
        self.publish("aq/ai", {"ts": iso(m), **res})
        self.ai_hist.append([int(m.timestamp()), res["ratio"], 1 if res["is_anomaly"] else 0])
        if new is not None and live:
            ev = {"id": len(self.events) + 1, "ts": iso(m), "model": "anomaly-int8 + rca-int8",
                  "score": res["score"], "threshold": res["threshold"], "is_anomaly": True, "cause": res["cause"], "cause_vi": res["cause_vi"],
                  "confidence": res["confidence"], "evidence": res["evidence"], "feedback": None}
            self.events.append(ev)
            self.publish("aq/anomaly", ev)
            print(f"{iso(m)[11:16]} *** AI: BẤT THƯỜNG, điểm {res['ratio']} lần ngưỡng ***")
            if self.events_path:
                new_file = not os.path.exists(self.events_path)
                with open(self.events_path, "a", encoding="utf-8") as f:
                    if new_file:
                        f.write("id,ts,score,cause,confidence,feedback\n")
                    f.write(f"{ev['id']},{ev['ts']},{ev['score']},{ev['cause']},{ev['confidence']},\n")

    def update_state(self, rec, m):
        levels = {k: level_of(k, rec[k]) for k in ("pm25", "pm10", "co2")}
        worst = max(levels, key=levels.get)
        trig = PROFILES[self.profile]
        exceed = any(levels[k] >= trig[k] for k in levels)
        self.over = self.over + 1 if exceed else 0
        alert = "ALERT" if self.over >= DEBOUNCE_MIN else ("PENDING" if self.over > 0 else "NORMAL")
        self.publish("aq/state", {
            "ts": iso(m), "level": levels[worst], "level_name": LEVEL_NAMES[levels[worst] - 1],
            "worst": worst, "alert": alert,
        })

    def history(self, metric, hours):
        cut = time.time() - hours * 3600
        with self.lock:
            pts = [[r["ts"], r[metric]] for r in self.hist if r["ts"] > cut and r.get(metric) is not None]
        if hours > 24:
            agg = {}
            for t, v in pts:
                agg.setdefault(t - t % 600, []).append(v)
            pts = [[t, round(sum(v) / len(v), 2)] for t, v in sorted(agg.items())]
        return pts


def make_forecaster(ai_dir):
    if not ai_dir:
        return None
    sys.path.insert(0, os.path.join(os.path.abspath(ai_dir), "cloud"))
    from forecast_worker import ForecastRuntime
    from team_contract import forecast_payload
    rt = ForecastRuntime()

    def run(rows):
        recs = [{**r, "ok": {"pms": True, "scd": True}} for r in rows]
        try:
            p = rt.predict(recs, tz="Asia/Ho_Chi_Minh")
            return forecast_payload(p) if p is not None else None
        except Exception as e:
            print("Lỗi dự báo:", e)
            return None
    print("Đã nạp model dự báo LightGBM")
    return run


def make_edge(ai_dir):
    if not ai_dir:
        return None
    try:
        from ai_engine import EdgeAI
        e = EdgeAI(ai_dir)
    except Exception as ex:
        print("Không nạp được model AI biên (autoencoder, RCA):", ex)
        print("Cài thêm: ~/aq_ai/ai/.venv/bin/pip install ai-edge-litert")
        return None
    print(f"Đã nạp autoencoder INT8 và RCA INT8, ngưỡng {e.threshold:.4f}")
    return e


def load_csv(hub, path):
    if not os.path.exists(path):
        return
    print("Đang nạp log cũ và tính lại dự báo, AI cho 24 giờ gần nhất (có thể mất vài chục giây)...")
    n = 0
    with open(path, encoding="utf-8") as f:
        next(f, None)
        for line in f:
            parts = line.strip().split(",")
            if len(parts) != N_FIELDS + 1:
                continue
            try:
                t = dt.datetime.fromisoformat(parts[0])
            except ValueError:
                continue
            hub.sample(t, parts[1:], live=False)
            n += 1
    print(f"Đã nạp {n} dòng cũ từ {path} ({len(hub.hist)} phút lịch sử)")
    if hub.forecaster is not None and len(hub.run) == 80 and time.time() - hub.run[-1]["ts"] < 180:
        fc = hub.forecaster(list(hub.run))
        if fc is not None:
            hub.publish("aq/forecast", fc)


def serial_loop(hub, port, out):
    new = not os.path.exists(out)
    with open(out, "a", encoding="utf-8") as f, open(out[:-4] + "_marks.csv", "a", encoding="utf-8") as fm:
        if new:
            f.write(COLS + "\n")
            f.flush()
        link = open_port(port)
        while True:
            try:
                raw = link.readline()
            except serial.SerialException:
                print("Mất kết nối cổng, đang nối lại...")
                link.close()
                link = open_port(port)
                continue
            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            t = dt.datetime.now(TZ)
            now = iso(t)
            if line.startswith("DATA,"):
                p = line.split(",")[1:]
                if len(p) != N_FIELDS:
                    continue
                f.write(now + "," + ",".join(p) + "\n")
                f.flush()
                hub.sample(t, p)
                ok = "OK" if p[10:13] == ["1", "1", "1"] else f"LỖI pms={p[10]} scd={p[11]} sht={p[12]}"
                print(f"{now[11:19]} PM2.5 {fmt(p[2]):>4} | CO2 {fmt(p[5]):>5} | T {fmt(p[8],1)} | RH {fmt(p[9])} | {ok}")
            elif line.startswith("MARK,"):
                with hub.lock:
                    hub.mark_ts = time.time()
                fm.write(f"{now},{line.split(',')[1]},app_bridge\n")
                fm.flush()
                print(f"{now[11:19]} *** ĐÃ ĐÁNH DẤU (nút SW2) ***")
            elif line.startswith("INFO,"):
                print(line)


LCD_PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_lcd.html")


class Handler(http.server.SimpleHTTPRequestHandler):
    hub = None
    app_dir = None

    def translate_path(self, path):
        u = urllib.parse.urlparse(path).path
        if u in ("/", "/index.html"):
            return LCD_PAGE
        if u == "/chart.umd.min.js":
            return os.path.join(os.path.dirname(LCD_PAGE), "chart.umd.min.js")
        if self.app_dir and (u == "/app" or u.startswith("/app/")):
            rel = urllib.parse.unquote(u[4:]).lstrip("/") or "index.html"
            full = os.path.abspath(os.path.join(self.app_dir, rel))
            if full.startswith(os.path.abspath(self.app_dir)):
                return full
        return os.path.join(os.path.dirname(LCD_PAGE), "__khong_co__")

    def log_message(self, *a):
        pass

    def send_json(self, code, body):
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        h = self.hub
        if u.path == "/api/latest":
            with h.lock:
                return self.send_json(200, {"topics": dict(h.topics), "broker": False, "mark_ts": h.mark_ts,
                                            "run_min": len(h.run), "forecast_on": h.forecaster is not None,
                                            "edge_on": h.edge is not None, "events": list(reversed(h.events))[:5]})
        if u.path == "/api/health":
            with h.lock:
                return self.send_json(200, {"broker": False, "uptime_s": int(time.time() - h.t0), "ws_clients": 0,
                                            "hist_points": len(h.hist), "samples": h.samples, "bridge": True})
        if u.path == "/api/history":
            metric = q.get("metric", [""])[0]
            try:
                hours = int(q.get("hours", ["24"])[0])
            except ValueError:
                hours = 0
            if metric not in METRICS:
                return self.send_json(400, {"error": "metric khong hop le"})
            if not 1 <= hours <= 168:
                return self.send_json(400, {"error": "hours phai 1..168"})
            return self.send_json(200, {"metric": metric, "points": h.history(metric, hours)})
        if u.path in ("/api/forecast_history", "/api/ai_history"):
            try:
                hours = int(q.get("hours", ["24"])[0])
            except ValueError:
                hours = 24
            cut = time.time() - max(1, min(hours, 168)) * 3600
            with h.lock:
                src = h.fc_hist if u.path == "/api/forecast_history" else h.ai_hist
                pts = [p for p in src if p[0] > cut]
                body = {"points": pts}
                if u.path == "/api/ai_history":
                    body["threshold"] = h.edge.threshold if h.edge is not None else None
            return self.send_json(200, body)
        if u.path == "/api/anomalies":
            with h.lock:
                return self.send_json(200, {"events": list(reversed(h.events))[:50]})
        if u.path == "/api/profile":
            return self.send_json(200, {"profile": h.profile, "allowed": list(PROFILES)})
        if u.path == "/ws":
            return self.send_json(404, {"error": "khong co WebSocket, dung HTTP"})
        return super().do_GET()

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"null")
        except json.JSONDecodeError:
            body = None
        h = self.hub
        if u.path == "/api/profile":
            p = body.get("profile") if isinstance(body, dict) else None
            if p not in PROFILES:
                return self.send_json(400, {"error": "profile khong hop le"})
            with h.lock:
                h.profile = p
                h.over = 0
                h.publish("aq/config/profile", {"ts": iso(dt.datetime.now(TZ)), "profile": p, "source": "web"})
            return self.send_json(200, {"profile": p, "published": True})
        if u.path == "/api/anomalies/feedback":
            if not isinstance(body, dict) or not isinstance(body.get("id"), int) or not isinstance(body.get("correct"), bool):
                return self.send_json(400, {"error": "body khong hop le"})
            with h.lock:
                ev = next((e for e in h.events if e["id"] == body["id"]), None)
                if ev is None:
                    return self.send_json(404, {"error": "khong co su kien"})
                ev["feedback"] = body["correct"]
                if h.events_path:
                    with open(h.events_path[:-4] + "_feedback.csv", "a", encoding="utf-8") as f:
                        f.write(f"{ev['id']},{ev['ts']},{ev['cause']},{int(body['correct'])}\n")
            return self.send_json(200, {"ok": True})
        if u.path == "/api/ota/check":
            return self.send_json(503, {"error": "ban kiem tra khong co OTA"})
        return self.send_json(404, {"error": "khong co duong dan"})


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def main():
    ap = argparse.ArgumentParser(description="Cầu nối: mạch qua USB -> app AirGuard-E9 trên điện thoại")
    ap.add_argument("--port", required=True, help="cổng của mạch, ví dụ /dev/ttyACM0")
    ap.add_argument("--app-dir", help="tùy chọn: app đầy đủ của nhánh nguoi4/app-demo, mở ở /app/?src=device")
    ap.add_argument("--ai-dir", help="thư mục ai/ của nhánh nguoi3/ai-ota (để có dự báo)")
    ap.add_argument("--out", default="logs/trong_nha.csv", help="file log, ghi tiếp nếu đã có")
    ap.add_argument("--http", type=int, default=8080)
    a = ap.parse_args()
    if a.app_dir and not os.path.exists(os.path.join(a.app_dir, "index.html")):
        sys.exit(f"Không thấy index.html trong {a.app_dir}")
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    hub = Hub(make_forecaster(a.ai_dir), make_edge(a.ai_dir), a.out[:-4] + "_ai.csv")
    load_csv(hub, a.out)
    Handler.hub = hub
    Handler.app_dir = os.path.abspath(a.app_dir) if a.app_dir else None
    srv = None
    for port in range(a.http, a.http + 10):
        try:
            srv = http.server.ThreadingHTTPServer(("0.0.0.0", port), Handler)
            break
        except OSError:
            print(f"Cổng {port} đang bận (có thể còn một cầu nối khác đang chạy), thử cổng {port + 1}")
    if srv is None:
        sys.exit("Không mở được cổng web nào. Tắt cầu nối cũ bằng: pkill -f app_bridge.py")
    a.http = port
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    ip = lan_ip()
    print(f"App: http://{ip}:{a.http}   (điện thoại phải cùng Wi-Fi với laptop)")
    print(f"Trên laptop: http://127.0.0.1:{a.http}")
    print(f"Ghi log vào {a.out} (Ctrl+C để dừng)")
    try:
        serial_loop(hub, a.port, a.out)
    except KeyboardInterrupt:
        print("\nDừng.")
        srv.shutdown()


if __name__ == "__main__":
    main()
