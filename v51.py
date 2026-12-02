#!/usr/bin/env python3
"""The local exchange side of a V5.1 interface with PSTN ports (ETS 300 324-1, February 1994).

The other end is the "v51" telephone line of MAME, or any access network that
sends its 2048 kbit/s link as octets, bit 1 of a time slot in the most
significant bit. The link is loop timed: as many frames are sent as arrive.
"""
import time
from collections import deque

SLOTS, MULTIFRAME = 32, 16
BEARER, C_CHANNEL, IDLE = 1, 16, 0x54
FAS, NFAS, SI, ALARM = 0x1b, 0x5f, 0x80, 0x20
CRC_ALIGNMENT = (0, 0, 1, 0, 1, 1)
PSTN, CONTROL, COMMON = 8176, 8177, 8177
SABME, DM, UA, RR, RNR, REJ, PF = 0x6f, 0x0f, 0x63, 1, 5, 9, 0x10
PERSISTENCE = 0.1

ESTABLISH, ESTABLISH_ACK, SIGNAL, SIGNAL_ACK = 0, 1, 2, 3
DISCONNECT, DISCONNECT_COMPLETE, STATUS_ENQUIRY, STATUS = 8, 9, 0x0c, 0x0d
PORT_CONTROL, COMMON_CONTROL = 0x10, 0x12
IE_SEQUENCE, IE_RINGING, IE_PULSED, IE_STEADY, IE_DIGIT = 0, 1, 2, 3, 4
IE_ELEMENT, IE_ID, IE_VARIANT, IE_INTERFACE = 0x20, 0x21, 0x22, 0x23
NORMAL, REVERSED, OFF_HOOK, ON_HOOK, STOP_RINGING, METER = 0, 1, 4, 5, 0x0e, 0x78
UNBLOCK, BLOCK = 0x11, 0x13
VERIFY, NOT_READY, REQUEST, VARIANT_AND_ID, RESTART, RESTARTED = 0, 2, 6, 7, 0x10, 0x11

CRC4 = []
for _v in range(256):
    _c = 0
    for _i in range(7, -1, -1):
        _f = _c >> 3 ^ _v >> _i & 1
        _c = _c << 1 & 15 ^ (3 if _f else 0)
    CRC4.append(_c)

# (crc after a byte) = CRC4[byte ^ crc << 4]
def crc4(crc, data):
    for b in data:
        crc = CRC4[b ^ crc << 4]
    return crc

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


class Link:
    """A LAPV5 data link, the network side of Q.921 as in clause 10."""

    def __init__(self, address, send, up, receive):
        self.address = bytes([address >> 7 << 2, (address & 0x7f) << 1 | 1])
        self.out, self.up, self.deliver = send, up, receive
        self.reset()

    def reset(self):
        self.state, self.vs, self.va, self.vr, self.retries = "released", 0, 0, 0, 0
        self.busy = self.rejected = False
        self.queue, self.t200, self.t203 = deque(), None, None

    def frame(self, command, *rest):
        a, b = self.address
        self.out(self.address + bytes([a | (2 if command else 0), b]) + bytes(rest))

    def establish(self):
        self.reset()
        self.state, self.t200 = "awaiting", time.time() + 1
        self.frame(True, SABME | PF)

    def established(self):
        queue = deque() if self.vs != self.va else self.queue
        self.reset()
        self.state, self.queue, self.t203 = "up", queue, time.time() + 10
        self.up(self)
        self.push()

    def send(self, data):
        if self.state in ("up", "recovery"):
            self.queue.append(bytes(data))
            self.push()

    def push(self):
        if self.state != "up" or self.busy:
            return
        sent = self.vs - self.va & 0x7f
        while sent < len(self.queue) and sent < 7:
            self.frame(True, self.vs << 1, self.vr << 1, *self.queue[sent])
            self.vs, sent, self.t203 = self.vs + 1 & 0x7f, sent + 1, None
            self.t200 = self.t200 or time.time() + 1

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
                self.t200, self.t203 = None, time.time() + 10
            elif count:
                self.t200 = time.time() + 1
        return True

    def again(self, nr):
        self.vs, self.state, self.t200, self.t203 = nr, "up", None, time.time() + 10
        self.push()

    def poll(self):
        self.state, self.t203, self.t200 = "recovery", None, time.time() + 1
        self.frame(True, RR, self.vr << 1 | 1)

    def tick(self, now):
        if self.t200 and now > self.t200:
            self.t200 = None
            if self.state == "awaiting":
                # after N200 the system management asks again, so it goes on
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
            elif kind == UA and self.state == "awaiting" and pf and not command:
                self.established()
            elif kind == DM and not command:
                if self.state == "awaiting" and pf:
                    self.t200 = time.time() + 1
                elif self.state in ("up", "recovery") and not pf:
                    self.establish()
            return
        if len(data) < 4 or self.state not in ("up", "recovery"):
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
                    self.deliver(data[4:])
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


class Port:
    """The PSTN path of one port, table 30, and its port status. Override the events."""

    def __init__(self, interface, address, slot):
        self.interface, self.address, self.slot = interface, address, slot
        self.path, self.port, self.off_hook = "out", "blocked", False
        self.ss = self.sa = self.sr = 0
        self.t1 = self.t3 = self.tr = self.tt = self.t4 = None
        self.count = self.enquiries = 0
        self.first = b""

    # ---- events ----
    def ready(self): pass                           # in service
    def seized(self): pass                          # off hook, has to be accepted or refused
    def accepted(self): pass                        # the path of an incoming call is there
    def digit(self, number): pass                   # pulses, 10 for 0
    def hook(self, off): pass                       # in a path
    def released(self): pass                        # the path is gone
    def audio(self, data): pass                     # A-law from the port
    def samples(self, count): return b""            # A-law to the port

    # ---- requests ----
    def ring(self):
        """An incoming call: a path with cadenced ringing."""
        if self.path != "null" or self.port != "operational":
            return False
        self.first = bytes([IE_RINGING, 1, 0x80])
        self.off_hook, self.path, self.count = False, "calling", 0
        self.ss = self.sa = self.sr = 0
        self.t1 = time.time() + 4
        self.message(ESTABLISH, self.first)
        return True

    def accept(self):
        if self.path == "called":
            self.message(ESTABLISH_ACK)
            self.path = "active"

    def polarity(self, reversed_):
        self.signal(IE_STEADY, 1, 0x80 | (REVERSED if reversed_ else NORMAL))

    def meter(self, pulses=1):
        # number of pulses, no acknowledge asked for
        self.signal(IE_PULSED, 3, 0x80 | METER, 0x00, 0x80 | pulses) if pulses > 1 else self.signal(IE_PULSED, 1, 0x80 | METER)

    def stop_ringing(self):
        self.signal(IE_STEADY, 1, 0x80 | STOP_RINGING)

    def disconnect(self):
        if self.path in ("calling", "called", "active"):
            self.stop()
            self.message(DISCONNECT)
            self.path, self.count, self.t3 = "disconnect", 0, time.time() + 2

    # ---- protocol ----
    def message(self, kind, elements=b""):
        self.interface.links[0].send(bytes([0x48, self.address >> 8 << 1 | 1, self.address & 0xff, kind]) + bytes(elements))

    def signal(self, *elements):
        if self.path == "active":
            number, self.ss = self.ss, self.ss + 1 & 0x7f
            self.tt = self.tt or time.time() + 10
            self.message(SIGNAL, bytes([IE_SEQUENCE, 1, 0x80 | number, *elements]))

    def stop(self):
        self.t1 = self.t3 = self.tr = self.tt = self.t4 = None

    def null(self):
        was, self.path = self.path, "null"
        self.stop()
        self.off_hook = False
        self.ss = self.sa = self.sr = 0
        if was not in ("null", "out", "blocked"):
            self.released()

    def fail(self, why):
        self.interface.log("error:", why)
        self.stop()
        self.message(DISCONNECT)
        self.path, self.count, self.t3 = "disconnect", 0, time.time() + 2

    def restart(self):
        if self.path not in ("out", "blocked"):
            self.message(DISCONNECT_COMPLETE)
            self.null()
        if self.path != "blocked":
            self.path = "out"

    def enquire(self):
        self.message(STATUS_ENQUIRY)
        self.t4 = time.time() + 2

    def tick(self, now):
        if self.t1 and now > self.t1:
            self.count += 1
            if self.count > 1:
                self.fail("no answer to ESTABLISH")
            else:
                self.t1 = now + 4
                self.message(ESTABLISH, self.first)
        if self.t3 and now > self.t3:
            self.count += 1
            if self.count > 2:
                self.null()
            else:
                self.t3 = now + 2
                self.message(DISCONNECT)
        if self.t4 and now > self.t4:
            self.t4 = None
            self.interface.log("no answer to STATUS ENQUIRY")
            if self.path not in ("out", "blocked"):
                self.fail("status")
        if self.tr and now > self.tr:
            self.tr = None
            self.message(SIGNAL_ACK, bytes([IE_SEQUENCE, 1, 0x80 | self.sr]))
        if self.tt and now > self.tt:
            self.fail("no SIGNAL ACK")

    def receive(self, kind, elements):
        sequence, signal, i = None, b"", 0
        while i < len(elements):
            n = 1 if elements[i] & 0x80 or i + 1 == len(elements) else 2 + elements[i + 1]
            ie, i = elements[i:i + n], i + n
            if ie[0] == IE_SEQUENCE and len(ie) == 3:
                sequence = ie[2] & 0x7f
            else:
                signal = signal or ie
        path = self.path
        if path == "disconnect" and kind not in (DISCONNECT, DISCONNECT_COMPLETE):
            return
        if kind == ESTABLISH and path in ("null", "calling"):
            # the access network gives originating calls priority
            if path == "calling":
                self.null()
            self.path, self.off_hook = "called", True
            self.ss = self.sa = self.sr = 0
            self.seized()
        elif kind == ESTABLISH and path == "called":
            pass
        elif kind == ESTABLISH_ACK and path == "calling":
            self.path, self.t1 = "active", None
            self.accepted()
        elif kind == SIGNAL and path == "active":
            if sequence != self.sr:
                return self.fail("SIGNAL out of sequence")
            self.sr, self.tr = self.sr + 1 & 0x7f, self.tr or time.time() + 5
            if len(signal) == 3 and signal[0] == IE_STEADY and signal[2] & 0x7f in (OFF_HOOK, ON_HOOK):
                self.off_hook = signal[2] & 0x7f == OFF_HOOK
                self.hook(self.off_hook)
            elif len(signal) == 3 and signal[0] == IE_DIGIT:
                self.digit(signal[2] & 0x0f)
            else:
                self.interface.log("signal", signal.hex())
        elif kind == SIGNAL_ACK and path == "active":
            if sequence is None or (sequence - self.sa & 0x7f) > (self.ss - self.sa & 0x7f):
                return self.fail("SIGNAL ACK")
            self.sa = sequence
            self.tt = None if self.sa == self.ss else time.time() + 10
        elif kind == DISCONNECT and path not in ("out", "blocked"):
            if path != "disconnect":
                self.message(DISCONNECT_COMPLETE)
            self.null()
        elif kind == DISCONNECT_COMPLETE and path not in ("out", "blocked"):
            self.null()
        elif kind == STATUS:
            self.t4 = None
            self.interface.log("status", elements.hex(), "in", path)
            if elements and path not in ("out", "blocked"):
                peer = {0: "out", 1: "null", 5: "active", 6: "blocked", 7: "disconnect"}.get(elements[0] & 15)
                if peer in ("out", "blocked", "null") and path in ("called", "active"):
                    self.fail("states differ")
        else:
            self.enquire()

    # ---- port status, table 42 ----
    def unblock(self):
        if self.port == "blocked":
            self.port = "local"
            self.interface.port_control(self, UNBLOCK)

    def control(self, value):
        if value == UNBLOCK:
            if self.port == "blocked":
                self.port = "remote"
                if self.interface.in_service:
                    self.port = "operational"
                    self.interface.port_control(self, UNBLOCK)
            elif self.port == "local":
                self.port = "operational"
            elif self.port == "operational":
                self.interface.port_control(self, UNBLOCK)
            if self.port == "operational":
                if self.path == "blocked":
                    self.null()
                self.ready()
        elif value == BLOCK:
            self.port = "blocked"
            if self.path not in ("out", "blocked"):
                self.message(DISCONNECT_COMPLETE)
                self.null()
            self.path = "blocked"


class Interface:
    def __init__(self, write, log=lambda *a: None, variant=0, identity=1):
        self.write, self.log, self.variant, self.identity = write, log, variant, identity
        self.ports, self.links = {}, [Link(PSTN, self.send_frame, self.link_up, self.pstn),
                                      Link(CONTROL, self.send_frame, self.link_up, self.control)]
        self.buffer, self.aligned, self.odd, self.errors = bytearray(), False, False, 0
        self.bits, self.multiframe, self.frame, self.crc = deque(maxlen=8), False, 0, None
        self.calculated, self.received, self.good = None, 0, deque([1, 1], 2)
        self.alarm, self.up, self.persistence = False, False, None
        self.tx_frame, self.tx_crc, self.tx_next = 0, 0, 0
        self.tx_bits, self.ones, self.shift, self.n, self.inside, self.data = deque(), 0, 0, 0, False, bytearray()
        self.phase, self.in_service, self.deadline = "stopped", False, None
        self.queues, self.waiting = [deque(), deque()], [None, None]
        self.crc_errors = 0

    def add(self, port):
        self.ports[port.address] = port

    # ---- layer 1 ----
    def feed(self, data):
        self.buffer += data
        count = 0
        while True:
            if not self.aligned:
                if len(self.buffer) < 2 * SLOTS + 1:
                    break
                b = self.buffer
                if b[0] & 0x7f == FAS and b[SLOTS] & 0x40 and b[2 * SLOTS] & 0x7f == FAS:
                    del b[:2 * SLOTS]
                    self.set_aligned(True)
                else:
                    del b[0]
                continue
            if len(self.buffer) < SLOTS:
                break
            frame = bytes(self.buffer[:SLOTS])
            del self.buffer[:SLOTS]
            self.receive_frame(frame)
            count += 1
        if count:
            self.transmit(count)
        self.tick(time.time())

    def set_aligned(self, state):
        self.aligned, self.odd, self.errors, self.alarm, self.multiframe = state, False, 0, False, False
        self.bits.clear()
        self.good = deque([1, 1], 2)
        self.inside = False
        self.persistence = time.time() + PERSISTENCE
        self.log("alignment", state)

    def receive_frame(self, frame):
        ts0 = frame[0]
        if not self.odd:
            self.errors = 0 if ts0 & 0x7f == FAS else self.errors + 1
            if self.errors >= 3:
                return self.set_aligned(False)
        else:
            alarm = bool(ts0 & ALARM)
            if alarm != self.alarm:
                self.alarm, self.persistence = alarm, time.time() + PERSISTENCE
            self.bits.append(ts0 >> 7)
            match = len(self.bits) == 8 and tuple(self.bits)[:6] == CRC_ALIGNMENT
            if not self.multiframe and match:
                self.multiframe, self.frame, self.crc, self.calculated = True, MULTIFRAME - 1, None, None
            elif self.multiframe and self.frame == MULTIFRAME - 1 and not match:
                self.multiframe = False
        if self.multiframe:
            sub = self.frame % 8
            if not sub:
                self.crc, self.calculated, self.received = self.calculated, 0, 0
            if self.calculated is not None:
                self.calculated = crc4(self.calculated, frame if self.odd else bytes([ts0 & 0x7f]) + frame[1:])
            if not self.odd:
                self.received |= ts0 >> 7 << 3 - sub // 2
            if sub == 7:
                good = self.crc is None or self.crc == self.received
                self.good.append(int(good))
                self.crc_errors += not good
            self.frame = (self.frame + 1) % MULTIFRAME
        self.odd = not self.odd
        if self.up:
            for port in self.ports.values():
                port.audio(frame[port.slot:port.slot + 1])
        self.signaling(frame[C_CHANNEL])

    def transmit(self, count):
        out = bytearray()
        audio = {p.slot: p.samples(count).ljust(count, bytes([0xd5])) if p.path == "active" else bytes([IDLE]) * count
                 for p in self.ports.values()}
        for i in range(count):
            frame = bytearray([IDLE]) * SLOTS
            n = self.tx_frame
            if n & 1:
                bit = CRC_ALIGNMENT[n // 2] if n < 13 else self.good[0 if n == 13 else 1]
                frame[0] = NFAS | bit << 7 | (0 if self.aligned else ALARM)
            else:
                frame[0] = FAS
            for slot, data in audio.items():
                frame[slot] = data[i]
            frame[C_CHANNEL] = self.next_octet()
            self.tx_next = crc4(self.tx_next, frame)
            if not n & 1 and self.tx_crc >> 3 - n % 8 // 2 & 1:
                frame[0] |= SI
            if n % 8 == 7:
                self.tx_crc, self.tx_next = self.tx_next, 0
            self.tx_frame = (n + 1) % MULTIFRAME
            out += frame
        self.write(bytes(out))

    def layer1(self, up):
        if up == self.up:
            return
        self.up = up
        self.log("layer 1", "up" if up else "down")
        self.start() if up else self.stop()

    # ---- LAPV5-EF ----
    def send_frame(self, data):
        crc = fcs(data) ^ 0xffff
        out, ones = [0, 1, 1, 1, 1, 1, 1, 0], 0
        for b in data + bytes([crc & 0xff, crc >> 8]):
            for i in range(8):
                bit = b >> i & 1
                out.append(bit)
                ones = ones + 1 if bit else 0
                if ones == 5:
                    out.append(0)
                    ones = 0
        self.tx_bits.extend(out + [0, 1, 1, 1, 1, 1, 1, 0])

    def next_octet(self):
        if not self.tx_bits:
            return 0x7e
        value = 0
        for _ in range(8):
            if not self.tx_bits:
                self.tx_bits.extend([0, 1, 1, 1, 1, 1, 1, 0])
            value = value << 1 | self.tx_bits.popleft()
        return value

    def signaling(self, octet):
        for i in range(7, -1, -1):
            bit = octet >> i & 1
            if bit:
                self.ones += 1
                if self.ones >= 7:
                    self.inside = False
                    continue
            else:
                ones, self.ones = self.ones, 0
                if ones == 5:
                    continue
                if ones == 6:
                    if self.inside and self.n == 7:
                        self.received_frame(bytes(self.data))
                    self.inside, self.n = True, 0
                    self.data.clear()
                    continue
            if self.inside:
                self.shift, self.n = self.shift >> 1 | bit << 7, self.n + 1
                if self.n == 8:
                    self.n = 0
                    self.data.append(self.shift)
                    self.inside = len(self.data) <= 539

    def received_frame(self, data):
        if len(data) < 7 or not self.up:
            return
        if fcs(data) != 0xf0b8:
            return self.log("FCS error")
        if data[0] & 1 or not data[1] & 1:
            return
        for link in self.links:
            if data[:2] == link.address and data[2] & 0xfc == link.address[0] and data[3] == link.address[1]:
                link.receive(data[2:-2])

    # ---- system management, annex C ----
    def stop(self):
        self.in_service, self.phase, self.deadline = False, "stopped", None
        self.waiting = [None, None]
        for q in self.queues:
            q.clear()
        for link in self.links:
            link.reset()
        for port in self.ports.values():
            port.null()
            port.path, port.port = "out", "blocked"

    def start(self):
        self.stop()
        self.phase, self.deadline = "start", time.time() + 300
        self.links[1].establish()

    def link_up(self, link):
        if link is self.links[1]:
            if self.phase in ("start", "identity"):
                self.phase = "identity"
                self.common(REQUEST)
        elif self.phase == "pstn":
            self.restart()

    def restart(self):
        self.phase, self.deadline = "restart", time.time() + 120
        for port in self.ports.values():
            port.restart()
        self.common(RESTART)

    def tick(self, now):
        if self.persistence and now > self.persistence:
            self.persistence = None
            self.layer1(self.aligned and not self.alarm)
        for link in self.links:
            link.tick(now)
        for port in self.ports.values():
            port.tick(now)
        if self.deadline and now > self.deadline:
            self.start()
        for i in (0, 1):
            if self.waiting[i] and now > self.waiting[i][0]:
                if self.waiting[i][1]:
                    self.queues[i].popleft()
                    self.waiting[i] = None
                    self.send_control(i)
                else:
                    self.waiting[i] = (now + 1, 1)
                    self.links[1].send(self.queues[i][0])

    # ---- control protocol ----
    def send_control(self, i):
        if not self.waiting[i] and self.queues[i]:
            self.waiting[i] = (time.time() + 1, 0)
            self.links[1].send(self.queues[i][0])

    def common(self, value, elements=b""):
        self.queues[1].append(bytes([0x48, *self.links[1].address, COMMON_CONTROL, IE_ID, 1, 0x80 | value]) + elements)
        self.send_control(1)

    def port_control(self, port, value):
        self.queues[0].append(bytes([0x48, port.address >> 8 << 1 | 1, port.address & 0xff, PORT_CONTROL, IE_ELEMENT, 1, 0x80 | value]))
        self.send_control(0)

    def control(self, m):
        if len(m) < 7 or m[0] != 0x48:
            return
        common = not m[1] & 1
        kind, value, request = m[3] & 0x7f, m[6] & 0x7f, COMMON_CONTROL if common else PORT_CONTROL
        if kind == request | 1:
            q = self.queues[common]
            if self.waiting[common] and q and q[0][1:3] == m[1:3] and q[0][6] & 0x7f == value:
                q.popleft()
                self.waiting[common] = None
                self.send_control(common)
            return
        if kind != request or m[4] != (IE_ID if common else IE_ELEMENT):
            return
        self.links[1].send(m[:3] + bytes([request | 1, m[4], 1, 0x80 | value]))
        if not common:
            port = self.ports.get(m[1] >> 1 << 8 | m[2])
            if port:
                port.control(value)
        elif value == REQUEST:
            self.common(VARIANT_AND_ID, bytes([IE_VARIANT, 1, 0x80 | self.variant, IE_INTERFACE, 3]) + self.identity.to_bytes(3, "big"))
        elif value == VARIANT_AND_ID and self.phase == "identity":
            if m[7:15] == bytes([IE_VARIANT, 1, 0x80 | self.variant, IE_INTERFACE, 3]) + self.identity.to_bytes(3, "big"):
                self.phase = "pstn"
                self.restart() if self.links[0].state == "up" else self.links[0].establish()
            else:
                self.log("the access network has another variant or interface ID")
        elif value == VERIFY:
            self.common(NOT_READY, m[7:10] + b"\xf0")
        elif value == RESTART and self.phase in ("restart", "service"):
            for port in self.ports.values():
                port.restart()
            self.common(RESTARTED)
            if self.phase == "service":
                self.restarted()
        elif value == RESTARTED and self.phase == "restart":
            self.phase, self.deadline, self.in_service = "service", None, True
            self.log("in service")
            self.restarted()
            for port in self.ports.values():
                if port.port == "remote":
                    port.port = "blocked"
                    port.control(UNBLOCK)
                else:
                    port.unblock()

    def restarted(self):
        for port in self.ports.values():
            if port.path == "out":
                port.null()

    def pstn(self, m):
        if len(m) >= 4 and m[0] == 0x48 and m[1] & 1:
            port = self.ports.get(m[1] >> 1 << 8 | m[2])
            if port:
                port.receive(m[3] & 0x7f, m[4:])
