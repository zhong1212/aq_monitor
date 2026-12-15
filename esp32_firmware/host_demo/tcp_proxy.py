#!/usr/bin/env python3
"""tcp_proxy.py - chuyen tiep 127.0.0.1:<lport> -> 127.0.0.1:<dport>.
Dung trong kiem thu de gia lap 'broker tat/bat' (kill proxy) ma khong dung den dich vu he thong."""
import socket, sys, threading
lport, dport = int(sys.argv[1]), int(sys.argv[2])
def pipe(a, b):
    try:
        while (d := a.recv(4096)):
            b.sendall(d)
    except OSError:
        pass
    finally:
        for s in (a, b):
            try: s.close()
            except OSError: pass
ls = socket.socket(); ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
ls.bind(("127.0.0.1", lport)); ls.listen(8)
while True:
    c, _ = ls.accept()
    u = socket.create_connection(("127.0.0.1", dport))
    threading.Thread(target=pipe, args=(c, u), daemon=True).start()
    threading.Thread(target=pipe, args=(u, c), daemon=True).start()
