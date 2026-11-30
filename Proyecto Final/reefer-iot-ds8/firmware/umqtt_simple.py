# =============================================================================
#  umqtt_simple.py - Cliente MQTT 3.1.1 mínimo (respaldo)
# -----------------------------------------------------------------------------
#  El firmware de MicroPython del Pico W normalmente ya incluye `umqtt.simple`.
#  Este archivo es un RESPALDO por si tu firmware/simulador no lo trae: net.py
#  intenta primero `umqtt.simple` y, si falla el import, usa este.
#  Basado en la API de micropython-lib/umqtt.simple (licencia MIT).
# =============================================================================

import socket
import struct


class MQTTException(Exception):
    pass


class MQTTClient:
    def __init__(self, client_id, server, port=1883, user=None, password=None, keepalive=0):
        self.client_id = client_id
        self.server = server
        self.port = port
        self.user = user
        self.pswd = password
        self.keepalive = keepalive
        self.sock = None
        self.pid = 0
        self.cb = None
        self.lw_topic = None
        self.lw_msg = None
        self.lw_qos = 0
        self.lw_retain = False

    @staticmethod
    def _b(s):
        return s if isinstance(s, (bytes, bytearray)) else str(s).encode()

    def _send_str(self, s):
        s = self._b(s)
        self.sock.write(struct.pack("!H", len(s)))
        self.sock.write(s)

    def _recv_len(self):
        n = 0
        sh = 0
        while True:
            b = self.sock.read(1)[0]
            n |= (b & 0x7F) << sh
            if not b & 0x80:
                return n
            sh += 7

    def _write_len(self, buf, i, sz):
        while sz > 0x7F:
            buf[i] = (sz & 0x7F) | 0x80
            sz >>= 7
            i += 1
        buf[i] = sz
        return i + 1

    def set_callback(self, f):
        self.cb = f

    def set_last_will(self, topic, msg, retain=False, qos=0):
        self.lw_topic = self._b(topic)
        self.lw_msg = self._b(msg)
        self.lw_qos = qos
        self.lw_retain = retain

    def connect(self, clean_session=True, timeout=10):
        self.sock = socket.socket()
        self.sock.settimeout(timeout)
        addr = socket.getaddrinfo(self.server, self.port)[0][-1]
        self.sock.connect(addr)
        premsg = bytearray(b"\x10\0\0\0\0\0")
        msg = bytearray(b"\x04MQTT\x04\x02\0\0")
        cid = self._b(self.client_id)
        sz = 10 + 2 + len(cid)
        msg[6] = clean_session << 1
        if self.user is not None:
            sz += 2 + len(self._b(self.user)) + 2 + len(self._b(self.pswd))
            msg[6] |= 0xC0
        if self.keepalive:
            msg[7] |= self.keepalive >> 8
            msg[8] |= self.keepalive & 0x00FF
        if self.lw_topic:
            sz += 2 + len(self.lw_topic) + 2 + len(self.lw_msg)
            msg[6] |= 0x4 | (self.lw_qos & 0x1) << 3 | (self.lw_qos & 0x2) << 3
            msg[6] |= self.lw_retain << 5
        i = self._write_len(premsg, 1, sz)
        # premsg[i] es 0x00: el byte alto de la longitud de "MQTT" (msg empieza en 0x04)
        self.sock.write(premsg[:i + 1])
        self.sock.write(msg)
        self._send_str(cid)
        if self.lw_topic:
            self._send_str(self.lw_topic)
            self._send_str(self.lw_msg)
        if self.user is not None:
            self._send_str(self.user)
            self._send_str(self.pswd)
        resp = self.sock.read(4)
        if resp[0] != 0x20 or resp[1] != 0x02:
            raise MQTTException("respuesta CONNACK invalida")
        if resp[3] != 0:
            raise MQTTException("conexion rechazada, codigo %d" % resp[3])
        return resp[2] & 1

    def disconnect(self):
        try:
            self.sock.write(b"\xe0\0")
        finally:
            self.sock.close()

    def ping(self):
        self.sock.write(b"\xc0\0")

    def publish(self, topic, msg, retain=False, qos=0):
        topic = self._b(topic)
        msg = self._b(msg)
        pkt = bytearray(b"\x30\0\0\0")
        pkt[0] |= qos << 1 | retain
        sz = 2 + len(topic) + len(msg)
        if qos > 0:
            sz += 2
        i = self._write_len(pkt, 1, sz)
        self.sock.write(pkt[:i])
        self._send_str(topic)
        if qos > 0:
            self.pid += 1
            struct.pack_into("!H", pkt, 0, self.pid)
            self.sock.write(pkt[:2])
        self.sock.write(msg)
        if qos == 1:
            while True:
                op = self.wait_msg()
                if op == 0x40:
                    self.sock.read(1)
                    rcv = struct.unpack("!H", self.sock.read(2))[0]
                    if rcv == self.pid:
                        return

    def subscribe(self, topic, qos=0):
        topic = self._b(topic)
        pkt = bytearray(b"\x82\0\0\0")
        self.pid += 1
        struct.pack_into("!BH", pkt, 1, 2 + 2 + len(topic) + 1, self.pid)
        self.sock.write(pkt)
        self._send_str(topic)
        self.sock.write(qos.to_bytes(1, "little"))
        while True:
            op = self.wait_msg()
            if op == 0x90:
                resp = self.sock.read(4)
                if resp[3] == 0x80:
                    raise MQTTException("suscripcion rechazada")
                return

    def wait_msg(self):
        res = self.sock.read(1)
        self.sock.setblocking(True)
        if res is None:
            return None
        if res == b"":
            raise OSError(-1)
        if res == b"\xd0":          # PINGRESP
            self.sock.read(1)
            return None
        op = res[0]
        if op & 0xF0 != 0x30:
            return op
        sz = self._recv_len()
        topic_len = struct.unpack("!H", self.sock.read(2))[0]
        topic = self.sock.read(topic_len)
        sz -= topic_len + 2
        if op & 6:
            pid = struct.unpack("!H", self.sock.read(2))[0]
            sz -= 2
        msg = self.sock.read(sz)
        if self.cb:
            self.cb(topic, msg)
        if op & 6 == 2:
            pkt = bytearray(b"\x40\x02\0\0")
            struct.pack_into("!H", pkt, 2, pid)
            self.sock.write(pkt)
        return op

    def check_msg(self):
        self.sock.setblocking(False)
        return self.wait_msg()
