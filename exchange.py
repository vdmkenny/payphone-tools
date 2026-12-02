#!/usr/bin/env python3
"""A local exchange for V5.1 telephone lines of MAME.

    exchange.py 201=5001 202=5002
    icatel -line v51 -bitb socket.127.0.0.1:5001

Each telephone has a number and a port that MAME connects to. The exchange
gives dial tone, takes DTMF and pulse digits, rings the other telephone and
connects the audio. Answering is signalled to the caller by --charge: reversal
of the polarity (the default), 12 kHz pulses, or none.
"""
import argparse, math, socket, threading, time
import ata, v51


class Telephone(v51.Port):
    def __init__(self, exchange, number):
        self.exchange, self.number = exchange, number
        self.play, self.detector, self.heard = bytearray(), ata.Dtmf(), bytearray()
        self.state, self.tone, self.phase = "idle", None, 0
        self.digits, self.due, self.peer, self.meter_due = "", 0, None, None

    def connect(self, write):
        interface = v51.Interface(write, self.log)
        super().__init__(interface, 0, v51.BEARER)
        interface.add(self)
        return interface

    def log(self, *what):
        print(f"{time.time() - ata.START:8.2f} {self.number}", *what, flush=True)

    def to(self, state, tone=None):
        if state != self.state:
            self.log(state)
        self.state, self.tone, self.phase = state, tone, 0

    def ready(self):
        self.log("ready")

    def seized(self):
        self.digits, self.due, self.detector = "", time.time(), ata.Dtmf()
        self.play.clear()
        self.to("dial", "dial")
        self.accept()

    def digit(self, number):
        self.dialled(str(number % 10))

    def dialled(self, key):
        if self.state == "dial":
            self.log("digit", key)
            self.digits, self.due, self.tone = self.digits + key, time.time(), None

    def place(self):
        other = self.exchange.telephones.get(self.digits)
        self.log("calls", self.digits)
        if other and other is not self and other.state == "idle" and other.called(self):
            self.peer = other
            self.to("calling", "ringback")
        else:
            self.to("ended", "busy")

    def called(self, caller):
        if not hasattr(self, "path") or not self.ring():
            return False
        self.peer = caller
        self.play.clear()
        self.to("ringing")
        return True

    def hook(self, off):
        if off and self.state == "ringing":
            for t in (self, self.peer):
                t.play.clear()
                t.to("talking")
            self.peer.answered()
        elif not off:
            self.polarity(False)
            self.clear()
            self.disconnect()

    def answered(self):
        charge = self.exchange.charge
        if charge == "reversal":
            self.polarity(True)
        elif charge == "pulses":
            self.meter_due = time.time()

    def clear(self):
        peer, self.peer, self.meter_due = self.peer, None, None
        self.to("idle")
        if peer and peer.peer is self:
            peer.peer, peer.meter_due = None, None
            if peer.state == "ringing":
                peer.to("idle")
                peer.disconnect()
            else:
                # the polarity stays until this end clears as well: a payphone
                # counts each return as a metering pulse
                peer.to("ended", "busy")

    def released(self):
        self.clear()

    def audio(self, data):
        self.heard += data
        if len(self.heard) < ata.FRAME:
            return
        frame, self.heard = bytes(self.heard), bytearray()
        now = time.time()
        if self.state == "dial":
            key = self.detector.feed(frame)
            if key:
                self.dialled(key)
            if self.digits and now - self.due > ata.INTERDIGIT:
                self.place()
        elif self.state == "talking" and self.peer:
            self.peer.play += frame
            del self.peer.play[:max(0, len(self.peer.play) - ata.RATE // 5)]
        if self.meter_due and now > self.meter_due:
            self.meter()
            self.meter_due = now + self.exchange.period

    def samples(self, count):
        if self.tone:
            data = ata.tone(self.tone, self.phase, count)
            self.phase += count
            return data
        data, self.play = bytes(self.play[:count]), self.play[count:]
        return data


class Exchange:
    def __init__(self, a):
        self.charge, self.period, self.lock = a.charge, a.period, threading.RLock()
        self.telephones = {}
        for text in a.telephone:
            number, _, port = text.partition("=")
            self.telephones[number] = Telephone(self, number)
            threading.Thread(target=self.serve, args=(self.telephones[number], int(port)), daemon=True).start()

    def serve(self, telephone, port):
        listener = socket.socket()
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", port))
        listener.listen(1)
        while True:
            connection, _ = listener.accept()
            ata.serve_line(connection, telephone, self.lock)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("telephone", nargs="+", help="number=port")
    p.add_argument("--charge", choices=("reversal", "pulses", "none"), default="reversal")
    p.add_argument("--period", type=float, default=10, help="seconds between pulses")
    Exchange(p.parse_args())
    threading.Event().wait()
