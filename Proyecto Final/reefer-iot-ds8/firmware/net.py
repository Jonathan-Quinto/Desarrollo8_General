# =============================================================================
#  net.py - Conectividad: WiFi + cliente MQTT con reconexión y LWT
# -----------------------------------------------------------------------------
#  * LWT (Last Will & Testament): si el Pico se cae sin despedirse, el broker
#    publica {"online":0} en .../status (retained) -> la nube sabe que murió.
#  * Reconexión con backoff exponencial (2s, 4s, 8s... máx 60s) para no
#    saturar el broker ni bloquear el lazo de control.
#  * publish() lanza OSError si no hay conexión -> main.py guarda en la outbox.
# =============================================================================

import time
import network
import machine
import ubinascii

try:
    import ujson as json
except ImportError:
    import json

try:
    from umqtt.simple import MQTTClient
except ImportError:
    from umqtt_simple import MQTTClient     # respaldo incluido en el proyecto


class Net:
    def __init__(self, cfg, on_message):
        self.cfg = cfg
        self.on_message = on_message
        self.wlan = network.WLAN(network.STA_IF)
        self.client = None
        self.mqtt_ok = False
        self.client_id = cfg.DEVICE_ID + "-" + ubinascii.hexlify(machine.unique_id()).decode()
        self._backoff_s = 2
        self._next_try = 0
        self.reconnects = 0
        self._ping_ms = cfg.MQTT_KEEPALIVE * 500   # PINGREQ a la mitad del keepalive
        self._last_ping = 0

    # ---------------------------------------------------------------- WiFi --
    def wifi_connect(self, timeout_s=None):
        timeout_s = timeout_s or self.cfg.WIFI_TIMEOUT_S
        if self.wlan.isconnected():
            return True
        self.wlan.active(True)
        print("[wifi] conectando a", self.cfg.WIFI_SSID)
        self.wlan.connect(self.cfg.WIFI_SSID, self.cfg.WIFI_PASSWORD)
        t0 = time.ticks_ms()
        while not self.wlan.isconnected():
            if time.ticks_diff(time.ticks_ms(), t0) > timeout_s * 1000:
                print("[wifi] timeout")
                return False
            time.sleep_ms(200)
        print("[wifi] OK ip =", self.wlan.ifconfig()[0])
        return True

    def wifi_ok(self):
        return self.wlan.isconnected()

    def rssi(self):
        try:
            return self.wlan.status("rssi")
        except Exception:
            return None

    # ---------------------------------------------------------------- MQTT --
    def _status_payload(self, online):
        return json.dumps({"dev": self.cfg.DEVICE_ID, "online": 1 if online else 0,
                           "fw": self.cfg.FW_VERSION, "loc": self.cfg.CONTAINER_LOCATION})

    def mqtt_connect(self):
        cfg = self.cfg
        try:
            c = MQTTClient(self.client_id, cfg.MQTT_BROKER, port=cfg.MQTT_PORT,
                           user=cfg.MQTT_USER, password=cfg.MQTT_PASSWORD,
                           keepalive=cfg.MQTT_KEEPALIVE)
            c.set_callback(self._on_raw)
            c.set_last_will(cfg.TOPIC_STATUS, self._status_payload(False), retain=True)
            c.connect()
            c.subscribe(cfg.TOPIC_CMD)
            self.client = c
            self.mqtt_ok = True
            self._last_ping = time.ticks_ms()
            self._backoff_s = 2
            self.reconnects += 1
            c.publish(cfg.TOPIC_STATUS, self._status_payload(True), retain=True)
            print("[mqtt] conectado a", cfg.MQTT_BROKER, "como", self.client_id)
            return True
        except Exception as e:
            print("[mqtt] fallo conexion:", e)
            self._drop()
            return False

    def _on_raw(self, topic, msg):
        self.on_message(topic, msg)

    def _drop(self):
        self.mqtt_ok = False
        if self.client:
            try:
                self.client.sock.close()
            except Exception:
                pass
        self.client = None

    def ensure(self, now_s):
        """Supervisión periódica: reconecta WiFi/MQTT respetando el backoff."""
        if self.mqtt_ok and self.wifi_ok():
            return True
        if now_s < self._next_try:
            return False
        ok = self.wifi_connect(5) and self.mqtt_connect()
        if not ok:
            self._next_try = now_s + self._backoff_s
            self._backoff_s = min(self._backoff_s * 2, 60)
        return ok

    def simulate_outage(self, now_s, secs):
        """Corta MQTT a propósito por `secs` segundos (demo de store & forward)."""
        self._drop()
        self._next_try = now_s + secs
        self._backoff_s = 2

    def publish(self, topic, payload, retain=False):
        if not self.mqtt_ok:
            raise OSError("mqtt offline")
        if not isinstance(payload, (bytes, bytearray)):
            payload = str(payload).encode()
        try:
            self.client.publish(topic.encode(), payload, retain)
        except Exception as e:
            print("[mqtt] publish fallo:", e)
            self._drop()
            raise OSError("publish fallo")

    def poll(self):
        """Revisa (sin bloquear) si llegaron comandos y mantiene vivo el keepalive."""
        if not self.mqtt_ok:
            return
        try:
            now = time.ticks_ms()
            if self._ping_ms and time.ticks_diff(now, self._last_ping) >= self._ping_ms:
                self.client.ping()                  # PINGREQ: el broker no nos corta
                self._last_ping = now
            self.client.check_msg()
        except Exception as e:
            print("[mqtt] conexion perdida:", e)
            self._drop()
