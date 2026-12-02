"""
fw_mocks.py - Simulación de los módulos de MicroPython para correr el firmware
en la PC (CPython) dentro de pytest. Permite probar la integración completa
(sensores -> control -> eventos -> MQTT/outbox -> comandos) sin hardware.
"""
import binascii
import os
import sys
import time
import types

FIRMWARE_DIR = os.path.join(os.path.dirname(__file__), "..", "firmware")

# ------------------------------------------------------------------ reloj ---
class FakeClock:
    ms = 1_000_000

    @classmethod
    def advance(cls, ms):
        cls.ms += int(ms)


def _install_time():
    time.ticks_ms = lambda: FakeClock.ms
    time.ticks_diff = lambda a, b: a - b
    time.sleep_ms = lambda ms: FakeClock.advance(ms)


# ---------------------------------------------------------------- machine ---
class Pin:
    IN, OUT = 0, 1
    PULL_UP, PULL_DOWN = 1, 2
    IRQ_RISING, IRQ_FALLING = 1, 2
    levels = {}            # pin -> valor que "lee" el hardware simulado
    handlers = {}

    def __init__(self, n, mode=None, pull=None):
        self.n = n
        if pull == Pin.PULL_UP:
            Pin.levels.setdefault(n, 1)
        Pin.levels.setdefault(n, 0)

    def value(self, v=None):
        if v is None:
            return Pin.levels.get(self.n, 0)
        Pin.levels[self.n] = v

    def irq(self, trigger=None, handler=None):
        Pin.handlers[self.n] = (handler, self)

    @classmethod
    def set_level(cls, n, v):
        """Cambia el nivel y dispara la IRQ como lo haría el hardware."""
        FakeClock.advance(250)          # pasa el tiempo de antirrebote
        cls.levels[n] = v
        if n in cls.handlers:
            h, p = cls.handlers[n]
            h(p)


class ADC:
    values = {}

    def __init__(self, pin):
        self.n = pin.n

    def read_u16(self):
        return ADC.values.get(self.n, 0)


class PWM:
    instances = {}

    def __init__(self, pin):
        self.n = pin.n
        self._freq = 0
        self._duty = 0
        PWM.instances[self.n] = self

    def freq(self, f=None):
        if f is None:
            return self._freq
        self._freq = f

    def duty_u16(self, d=None):
        if d is None:
            return self._duty
        self._duty = d


class I2C:
    log = []

    def __init__(self, *a, **k):
        pass

    def scan(self):
        return [0x27]

    def writeto(self, addr, data):
        I2C.log.append(bytes(data))


class Timer:
    PERIODIC, ONE_SHOT = 1, 0

    def __init__(self, *a):
        self.cb = None

    def init(self, mode=None, period=None, callback=None, freq=None):
        self.cb = callback
        if mode == Timer.ONE_SHOT and callback:
            callback(self)            # one-shot inmediato en la simulación

    def deinit(self):
        pass


def _install_machine():
    m = types.ModuleType("machine")
    m.Pin, m.ADC, m.PWM, m.I2C, m.Timer = Pin, ADC, PWM, I2C, Timer
    m.unique_id = lambda: b"\xe6\x61\x41\x04\x03\x2a\x7b\x21"
    m.reset = lambda: None
    sys.modules["machine"] = m


# ------------------------------------------------------------- network/dht ---
class WLAN:
    connected = True

    def __init__(self, *a):
        pass

    def active(self, *a):
        return True

    def connect(self, *a):
        pass

    def isconnected(self):
        return WLAN.connected

    def ifconfig(self):
        return ("10.10.0.2", "255.255.255.0", "10.10.0.1", "8.8.8.8")

    def status(self, *a):
        return -58


class DHT22:
    temp = 13.5
    hum = 85.0
    fail = False

    def __init__(self, pin):
        pass

    def measure(self):
        if DHT22.fail:
            raise OSError("timeout")

    def temperature(self):
        return DHT22.temp

    def humidity(self):
        return DHT22.hum


# ------------------------------------------------------------------- MQTT ----
class FakeMQTT:
    online = True
    published = []        # (topic, payload)
    instance = None

    def __init__(self, client_id, server, port=0, user=None, password=None, keepalive=0, **k):
        self.cb = None
        self.inbox = []
        self.sock = types.SimpleNamespace(close=lambda: None)
        FakeMQTT.instance = self

    def set_callback(self, cb):
        self.cb = cb

    def set_last_will(self, *a, **k):
        pass

    def connect(self):
        if not FakeMQTT.online:
            raise OSError("broker inalcanzable")

    def subscribe(self, t):
        pass

    def publish(self, topic, msg, retain=False, qos=0):
        if not FakeMQTT.online:
            raise OSError("ECONNRESET")
        t = topic.decode() if isinstance(topic, bytes) else topic
        m = msg.decode() if isinstance(msg, bytes) else msg
        FakeMQTT.published.append((t, m))

    def ping(self):
        if not FakeMQTT.online:
            raise OSError("ECONNRESET")

    def check_msg(self):
        if not FakeMQTT.online:
            raise OSError("ECONNRESET")
        while self.inbox:
            t, m = self.inbox.pop(0)
            self.cb(t, m)


def install(workdir):
    """Instala todos los mocks y deja el cwd en `workdir` (flash simulada)."""
    _install_time()
    _install_machine()
    net = types.ModuleType("network")
    net.STA_IF = 0
    net.WLAN = WLAN
    sys.modules["network"] = net
    d = types.ModuleType("dht")
    d.DHT22 = DHT22
    sys.modules["dht"] = d
    sys.modules["ubinascii"] = binascii
    mp = types.ModuleType("micropython")
    mp.schedule = lambda f, arg: f(arg)
    sys.modules["micropython"] = mp
    ntp = types.ModuleType("ntptime")
    ntp.settime = lambda: None
    sys.modules["ntptime"] = ntp
    um = types.ModuleType("umqtt")
    ums = types.ModuleType("umqtt.simple")
    ums.MQTTClient = FakeMQTT
    um.simple = ums
    sys.modules["umqtt"] = um
    sys.modules["umqtt.simple"] = ums
    import gc
    gc.mem_free = lambda: 150000
    if FIRMWARE_DIR not in sys.path:
        sys.path.insert(0, os.path.abspath(FIRMWARE_DIR))
    os.chdir(workdir)
