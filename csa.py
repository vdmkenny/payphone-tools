#!/usr/bin/env python3
"""The management centre's side of a call, on a socket (MAME: -line:exchange:rs232 null_modem -bitb socket.127.0.0.1:4455).

Frames: type, length (type and length included), payload, CRC-16/ARC low byte first."""
import argparse, datetime, socket

def crc(data):
    c = 0
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ 0xa001 if c & 1 else c >> 1
    return bytes((c & 0xff, c >> 8))

def frame(kind, payload=b""):
    f = bytes((kind, len(payload) + 2)) + payload
    return f + crc(f)

def settings(number, skip, delay):
    t = datetime.datetime.now()
    call = t + datetime.timedelta(seconds=delay)
    polls = [(call.hour, call.minute, call.second)]
    # 0x212A: time and date, number to call (11 digits, 0 padded, digit zero is 10), number of call times, alarms to skip before a call, call times
    data = bytes((t.hour, t.minute, t.second, t.day, t.month, t.year % 100))
    digits = bytes(10 if d == "0" else int(d) for d in number)
    data += digits.ljust(11, b"\0")
    data += bytes((len(polls), skip))
    for h, m, s in polls:
        data += bytes((h, m, s))
    return data

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=4455)
ap.add_argument("--number", default="12")
ap.add_argument("--skip", type=int, default=0)
ap.add_argument("--call-in", type=int, default=3600, help="seconds until the phone calls again")
ap.add_argument("--quiet-after", type=float, default=60)
a = ap.parse_args()
srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", a.port)); srv.listen(1); srv.settimeout(a.quiet_after)
con, _ = srv.accept(); con.settimeout(a.quiet_after)
buf = b""

def send(kind, payload=b""):
    f = frame(kind, payload); print("centre", f.hex(" "), flush=True); con.sendall(f)

try:
    while True:
        chunk = con.recv(64)
        if not chunk: break
        buf += chunk
        while len(buf) >= 4:
            # noise at the start and the end of a carrier: look for the next frame
            if buf[0] > 0x0f or buf[1] < 2 or buf[1] > 0x3e:
                buf = buf[1:]
                continue
            if len(buf) < buf[1] + 2: break
            f = buf[:buf[1] + 2]
            ok = crc(f[:-2]) == f[-2:]
            if not ok:
                print("bad   ", f.hex(" "), flush=True)
                buf = buf[1:]
                continue
            buf = buf[len(f):]
            print("phone ", f.hex(" "), flush=True)
            if f[0] == 0:
                send(0x01)
            elif f[0] == 3 and f[2] in (0x04, 0x06, 0x08):  # installation, return to service, report
                send(0x03, bytes((f[2] + 1,)) + settings(a.number, a.skip, a.call_in))
            elif f[0] == 3 and f[2] in (0x0a, 0x0b):  # alarm: the phone takes 0x0C or 0x0D (0x2262)
                send(0x03, bytes((f[2] + 2,)))
            elif f[0] == 2:
                send(0x0e)
except socket.timeout:
    print("no more data")
