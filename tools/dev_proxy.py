#!/usr/bin/env python3
"""Chạy app trên laptop và nối với thiết bị (aq_sim hoặc ESP32 thật) không cần nạp lại firmware.

  python3 tools/dev_proxy.py --device http://127.0.0.1:8080      # aq_sim
  python3 tools/dev_proxy.py --device http://192.168.1.50        # ESP32-S3 trong LAN
  -> mở http://<IP laptop>:8000/ trên điện thoại cùng Wi-Fi

Phục vụ tệp tĩnh của app; chuyển /api/* sang thiết bị (cùng origin nên không vướng
CORS/mixed content). WebSocket /ws không được chuyển: app tự chuyển sang hỏi
GET /api/latest mỗi 3 s (chế độ "HTTP dự phòng" giống firmware).
"""
import argparse, functools, http.server, os, urllib.error, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Handler(http.server.SimpleHTTPRequestHandler):
    device = ""

    def _proxy(self, method):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else None
        req = urllib.request.Request(self.device + self.path, data=body, method=method,
                                     headers={"Content-Type": self.headers.get("Content-Type", "application/json")})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                code, data = r.status, r.read()
        except urllib.error.HTTPError as e:
            code, data = e.code, e.read()
        except OSError as e:
            code, data = 502, ('{"error":"khong ket noi duoc thiet bi: %s"}' % e).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith("/api/"):
            return self._proxy("GET")
        if self.path == "/ws":
            self.send_error(404, "WebSocket khong duoc chuyen tiep")
            return
        return super().do_GET()

    def do_POST(self):
        if self.path.startswith("/api/"):
            return self._proxy("POST")
        self.send_error(404)

    def log_message(self, *a):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", default="http://127.0.0.1:8080")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    Handler.device = a.device.rstrip("/")
    h = functools.partial(Handler, directory=ROOT)
    print(f"App: http://0.0.0.0:{a.port}/  ->  thiet bi {Handler.device}")
    http.server.ThreadingHTTPServer(("0.0.0.0", a.port), h).serve_forever()


if __name__ == "__main__":
    main()
