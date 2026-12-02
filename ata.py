#!/usr/bin/env python3
"""Analogue telephone adapter: a MAME "v51" telephone line to SIP.

    ata.py --line 5001 --sip 5071 --number 201 --proxy 127.0.0.1:5060
    icatel -line v51 -bitb socket.127.0.0.1:5001

It is the local exchange of a V5.1 interface (v51.py). One per telephone. Calls go to the proxy, a PBX, or directly to another
adapter. With --password it registers at the PBX and answers its digest
challenges (RFC 3261 and 2617, MD5 or SHA-256). The password can also be in
the environment variable ATA_PASSWORD. The audio is G.711 A-law and is passed
unchanged. Not implemented: DNS SRV records, TLS, NAT traversal.
"""
import argparse, hashlib, math, os, random, re, socket, struct, threading, time
import v51

RATE, FRAME, SILENCE = 8000, 80, 0xd5
INTERDIGIT = 4.0
TONE_HZ, TONE_AMPLITUDE = 425, 0.316                    # E.180: -10 dBm0
OVERLOAD = 1.4355                                       # G.711: +3.14 dBm0
ROWS, COLUMNS = (697, 770, 852, 941), (1209, 1336, 1477, 1633)
KEYS = "123A456B789C*0#D"


def decode(byte):
    byte ^= 0x55
    seg, step = byte >> 4 & 7, byte & 15
    value = ((step << 1) + 33) << (seg - 1) if seg else (step << 1) + 1
    return (value if byte & 0x80 else -value) * OVERLOAD / 4096

ALAW = [decode(b) for b in range(256)]

def encode(x):
    value, seg = int(min(abs(x) / OVERLOAD * 4096, 4095)), 0
    while value >> seg >= 64:
        seg += 1
    code = value >> 1 if value < 32 else (seg + 1) << 4 | value >> (seg + 1) & 15
    return (code | (0x80 if x >= 0 else 0)) ^ 0x55

def level(samples, hz):
    """Amplitude of a sine in the samples."""
    w = 2 * math.pi * hz / RATE
    re_ = sum(v * math.cos(w * i) for i, v in enumerate(samples))
    im_ = sum(v * math.sin(w * i) for i, v in enumerate(samples))
    return 2 * math.hypot(re_, im_) / len(samples)


def tone(name, phase, count):
    """A-law samples of a call progress tone."""
    t = phase / RATE
    if not {"dial": True, "ringback": t % 5 < 1, "busy": t % 0.5 < 0.25}[name]:
        return bytes([SILENCE]) * count
    return bytes(encode(TONE_AMPLITUDE * math.sin(2 * math.pi * TONE_HZ * (phase + i) / RATE)) for i in range(count))


class Dtmf:
    def __init__(self):
        self.history, self.key, self.last = [], None, None

    def feed(self, audio):
        """The key, once, when one was pressed."""
        self.history = (self.history + [ALAW[b] for b in audio])[-240:]
        low = [level(self.history, f) for f in ROWS]
        high = [level(self.history, f) for f in COLUMNS]
        r, c = low.index(max(low)), high.index(max(high))
        power = sum(v * v for v in self.history) / len(self.history)
        key = KEYS[r * 4 + c] if min(low[r], high[c]) > 0.05 and (low[r] ** 2 + high[c] ** 2) / 2 > 0.8 * power else None
        new = key if key and key == self.key and key != self.last else None
        if new or not key:
            self.last = key
        self.key = key
        return new


def serve_line(connection, telephone, lock):
    """A connection from MAME, until it is closed."""
    connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    def write(data):
        try:
            connection.sendall(data)
        except OSError:
            pass
    with lock:
        interface = telephone.connect(write)
    telephone.log("telephone connected")
    try:
        while data := connection.recv(8192):
            with lock:
                interface.feed(data)
    except OSError:
        pass
    with lock:
        interface.stop()
        telephone.interface = None
    connection.close()
    telephone.log("telephone gone")


def digest(challenge, user, password, method, uri, nc, cnonce):
    """The value of an Authorization header, None if the challenge is not understood."""
    c = {k.lower(): (a or b) for k, a, b in re.findall(r'(\w+)\s*=\s*(?:"([^"]*)"|([^\s,]+))', challenge)}
    name = c.get("algorithm", "MD5").upper()
    algorithm = {"MD5": hashlib.md5, "MD5-SESS": hashlib.md5, "SHA-256": hashlib.sha256, "SHA-256-SESS": hashlib.sha256}.get(name)
    if not challenge.lower().startswith("digest") or not algorithm or "nonce" not in c:
        return None
    def h(text):
        return algorithm(text.encode()).hexdigest()
    realm, nonce = c.get("realm", ""), c["nonce"]
    a1 = h(f"{user}:{realm}:{password}")
    if name.endswith("-SESS"):
        a1 = h(f"{a1}:{nonce}:{cnonce}")
    a2 = h(f"{method}:{uri}")
    qop = "auth" if "auth" in re.split(r"[\s,]+", c.get("qop", "")) else None
    if c.get("qop") and not qop:
        return None
    count = f"{nc:08x}"
    response = h(f"{a1}:{nonce}:{count}:{cnonce}:auth:{a2}" if qop else f"{a1}:{nonce}:{a2}")
    out = f'Digest username="{user}", realm="{realm}", nonce="{nonce}", uri="{uri}", response="{response}"'
    if "algorithm" in c:
        out += f", algorithm={c['algorithm']}"
    if "opaque" in c:
        out += f', opaque="{c["opaque"]}"'
    if qop or name.endswith("-SESS"):
        out += (f", qop=auth, nc={count}" if qop else "") + f', cnonce="{cnonce}"'
    return out


class Adapter(v51.Port):
    interface = None

    def __init__(self, a):
        self.a, self.lock = a, threading.RLock()
        self.sip = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sip.bind((a.host, a.sip))
        self.rtp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.rtp.bind((a.host, a.sip + 1000))
        host, port = a.proxy.rsplit(":", 1)
        self.proxy = (host, int(port))
        self.digit_time, self.digits = 0.0, ""
        self.detector, self.heard = Dtmf(), bytearray()
        self.state, self.tone, self.phase = "idle", None, 0
        self.out, self.play = bytearray(), bytearray()
        self.seq, self.stamp, self.ssrc = random.randrange(65536), 0, random.randrange(1 << 32)
        self.dialog, self.media = None, None
        self.domain = a.domain or host
        self.user = a.user or a.number
        self.reg = dict(target=f"sip:{self.domain}", local=f"<sip:{a.number}@{self.domain}>;tag=%08x" % random.randrange(1 << 32),
                        remote=f"<sip:{a.number}@{self.domain}>", id="%016x" % random.randrange(1 << 64), cseq=0,
                        peer=self.proxy, due=0.0, sent=0.0, tries=0, waiting=False, registered=False)
        self.closing = {}                               # calls that are over, for a challenge to their BYE

    def authorize(self, d, msg, method):
        """Answers a challenge, False if that was done already or is not possible."""
        field = {"401": "www-authenticate", "407": "proxy-authenticate"}[msg["first"].split()[1]]
        challenge = msg["headers"].get(field)
        nonce = re.search(r'nonce="([^"]*)"', challenge or "")
        if not self.a.password or not nonce:
            return False
        # the same nonce again means that the password is wrong
        if d.get("nonce") == nonce[1] and method == d.get("challenged"):
            return False
        d.update(challenge=challenge, nonce=nonce[1], nc=0, challenged=method,
                 field="Authorization" if field[0] == "w" else "Proxy-Authorization")
        return self.credentials(d, method)

    def credentials(self, d, method):
        if "challenge" not in d:
            return False
        d["nc"] += 1
        value = digest(d["challenge"], self.user, self.a.password, method, d["target"], d["nc"], "%08x" % random.randrange(1 << 32))
        d["auth"] = value and f"{d['field']}: {value}"
        return bool(value)

    def register(self, new=True):
        g = self.reg
        if new:
            g["cseq"] += 1
            g["branch"], g["tries"] = self.branch(), 0
        g["sent"], g["waiting"] = time.time(), True
        self.request("REGISTER", g["branch"], d=g)

    def register_tick(self, now):
        g = self.reg
        if g["waiting"]:
            if now - g["sent"] > 0.5 * 2 ** g["tries"]:
                if g["tries"] == 6:
                    g["waiting"], g["due"] = False, now + 30
                    if g["registered"] is not None:
                        self.log("no answer from the registrar")
                    g["registered"] = None
                else:
                    g["tries"] += 1
                    self.register(False)
        elif now > g["due"]:
            self.credentials(g, "REGISTER")
            self.register()

    def register_reply(self, msg, code):
        g, h = self.reg, msg["headers"]
        if int(h["cseq"].split()[0]) != g["cseq"] or code < 200:
            return
        if code in (401, 407) and self.authorize(g, msg, "REGISTER"):
            self.register()
            return
        g["waiting"] = False
        for key in ("challenge", "auth", "nonce"):
            g.pop(key, None)
        if code == 423 and h.get("min-expires", "").isdigit():
            self.a.expires = int(h["min-expires"])
            g["due"] = 0
        elif code < 300:
            mine = f"{self.a.host}:{self.a.sip}"
            times = [re.search(r";expires=(\d+)", c) for c in msg["contacts"] if mine in c]
            times = [int(t[1]) for t in times if t] or [int(h.get("expires", self.a.expires))]
            g["due"] = time.time() + max(5, times[0] / 2)
            if not g["registered"]:
                self.log("registered at", self.domain)
            g["registered"] = True
        else:
            self.log("registration refused", code)
            g["registered"], g["due"] = False, time.time() + 60

    def log(self, *what):
        print(f"{time.time() - START:8.2f} {self.a.number}", *what, flush=True)

    def to(self, state, tone=None):
        if state != self.state:
            self.log(state)
        self.state, self.tone, self.phase = state, tone, 0

    # ---- SIP ----
    def sdp(self):
        return (f"v=0\r\no=- 1 1 IN IP4 {self.a.host}\r\ns=-\r\nc=IN IP4 {self.a.host}\r\nt=0 0\r\n"
                f"m=audio {self.a.sip + 1000} RTP/AVP 8\r\na=rtpmap:8 PCMA/8000\r\na=ptime:20\r\n")

    def request(self, method, branch=None, cseq=None, d=None):
        d = d or self.dialog
        body = self.sdp() if method == "INVITE" else ""
        head = [f"{method} {d['target']} SIP/2.0",
                f"Via: SIP/2.0/UDP {self.a.host}:{self.a.sip};branch={branch or self.branch()};rport",
                "Max-Forwards: 70", f"From: {d['local']}", f"To: {d['remote']}",
                f"Call-ID: {d['id']}", f"CSeq: {cseq or d['cseq']} {method}",
                f"Contact: <sip:{self.a.number}@{self.a.host}:{self.a.sip}>"]
        head += [f"Route: {r}" for r in d.get("route", [])]
        if d.get("auth") and method != "CANCEL":
            head.append(d["auth"])
        if method == "REGISTER":
            head.append(f"Expires: {self.a.expires}")
        if body:
            head.append("Content-Type: application/sdp")
        self.send(head, body, d["peer"])

    def branch(self):
        return "z9hG4bK%08x" % random.randrange(1 << 32)

    def send(self, head, body, peer):
        data = "\r\n".join(head + [f"Content-Length: {len(body)}", "", body]).encode()
        self.sip.sendto(data, peer)

    def reply(self, msg, peer, code, reason, body=""):
        h = msg["headers"]
        head = [f"SIP/2.0 {code} {reason}"] + [f"Via: {v}" for v in msg["via"]] + \
               [f"Record-Route: {v}" for v in msg["rr"]]
        to = h["to"] if "tag=" in h["to"] or code == 100 else h["to"] + f";tag={msg.get('tag', 'x')}"
        head += [f"From: {h['from']}", f"To: {to}", f"Call-ID: {h['call-id']}", f"CSeq: {h['cseq']}",
                 f"Contact: <sip:{self.a.number}@{self.a.host}:{self.a.sip}>"]
        if body:
            head.append("Content-Type: application/sdp")
        self.send(head, body, peer)

    def parse(self, data):
        head, _, body = data.decode("utf-8", "replace").partition("\r\n\r\n")
        lines = head.split("\r\n")
        short = {"v": "via", "f": "from", "t": "to", "i": "call-id", "m": "contact"}
        headers, via, rr, contacts = {}, [], [], []
        for text in lines[1:]:
            name, _, value = text.partition(":")
            name = short.get(name.strip().lower(), name.strip().lower())
            value = value.strip()
            if name == "via":
                via.append(value)
            elif name == "record-route":
                rr.append(value)
            else:
                headers[name] = value
                if name == "contact":
                    contacts += value.split(",")
        return dict(first=lines[0], headers=headers, via=via, rr=rr, contacts=contacts, body=body)

    def set_media(self, body):
        c, m = re.search(r"c=IN IP4 (\S+)", body), re.search(r"m=audio (\d+)", body)
        if c and m:
            self.media = (c[1], int(m[1]))

    def contact(self, msg, default):
        m = re.search(r"<([^>]+)>", msg["headers"].get("contact", "")) or re.search(r"(sip:\S+)", msg["headers"].get("contact", ""))
        return m[1] if m else default

    def place(self):
        host, port = self.proxy
        uri = f"sip:{self.digits}@{self.a.domain or f'{host}:{port}'}"
        tag = "%08x" % random.randrange(1 << 32)
        self.dialog = dict(target=uri, uri=uri, local=f"<sip:{self.a.number}@{self.domain if self.a.password else self.a.host}>;tag={tag}", remote=f"<{uri}>",
                           id="%016x" % random.randrange(1 << 64), cseq=1, peer=self.proxy, out=True,
                           branch=self.branch(), answered=False, sent=0, tries=0)
        self.media = None
        self.log("calls", self.digits)
        self.to("calling")
        self.request("INVITE", self.dialog["branch"])
        self.dialog["sent"] = time.time()

    def clear(self):
        """The telephone hung up."""
        d, self.dialog, self.media = self.dialog, None, None
        if d:
            self.dialog = d
            if d["answered"]:
                d["cseq"] += 1
                self.credentials(d, "BYE")
                self.closing = {d["id"]: d}
                self.request("BYE")
            elif d["out"]:
                self.request("CANCEL", d["branch"])
            else:
                self.reply(d["msg"], d["peer"], 603, "Decline")
            self.dialog = None
        self.to("idle")

    def sip_loop(self):
        while True:
            data, peer = self.sip.recvfrom(65535)
            try:
                with self.lock:
                    self.sip_message(self.parse(data), peer)
            except (KeyError, IndexError, ValueError) as e:
                self.log("bad SIP message", repr(e))

    def sip_message(self, msg, peer):
        h, d = msg["headers"], self.dialog
        if msg["first"].startswith("SIP/2.0"):
            code, method = int(msg["first"].split()[1]), h["cseq"].split()[1]
            if method == "REGISTER":
                if h["call-id"] == self.reg["id"]:
                    self.register_reply(msg, code)
                return
            if method == "BYE":
                over = self.closing.pop(h["call-id"], None)
                if over and code in (401, 407) and self.authorize(over, msg, "BYE"):
                    over["cseq"] += 1
                    self.request("BYE", d=over)
                return
            if not d or h["call-id"] != d["id"]:
                # the answer to a call given up: acknowledge it, and end it
                if method == "INVITE" and code >= 200:
                    saved, self.dialog = d, dict(target=self.contact(msg, "sip:x"), local=h["from"], remote=h["to"],
                                                 id=h["call-id"], cseq=int(h["cseq"].split()[0]), peer=peer,
                                                 route=msg["rr"][::-1])
                    self.request("ACK", None if code < 300 else re.search(r"branch=([^;]+)", msg["via"][0])[1])
                    if code < 300:
                        self.dialog["cseq"] += 1
                        self.request("BYE")
                    self.dialog = saved
                return
            if method != "INVITE":
                return
            if int(h["cseq"].split()[0]) != d["cseq"]:
                return                                  # to the request before a challenge
            if code in (401, 407) and not d["answered"]:
                remote, d["remote"] = d["remote"], h["to"]
                self.request("ACK", d["branch"])
                d["remote"] = remote
                if self.authorize(d, msg, "INVITE"):
                    d["cseq"], d["branch"], d["tries"], d["sent"] = d["cseq"] + 1, self.branch(), 0, time.time()
                    self.request("INVITE", d["branch"])
                else:
                    self.dialog = self.media = None
                    self.log("refused", code)
                    self.to("ended", "busy")
                return
            d["tries"] = 99
            if code < 200:
                if msg["body"]:
                    self.set_media(msg["body"])
                if code == 180 and not self.media and self.state == "calling":
                    self.to("calling", "ringback")
                return
            d["remote"] = h["to"]
            if code < 300:
                d["target"], d["route"] = self.contact(msg, d["target"]), msg["rr"][::-1]
                self.request("ACK")
                if not d["answered"]:
                    d["answered"] = True
                    self.set_media(msg["body"])
                    self.to("talking")
                    self.polarity(True)
            else:
                self.request("ACK", d["branch"])
                self.dialog = self.media = None
                self.log("refused", code)
                self.to("ended", "busy")
            return

        method = msg["first"].split()[0]
        if method == "INVITE":
            if d and h["call-id"] == d["id"]:
                if d["answered"]:
                    self.set_media(msg["body"])
                    self.reply(msg, peer, 200, "OK", self.sdp())
                return
            if d or not self.interface or self.path != "null" or not self.ring():
                self.reply(msg, peer, 486, "Busy Here")
                return
            msg["tag"] = "%08x" % random.randrange(1 << 32)
            self.dialog = dict(target=self.contact(msg, "sip:x"), local=f"{h['to']};tag={msg['tag']}", remote=h["from"],
                               id=h["call-id"], cseq=1, peer=peer, out=False, answered=False, msg=msg, route=msg["rr"],
                               caller=h["from"])
            self.set_media(msg["body"])
            self.reply(msg, peer, 180, "Ringing")
            self.log("call from", h["from"])
            self.to("ringing")
        elif method == "ACK":
            pass
        elif method in ("BYE", "CANCEL"):
            mine = d and h["call-id"] == d["id"]
            self.reply(msg, peer, *((200, "OK") if mine or method == "BYE" else (481, "No Call")))
            if mine and not (method == "CANCEL" and d["answered"]):
                if method == "CANCEL":
                    self.reply(d["msg"], peer, 487, "Request Terminated")
                self.dialog = self.media = None
                if self.state == "ringing":
                    self.to("idle")
                    self.disconnect()
                else:
                    self.polarity(False)
                    self.to("ended", "busy")
        elif method == "OPTIONS":
            self.reply(msg, peer, 200, "OK")
        else:
            self.reply(msg, peer, 501, "Not Implemented")

    # ---- RTP ----
    def rtp_loop(self):
        while True:
            data, _ = self.rtp.recvfrom(2048)
            if len(data) > 12 and data[1] & 0x7f == 8:
                with self.lock:
                    self.play += data[12 + 4 * (data[0] & 15):]
                    del self.play[:max(0, len(self.play) - RATE // 5)]

    def rtp_send(self, audio):
        self.out += audio
        while len(self.out) >= 160:
            chunk, self.out = bytes(self.out[:160]), self.out[160:]
            if self.media and self.dialog and self.dialog["answered"]:
                self.rtp.sendto(struct.pack(">BBHII", 0x80, 8, self.seq, self.stamp, self.ssrc) + chunk, self.media)
            self.seq, self.stamp = (self.seq + 1) & 0xffff, (self.stamp + 160) & 0xffffffff

    # ---- line ----
    def connect(self, write):
        interface = v51.Interface(write, self.log)
        super().__init__(interface, 0, v51.BEARER)
        interface.add(self)
        return interface

    def ready(self):
        self.log("ready")

    def seized(self):
        # a call to this telephone that arrived at the same moment was cleared already
        self.digits, self.digit_time, self.detector = "", time.time(), Dtmf()
        self.to("dial", "dial")
        self.accept()

    def digit(self, number):
        self.dialled(str(number % 10))

    def dialled(self, key):
        if self.state == "dial":
            self.log("digit", key)
            self.digits += key
            self.tone, self.digit_time = None, time.time()

    def hook(self, off):
        if off and self.state == "ringing":
            d = self.dialog
            d["answered"] = True
            self.to("talking")
            self.reply(d["msg"], d["peer"], 200, "OK", self.sdp())
        elif not off:
            self.clear()
            self.disconnect()

    def released(self):
        self.clear()

    def audio(self, data):
        self.heard += data
        if len(self.heard) < FRAME:
            return
        frame, self.heard = bytes(self.heard), bytearray()
        if self.state == "dial":
            key = self.detector.feed(frame)
            if key:
                self.dialled(key)
            if self.digits and time.time() - self.digit_time > INTERDIGIT:
                self.place()
        self.rtp_send(frame)

    def samples(self, count):
        if self.tone:
            data = tone(self.tone, self.phase, count)
            self.phase += count
            self.play.clear()
            return data
        data, self.play = bytes(self.play[:count]), self.play[count:]
        return data

    def sip_tick(self, now):
        if self.a.password:
            self.register_tick(now)
        # an INVITE without an answer is sent again
        d = self.dialog
        if d and d["out"] and d["tries"] < 6 and now - d["sent"] > 0.5 * 2 ** d["tries"]:
            d["tries"], d["sent"] = d["tries"] + 1, now
            if d["tries"] == 6:
                self.dialog = None
                self.to("ended", "busy")
            else:
                self.request("INVITE", d["branch"])

    def timer_loop(self):
        while True:
            time.sleep(0.05)
            with self.lock:
                self.sip_tick(time.time())

    def run(self):
        listener = socket.socket()
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", self.a.line))
        listener.listen(1)
        for target in (self.sip_loop, self.rtp_loop, self.timer_loop):
            threading.Thread(target=target, daemon=True).start()
        while True:
            connection, _ = listener.accept()
            serve_line(connection, self, self.lock)


START = time.time()
p = argparse.ArgumentParser()
p.add_argument("--line", type=int, default=5001, help="port MAME connects to")
p.add_argument("--host", default="127.0.0.1", help="own address for SIP and RTP")
p.add_argument("--sip", type=int, default=5071, help="SIP port, RTP is 1000 higher")
p.add_argument("--number", default="201")
p.add_argument("--proxy", default="127.0.0.1:5060", help="PBX, or another adapter")
p.add_argument("--user", help="name to log in with, default the number")
p.add_argument("--password", default=os.environ.get("ATA_PASSWORD"), help="registers at the proxy with it")
p.add_argument("--domain", help="SIP domain, default the proxy")
p.add_argument("--expires", type=int, default=300, help="seconds between registrations")
if __name__ == "__main__":
    Adapter(p.parse_args()).run()
