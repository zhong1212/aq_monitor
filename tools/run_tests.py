#!/usr/bin/env python3
"""Chạy tests/index.html trong Chrome headless qua một máy chủ HTTP tạm, in kết quả."""
import functools, http.server, os, re, shutil, subprocess, sys, threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
chrome = next((c for c in ("google-chrome", "chromium", "chromium-browser") if shutil.which(c)), None)
if not chrome:
    sys.exit("Không tìm thấy Chrome/Chromium")
Handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
Handler.log_message = lambda *a: None
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_address[1]}/tests/index.html"
dom = subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-sandbox",
                      "--virtual-time-budget=20000", "--dump-dom", url],
                     capture_output=True, text=True, timeout=120).stdout
srv.shutdown()
m = re.search(r'<pre id="out">(.*?)</pre>', dom, re.S)
text = m.group(1) if m else dom
print(text.replace("&gt;", ">").replace("&lt;", "<").replace("&amp;", "&"))
r = re.search(r"RESULT (\d+)/(\d+)", text)
sys.exit(0 if r and r.group(1) == r.group(2) else 1)
