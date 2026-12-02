#!/usr/bin/env python3
# atpeer.py <port> "wait:text" ...   terminal on the Eurit's RS232 port
import socket, sys, time, threading
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(('127.0.0.1', int(sys.argv[1]))); s.listen(1)
c, _ = s.accept(); t0 = time.time()
def rd():
    while d := c.recv(256): print('%6.1f <' % (time.time() - t0), d, flush=True)
threading.Thread(target=rd, daemon=True).start()
for a in sys.argv[2:]:
    w, _, t = a.partition(':'); time.sleep(float(w)); print('%6.1f >' % (time.time() - t0), t, flush=True)
    for ch in t.encode().decode('unicode_escape').encode('latin1'): c.send(bytes([ch])); time.sleep(0.02)
time.sleep(60)
