#!/usr/bin/env python3
"""A small ISDN exchange for one basic access in a point-to-multipoint configuration.

The other end is MAME's "isdn_nt1" device, or anything that sends GCI (IOM-2)
frames: B1, B2, monitor channel, D D C/I C/I C/I C/I MR MX, 8000 times per
second. The link is loop timed: as many frames are sent as arrive, and all
timers run on it.

Layer 1 is the network side of I.430 as seen through the C/I codes, layer 2 is
Q.921 with TEI management, layer 3 is the basic call of Q.931 (ETS 300 102-1)
with hold (ETS 300 141), parking (TP, ETS 300 055), call waiting (ETS 300 058),
three-party calls (ETS 300 188) and advice of charge (AOC-D, ETS 300 182).

    isdn.py [--port 7000] [--call SECONDS]... [--from NUMBER] [--to NUMBER]
            [--hangup SECONDS] [--units SECONDS] [--deactivate SECONDS]
            [--record FILE] [--frames]

Numbers that the phone can call: 100 answers and returns the sound, 101
answers with a tone, 102 is busy, 103 rings without an answer.
"""
import argparse
import math
import socket
import time
from collections import deque

DR, TIM, RSY, AR, AI, DC = 0, 0, 4, 8, 12, 15
SABME, DM, UI, DISC, UA, RR, RNR, REJ, PF = 0x6f, 0x0f, 0x03, 0x43, 0x63, 1, 5, 9, 0x10
MANAGEMENT, GROUP = 63, 127
ID_REQUEST, ID_ASSIGNED, ID_DENIED, ID_CHECK, ID_CHECK_RESPONSE, ID_REMOVE, ID_VERIFY = range(1, 8)
MESSAGES = {1: "ALERTING", 2: "CALL PROCEEDING", 3: "PROGRESS", 5: "SETUP", 7: "CONNECT", 0xd: "SETUP ACKNOWLEDGE",
            0xf: "CONNECT ACKNOWLEDGE", 0x45: "DISCONNECT", 0x4d: "RELEASE", 0x5a: "RELEASE COMPLETE", 0x62: "FACILITY",
            0x6e: "NOTIFY", 0x75: "STATUS ENQUIRY", 0x7b: "INFORMATION", 0x7d: "STATUS", 0x24: "HOLD", 0x31: "RETRIEVE",
            0x28: "HOLD ACKNOWLEDGE", 0x30: "HOLD REJECT", 0x33: "RETRIEVE ACKNOWLEDGE", 0x37: "RETRIEVE REJECT",
            0x25: "SUSPEND", 0x2d: "SUSPEND ACKNOWLEDGE", 0x21: "SUSPEND REJECT",
            0x26: "RESUME", 0x2e: "RESUME ACKNOWLEDGE", 0x22: "RESUME REJECT"}
CODE = {name: code for code, name in MESSAGES.items()}
BEARER, CAUSE, STATE, CHANNEL, PROGRESS, DISPLAY, CALLING, CALLED, HLC = 0x04, 0x08, 0x14, 0x18, 0x1e, 0x28, 0x6c, 0x70, 0x7d
FACILITY, DATE, IDENTITY = 0x1c, 0x29, 0x10
BEGIN_3PTY, END_3PTY, AOCD_UNIT = 4, 5, 34
T307 = 180
IDLE = 0xff

FCS = []
for _v in range(256):
    for _ in range(8):
        _v = _v >> 1 ^ (0x8408 if _v & 1 else 0)
    FCS.append(_v)

def fcs(data):
    crc = 0xffff
    for b in data:
        crc = crc >> 8 ^ FCS[(crc ^ b) & 0xff]
    return crc

def alaw(x):
    value = int(min(abs(x) / 1.4355 * 4096, 4095))
    segment = 0
    while value >> segment >= 64:
        segment += 1
    code = value >> 1 if value < 32 else segment + 1 << 4 | value >> segment + 1 & 15
    return (code | (0x80 if x >= 0 else 0)) ^ 0x55

def tone(frequency, level, length=8000):
    """One second of a tone, level in dBm0."""
    return bytes(alaw(10 ** (level / 20) * math.sin(2 * math.pi * frequency * n / 8000)) for n in range(length))

DIAL = tone(425, -10)
TEST = tone(1000, -10)
SILENT = bytes([0xd5]) * 8000

def cadence(on, off):
    one = (DIAL * (int(on) + 1))[:int(on * 8000)] + (SILENT * (int(off) + 1))[:int(off * 8000)]
    return one

RINGING, BUSY = cadence(1, 4), cadence(0.5, 0.5)


class Hdlc:
    def __init__(self, deliver):
        self.deliver, self.out = deliver, deque()
        self.ones, self.byte, self.bits, self.data = 0, 0, 0, None

    def send(self, data):
        crc = fcs(data) ^ 0xffff
        ones = 0
        self.out.extend((0, 1, 1, 1, 1, 1, 1, 0))
        for b in bytes(data) + bytes([crc & 0xff, crc >> 8]):
            for i in range(8):
                bit = b >> i & 1
                self.out.append(bit)
                ones = ones + 1 if bit else 0
                if ones == 5:
                    self.out.append(0)
                    ones = 0
        self.out.extend((0, 1, 1, 1, 1, 1, 1, 0))

    def bit(self):
        return self.out.popleft() if self.out else 1

    def receive(self, bit):
        if bit:
            self.ones += 1
            if self.ones >= 7:
                self.data = None
            if self.ones > 5:
                return
        else:
            ones, self.ones = self.ones, 0
            if ones == 5:
                return
            if ones == 6:
                data = self.data
                if data and len(data) >= 5 and self.bits == 6 and fcs(data) == 0xf0b8:
                    self.deliver(bytes(data[:-2]))
                elif data and len(data) > 1:
                    print("bad frame", bytes(data).hex(" "), self.bits, flush=True)
                self.data, self.byte, self.bits = bytearray(), 0, 0
                return
            if ones > 6:
                return
        if self.data is not None:
            self.byte = self.byte >> 1 | bit << 7
            self.bits += 1
            if self.bits == 8:
                self.data.append(self.byte)
                self.byte = self.bits = 0


class DataLink:
    """The network side of a Q.921 multiple frame data link, SAPI 0."""

    def __init__(self, exchange, tei):
        self.x, self.tei = exchange, tei
        self.state, self.queue = "released", deque()
        self.reset()

    def reset(self):
        self.vs = self.va = self.vr = self.retries = 0
        self.busy = self.rejected = False
        self.t200 = self.t203 = None

    def frame(self, command, *rest):
        self.x.l2([0 << 2 | (2 if command else 0), self.tei << 1 | 1, *rest])

    def established(self):
        self.reset()
        self.state, self.t203 = "up", self.x.now + 10
        self.x.log("data link up, TEI", self.tei)
        self.push()

    def establish(self):
        self.reset()
        self.state, self.t200 = "awaiting", self.x.now + 1
        self.frame(True, SABME | PF)

    def release(self, why):
        self.x.log("data link down, TEI", self.tei, why)
        self.reset()
        self.queue.clear()
        self.state = "released"
        self.x.link_down(self.tei)

    def send(self, data):
        self.queue.append(bytes(data))
        if self.state == "released":
            self.establish()
        self.push()

    def push(self):
        if self.state != "up" or self.busy:
            return
        sent = self.vs - self.va & 0x7f
        while sent < len(self.queue) and sent < 1:          # k = 1 on a basic access
            self.frame(True, self.vs << 1, self.vr << 1, *self.queue[sent])
            self.vs, sent, self.t203 = self.vs + 1 & 0x7f, sent + 1, None
            self.t200 = self.t200 or self.x.now + 1

    def acknowledge(self, nr):
        count = nr - self.va & 0x7f
        if count > (self.vs - self.va & 0x7f):
            self.establish()
            return False
        for _ in range(count):
            self.queue.popleft()
        self.va = nr
        if self.state == "up":
            if self.va == self.vs:
                self.t200, self.t203 = None, self.x.now + 10
            elif count:
                self.t200 = self.x.now + 1
        return True

    def again(self, nr):
        self.vs, self.state, self.t200, self.t203 = nr, "up", None, self.x.now + 10
        self.push()

    def poll(self):
        self.state, self.t203, self.t200 = "recovery", None, self.x.now + 1
        self.frame(True, RR, self.vr << 1 | 1)

    def tick(self):
        now = self.x.now
        if self.t200 and now > self.t200:
            self.t200 = None
            if self.state == "awaiting":
                self.retries += 1
                if self.retries > 3:
                    return self.release("(no answer)")
                self.frame(True, SABME | PF)
                self.t200 = now + 1
            elif self.state == "recovery" and self.retries >= 3:
                self.establish()
            else:
                self.retries = self.retries + 1 if self.state == "recovery" else 1
                self.poll()
        if self.t203 and now > self.t203 and self.state == "up":
            self.retries = 0
            self.poll()

    def receive(self, data):
        command, control = not data[0] & 2, data[2]
        if control & 3 == 3:
            pf, kind = control & PF, control & ~PF
            if kind == SABME and command:
                self.frame(False, UA | pf)
                if self.state != "awaiting":
                    self.established()
            elif kind == DISC and command:
                self.frame(False, (DM if self.state == "released" else UA) | pf)
                if self.state != "released":
                    self.release("(DISC)")
            elif kind == UA and self.state == "awaiting" and pf:
                self.established()
            elif kind == DM and self.state != "released" and (pf or self.state != "awaiting"):
                self.release("(DM)")
            return
        if self.state not in ("up", "recovery"):
            if command and control & 1 and len(data) > 3 and data[3] & 1:
                self.frame(False, DM | PF)
            return
        if len(data) < 4:
            return
        nr, pf = data[3] >> 1, data[3] & 1
        if not control & 1:
            expected = control >> 1 == self.vr
            if expected:
                self.vr, self.rejected = self.vr + 1 & 0x7f, False
                self.frame(False, RR, self.vr << 1 | pf)
            elif not self.rejected:
                self.rejected = True
                self.frame(False, REJ, self.vr << 1 | pf)
            elif pf:
                self.frame(False, RR, self.vr << 1 | 1)
            if self.acknowledge(nr):
                self.push()
                if expected:
                    self.x.l3(self.tei, data[4:])
        elif control in (RR, RNR, REJ):
            self.busy = control == RNR
            if command and pf:
                self.frame(False, RR, self.vr << 1 | 1)
            if self.acknowledge(nr):
                if self.state == "recovery":
                    if not command and pf:
                        self.again(nr)
                elif control == REJ:
                    self.again(nr)
                else:
                    self.push()


def elements(data):
    out, i = {}, 0
    while i < len(data):
        if data[i] & 0x80:
            out.setdefault(data[i], b"")
            i += 1
        else:
            size = data[i + 1] if i + 1 < len(data) else 0
            out.setdefault(data[i], data[i + 2:i + 2 + size])
            i += 2 + size
    return out

def ie(code, *values):
    return bytes([code, len(values), *values])

def number(code, plan, digits):
    return ie(code, *plan, *digits.encode("ascii"))

def cause(value):
    return ie(CAUSE, 0x82, 0x80 | value)            # public network serving the local user


def ber(tag, *content):
    body = b"".join(c if isinstance(c, bytes) else bytes([c]) for c in content)
    return bytes([tag, len(body)]) + body

def facility(component):
    return ie(FACILITY, 0x91, *component)            # supplementary service applications

def date():
    t = time.localtime()
    return ie(DATE, t.tm_year % 100, t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min)

def linear(code):
    code ^= 0x55
    segment, step = code >> 4 & 7, code & 15
    value = (2 * step + 1 if segment == 0 else 2 * step + 33 << segment - 1) / 4096 * 1.4355
    return value if code & 0x80 else -value


class Call:
    def __init__(self, exchange, reference, incoming, tei=None):
        self.x, self.reference, self.incoming, self.tei = exchange, reference, incoming, tei
        self.state, self.digits, self.channel = "null", "", None
        self.timer, self.then, self.sound, self.position = None, None, None, 0
        self.held, self.parked, self.conference, self.units = False, None, None, 0
        self.charge_at = None

    def after(self, seconds, then):
        self.timer, self.then = self.x.now + seconds, then

    def message(self, name, *parts):
        # the flag is 0 from the side that chose the reference
        body = bytes([8, 1, self.reference | (0 if self.incoming else 0x80), CODE[name]]) + b"".join(parts)
        self.x.log("<-", name, body.hex(" "))
        if self.tei is None:
            self.x.l2([2, GROUP << 1 | 1, UI, *body])
        else:
            self.x.link(self.tei).send(body)

    def play(self, sound):
        self.sound, self.position = sound, 0

    def samples(self, received):
        if self.sound == "echo":
            return received
        if self.sound is None:
            return SILENT[:len(received)]
        n, s = len(received), self.sound
        out = bytes(s[(self.position + i) % len(s)] for i in range(n))
        self.position = (self.position + n) % len(s)
        return out

    def seize(self, wanted=0):
        free = [b for b in (1, 2) if self.x.channels[b] is None]
        if not free:
            return None
        free.sort(key=lambda b: b != wanted)
        self.channel = free[0]
        self.x.channels[self.channel] = self
        return ie(CHANNEL, 0x88 | self.channel)

    def leave(self):
        if self.channel:
            self.x.channels[self.channel] = None
        self.channel = None

    def finish(self):
        self.x.log("call", self.reference, "gone")
        self.state, self.timer, self.sound, self.charge_at = "null", None, None, None
        if self.conference:
            self.conference.conference, self.conference = None, None
        self.leave()
        self.x.parked.pop(self.parked, None)
        if self.x.calls.get((self.reference, self.incoming)) is self:
            del self.x.calls[self.reference, self.incoming]

    # ---- supplementary services ----
    def talk(self):
        self.state, self.timer = "active", None
        if self.x.options.hangup:
            self.after(self.x.options.hangup, lambda: self.disconnect(16))

    def hold(self):
        if self.state != "active" or self.held:
            return self.message("HOLD REJECT", cause(101))
        self.held = True
        self.leave()
        self.message("HOLD ACKNOWLEDGE")

    def retrieve(self, e):
        channel = self.held and self.seize(e.get(CHANNEL, b"\0")[0] & 3)
        if not channel:
            return self.message("RETRIEVE REJECT", cause(34 if self.held else 101))
        self.held = False
        self.message("RETRIEVE ACKNOWLEDGE", channel)

    def suspend(self, e):
        identity = e.get(IDENTITY, b"")
        if self.state != "active" or identity in self.x.parked:
            return self.message("SUSPEND REJECT", cause(84 if identity in self.x.parked else 101))
        self.message("SUSPEND ACKNOWLEDGE")
        self.leave()
        del self.x.calls[self.reference, self.incoming]
        self.parked, self.state = identity, "parked"
        self.x.parked[identity] = self
        self.after(T307, self.finish)

    def resume(self, tei, e):
        call = self.x.parked.get(e.get(IDENTITY, b""))
        channel = call and call.seize()
        if not channel:
            self.message("RESUME REJECT", cause(34 if call else 85 if self.x.parked else 86))
            return self.finish()
        del self.x.parked[call.parked]
        call.reference, call.incoming, call.tei, call.parked = self.reference, False, tei, None
        self.x.calls[call.reference, False] = call
        call.message("RESUME ACKNOWLEDGE", channel)
        call.talk()

    def service(self, data):
        # Begin3PTY and End3PTY invoke components, others are rejected with unrecognized operation
        if len(data) < 9 or data[1] != 0xa1 or data[3] != 2 or data[5 + data[4]] != 2:
            return
        invoke, operation = data[5:5 + data[4]], data[-1]
        other = next((c for c in self.x.calls.values() if c is not self and c.state == "active" and c.held != self.held), None)
        if operation == BEGIN_3PTY and other:
            self.conference, other.conference = other, self
        elif operation == END_3PTY and self.conference:
            self.conference.conference, self.conference = None, None
        elif operation in (BEGIN_3PTY, END_3PTY):
            return self.message("FACILITY", facility(ber(0xa3, ber(2, invoke), ber(2, 7))))  # invalid call state
        else:
            return self.message("FACILITY", facility(ber(0xa4, ber(2, invoke), ber(0x81, 1))))
        self.message("FACILITY", facility(ber(0xa2, ber(2, invoke))))

    def charge(self):
        self.units += 1
        self.charge_at = self.x.now + self.x.options.units
        units = ber(0xa1, ber(0x30, ber(2, self.units)))
        self.message("FACILITY", facility(ber(0xa1, ber(2, self.units), ber(2, AOCD_UNIT),
                                              ber(0x30, units, ber(0x82, 0)))))       # subtotal


    def disconnect(self, value, sound=None):
        parts = [cause(value)]
        if sound:
            parts.append(ie(PROGRESS, 0x82, 0x88))
        self.message("DISCONNECT", *parts)
        self.play(sound)
        self.state = "disconnect"
        self.after(30, self.release)

    def release(self):
        self.message("RELEASE")
        self.state = "release"
        self.after(4, self.finish)

    # ---- outgoing, seen from the phone ----
    def route(self):
        if not self.digits and self.state == "overlap":
            return
        n = self.digits.rstrip("#")
        if n in ("100", "101", "102", "103"):
            self.message("CALL PROCEEDING")
            self.state = "proceeding"
            self.play(None)
            if n == "102":
                return self.after(0.5, lambda: self.disconnect(17, BUSY))
            self.after(0.5, self.alert)
        elif len(n) >= 3 or self.digits.endswith("#"):
            self.disconnect(1, BUSY)

    def alert(self):
        self.message("ALERTING", ie(PROGRESS, 0x82, 0x88))
        self.state, self.timer = "alerting", None
        self.play(RINGING)
        if self.digits.rstrip("#") != "103":
            self.after(2, self.answer)

    def answer(self):
        self.message("CONNECT", date())
        self.talk()
        if self.x.options.units:
            self.charge_at = self.x.now
        self.play("echo" if self.digits.startswith("100") else TEST)

    # ---- incoming ----
    def setup(self, again=True):
        # call waiting when both channels are in use
        channel = ie(CHANNEL, 0x88 | self.channel) if self.channel else self.seize() or ie(CHANNEL, 0x88)
        self.message("SETUP", b"\xa1", ie(BEARER, 0x80, 0x90, 0xa3), channel,
                     number(CALLING, (0x21 if len(self.x.caller) > 7 else 0x41, 0x83), self.x.caller), number(CALLED, (0xc1,), self.x.called_party),
                     ie(HLC, 0x91, 0x81))
        self.state = "present"
        # T303, the first one can be lost while the line is activated
        self.after(4, (lambda: self.setup(False)) if again else self.finish)

    def connected(self):
        self.play("echo")

    def receive(self, tei, name, e):
        if name == "SETUP":
            self.state = "overlap"
            channel = self.seize()
            if not channel:
                self.message("RELEASE COMPLETE", cause(34))
                return self.finish()
            self.digits = e.get(CALLED, b"\x80")[1:].decode("ascii", "replace")
            self.message("SETUP ACKNOWLEDGE", channel, *([] if self.digits else [ie(PROGRESS, 0x82, 0x88)]))
            self.play(None if self.digits else DIAL)
            self.route()
        elif name == "INFORMATION" and self.state == "overlap":
            self.digits += e.get(CALLED, b"\x80")[1:].decode("ascii", "replace")
            self.play(None)
            self.route()
        elif name in ("ALERTING", "CALL PROCEEDING", "CONNECT") and self.incoming:
            self.tei = tei if self.tei is None else self.tei
            if name == "CONNECT":
                if not self.channel and not self.seize(e.get(CHANNEL, b"\0")[0] & 3):
                    return self.disconnect(34)
                self.message("CONNECT ACKNOWLEDGE", ie(CHANNEL, 0x88 | self.channel), date())
                self.talk()
                self.connected()
            elif name == "ALERTING":
                self.state = "received"
                self.after(60, lambda: self.disconnect(102))
        elif name == "DISCONNECT":
            self.play(None)
            self.release()
        elif name == "RELEASE":
            if self.tei is None:
                self.tei = tei
            if self.state != "release":
                self.message("RELEASE COMPLETE")
            self.finish()
        elif name == "RELEASE COMPLETE":
            if not (self.incoming and self.state == "received" and tei != self.tei):
                self.finish()
        elif name == "HOLD":
            self.hold()
        elif name == "RETRIEVE":
            self.retrieve(e)
        elif name == "SUSPEND":
            self.suspend(e)
        elif name == "RESUME":
            self.resume(tei, e)
        elif name == "FACILITY" and FACILITY in e:
            self.service(e[FACILITY])
        elif name == "STATUS ENQUIRY":
            self.message("STATUS", cause(30), ie(STATE, {"active": 10}.get(self.state, 0)))


class Exchange:
    call = Call

    def __init__(self, options, write):
        self.options, self.write, self.now, self.pending = options, write, 0.0, b""
        self.caller, self.called_party = options.caller, options.called
        self.hdlc = Hdlc(self.receive)
        self.links, self.calls, self.channels = {}, {}, {1: None, 2: None}
        self.teis, self.reference, self.parked = {}, 0, {}
        self.command, self.indication, self.active = DC, None, False
        self.queue, self.call_at, self.quiet, self.t1 = [], sorted(options.call or []), None, None
        self.record = open(options.record, "wb") if options.record else None

    def log(self, *text):
        print(f"{self.now:9.3f}", *text, flush=True)

    # ---- layer 1 ----
    def layer1(self, ci):
        if ci == self.indication:
            return
        self.log("C/I up", format(ci, "04b"))
        self.indication = ci
        if ci == AR and self.command in (DC, DR):
            self.activate()
        elif ci == AI and self.command == AR:
            self.set(AI)
            self.active, self.t1 = True, None
            for data in self.queue:
                self.hdlc.send(data)
            self.queue.clear()
        elif ci == DC and self.command in (DR, AI):
            if self.active:
                self.deactivate("line lost")
            self.set(DC)
        elif ci == RSY:
            self.log("line lost")

    def set(self, command):
        self.command = command
        self.log("C/I down", format(command, "04b"))

    def activate(self):
        if self.command not in (AR, AI):
            self.set(AR)
            self.t1 = self.now + 30

    def deactivate(self, why):
        self.log("deactivation,", why)
        self.active, self.t1, self.quiet = False, None, None
        for link in self.links.values():
            link.reset()
            link.state = "released"
        for call in list(self.calls.values()):
            call.finish()
        self.hdlc.out.clear()
        self.set(DR)

    # ---- layer 2 ----
    def l2(self, data):
        if self.options.frames:
            self.log("   tx", bytes(data).hex(" "))
        if self.active:
            self.hdlc.send(data)
        else:
            self.queue.append(bytes(data))
            self.activate()

    def link(self, tei):
        return self.links.setdefault(tei, DataLink(self, tei))

    def link_down(self, tei):
        for call in list(self.calls.values()):
            if call.tei == tei:
                call.finish()

    def receive(self, data):
        if self.options.frames:
            self.log("   rx", data.hex(" "))
        if data[0] & 1 or not data[1] & 1:
            return
        sapi, tei = data[0] >> 2, data[1] >> 1
        if sapi == MANAGEMENT and len(data) >= 8 and data[2] & ~PF == UI and data[3] == 0x0f:
            self.management(data[4:6], data[6], data[7] >> 1)
        elif sapi == 0 and tei < GROUP:
            if tei >= 64 and tei not in self.teis:
                self.manage(b"\0\0", ID_REMOVE, tei)
            else:
                self.link(tei).receive(data)

    def manage(self, reference, kind, tei):
        self.log("TEI management: sent", kind, "TEI", tei)
        self.l2([MANAGEMENT << 2 | 2, GROUP << 1 | 1, UI, 0x0f, *reference, kind, tei << 1 | 1])

    def management(self, reference, kind, tei):
        self.log("TEI management: received", kind, "TEI", tei)
        if kind == ID_REQUEST:
            if tei != GROUP:
                return self.manage(reference, ID_DENIED, tei)
            free = [t for t in range(64, 127) if t not in self.teis]
            if not free:
                return self.manage(reference, ID_DENIED, GROUP)
            self.teis[free[0]] = True
            self.manage(reference, ID_ASSIGNED, free[0])
        elif kind == ID_VERIFY:
            self.manage(b"\0\0", ID_CHECK if tei in self.teis else ID_REMOVE, tei)

    # ---- layer 3 ----
    def l3(self, tei, data):
        if len(data) < 4 or data[0] != 8:
            return
        if data[1] != 1:
            return self.log("->", "other reference", data.hex(" "))
        name, reference = MESSAGES.get(data[3] & 0x7f, hex(data[3])), data[2] & 0x7f
        self.log("->", name, data.hex(" "))
        e = elements(data[4:])
        if DISPLAY in e:
            self.log("   display", e[DISPLAY])
        key = reference, bool(data[2] & 0x80)
        call = self.calls.get(key)
        if call is None and name in ("SETUP", "RESUME") and not key[1]:
            call = self.calls[key] = self.call(self, reference, False, tei)
        if call:
            call.receive(tei, name, e)
        elif name not in ("RELEASE COMPLETE", "STATUS"):
            temporary = self.call(self, reference, key[1], tei)
            temporary.message("RELEASE COMPLETE", cause(81))

    def incoming(self):
        self.reference = self.reference % 127 + 1
        call = self.calls[self.reference, True] = self.call(self, self.reference, True)
        call.setup()
        return call

    # ---- frames ----
    def feed(self, data):
        self.pending += data
        size = len(self.pending) // 320 * 320
        # in blocks of 10 ms
        for i in range(0, size, 320):
            self.write(self.frames(self.pending[i:i + 320]))
        self.pending = self.pending[size:]

    def tick(self):
        if self.call_at and self.now >= self.call_at[0]:
            self.call_at.pop(0)
            self.incoming()
        for call in list(self.calls.values()) + list(self.parked.values()):
            if call.charge_at and self.now > call.charge_at and call.state == "active":
                call.charge()
            if call.timer and self.now > call.timer:
                call.timer = None
                call.then()
        for link in list(self.links.values()):
            link.tick()
        if self.t1 and self.now > self.t1:
            self.deactivate("T1")
        if self.options.deactivate and self.active:
            if self.calls or any(l.queue for l in self.links.values()):
                self.quiet = None
            elif self.quiet is None:
                self.quiet = self.now + self.options.deactivate
            elif self.now > self.quiet:
                self.deactivate("idle")

    def mix(self, call, received):
        if not call.conference:
            return call.samples(received)
        # three parties: the user hears both of the others
        other = call.conference
        mixed = [linear(a) + linear(b) for a, b in zip(call.samples(received), other.samples(received))]
        return bytes(alaw(v) for v in mixed)

    def frames(self, data):
        n = len(data) // 4
        out = bytearray(b"\xff" * len(data))
        for channel in (1, 2):
            call = self.channels[channel]
            if call and self.active:
                received = bytes(data[channel - 1::4])
                if self.record and channel == 1:
                    self.record.write(received)
                    self.record.flush()
                out[channel - 1::4] = self.mix(call, received)
        for i in range(n):
            octet = data[i * 4 + 3]
            self.layer1(octet >> 2 & 15)
            if self.active:
                self.hdlc.receive(octet >> 7)
                self.hdlc.receive(octet >> 6 & 1)
                d = self.hdlc.bit() << 1
                d |= self.hdlc.bit()
            else:
                d = 3
            out[i * 4 + 3] = d << 6 | self.command << 2 | 3
        self.now += n / 8000
        self.tick()
        return bytes(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=7000)
    parser.add_argument("--call", type=float, action="append", help="call the phone after this time, can be repeated")
    parser.add_argument("--hangup", type=float, default=0, help="the other end hangs up after this time")
    parser.add_argument("--units", type=float, default=0, help="send a charging unit with this interval")
    parser.add_argument("--from", dest="caller", default="311234567")
    parser.add_argument("--to", dest="called", default="200")
    parser.add_argument("--deactivate", type=float, default=0, help="deactivate the line after this idle time")
    parser.add_argument("--record", help="file for the A-law sound received on B1")
    parser.add_argument("--frames", action="store_true", help="show the layer 2 frames")
    options = parser.parse_args()
    server = socket.create_server(("127.0.0.1", options.port))
    print("listening on port", options.port, flush=True)
    while True:
        connection, _ = server.accept()
        connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        exchange = Exchange(options, connection.sendall)
        print("connected", flush=True)
        try:
            while data := connection.recv(65536):
                exchange.feed(data)
        except ConnectionError:
            pass
        print("closed", flush=True)


if __name__ == "__main__":
    main()
