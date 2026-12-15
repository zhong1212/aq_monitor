#!/usr/bin/env python3
"""latency_ws.py - Do do tre POST /api/profile -> khung WS aq/config/profile (laptop, aq_sim).
Chi dung thu vien chuan. In p50/p95/max (ms)."""
import base64, http.client, json, os, socket, statistics, sys, time
host, port, n = "127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 18080, int(sys.argv[2]) if len(sys.argv) > 2 else 50
s = socket.create_connection((host, port))
key = base64.b64encode(os.urandom(16)).decode()
s.sendall(f"GET /ws HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
buf = b""
while b"\r\n\r\n" not in buf:
    buf += s.recv(4096)
assert b" 101 " in buf.split(b"\r\n")[0], buf[:80]
buf = buf.split(b"\r\n\r\n", 1)[1]
def frame():
    global buf
    while True:
        if len(buf) >= 2:
            ln, off = buf[1] & 0x7F, 2
            if ln == 126:
                if len(buf) < 4: ln = None
                else: ln, off = int.from_bytes(buf[2:4], "big"), 4
            if ln is not None and len(buf) >= off + ln:
                p, buf = buf[off:off + ln], buf[off + ln:]
                return json.loads(p)
        buf += s.recv(65536)
s.settimeout(0.3)
try:
    while True: frame()          # bo snapshot ban dau
except socket.timeout:
    pass
s.settimeout(5)
lat = []
for i in range(n):
    prof = ["tre_em", "hen_suyen"][i % 2]
    t0 = time.perf_counter()
    c = http.client.HTTPConnection(host, port); c.request("POST", "/api/profile", json.dumps({"profile": prof}))
    assert c.getresponse().status == 200
    while True:
        m = frame()
        if m["topic"] == "aq/config/profile" and m["data"]["profile"] == prof:
            lat.append((time.perf_counter() - t0) * 1000); break
lat.sort()
print(f"n={n} p50={statistics.median(lat):.2f} ms p95={lat[int(0.95*n)-1]:.2f} ms max={lat[-1]:.2f} ms")
