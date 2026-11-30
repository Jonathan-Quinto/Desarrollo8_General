"""
adafruit_io.py - Integración con Adafruit IO (plan gratuito) vía MQTT sobre TLS.

Feeds usados (9 de los 10 gratis). Con AIO_FEED_PREFIX=reefer:
  Datos (gateway -> nube): reefer-temperatura, reefer-humedad, reefer-co2, reefer-luz,
                           reefer-compresor, reefer-compuerta, reefer-alarma
  Control (nube -> gateway -> Pico W):
      reefer-comando        texto libre: "comp on", "ack", "profile FARMA"...
      reefer-compuerta-ctl  valor numérico del slider 0..90 -> "vent <n>"

Límite del plan gratis: 30 datos/minuto. Con CLOUD_INTERVAL_S=20 se envían
7 valores cada 20 s = 21 datos/min (holgado).
"""
import logging
import ssl

import paho.mqtt.client as mqtt

from .base import CloudAdapter

log = logging.getLogger("cloud.adafruit")

HOST = "io.adafruit.com"
PORT_TLS = 8883


class AdafruitIOCloud(CloudAdapter):
    name = "adafruit"

    def __init__(self, username, key, prefix="reefer", interval_s=20):
        super().__init__(interval_s)
        if not username or not key:
            raise ValueError("Faltan AIO_USERNAME / AIO_KEY en el .env")
        self.user = username
        self.prefix = prefix
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                  client_id=f"reefer-gw-{username}"[:23])
        self.client.username_pw_set(username, key)
        self.client.tls_set(cert_reqs=ssl.CERT_REQUIRED)
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.connected = False

    def feed(self, name):
        return f"{self.user}/feeds/{self.prefix}-{name}"

    def start(self, on_command):
        super().start(on_command)
        self.client.connect_async(HOST, PORT_TLS, keepalive=60)
        self.client.loop_start()

    def stop(self):
        self.client.loop_stop()
        self.client.disconnect()

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        self.connected = not reason_code.is_failure
        if self.connected:
            log.info("conectado a Adafruit IO como %s", self.user)
            client.subscribe(self.feed("comando"))
            client.subscribe(self.feed("compuerta-ctl"))
            client.subscribe(f"{self.user}/errors")
            client.subscribe(f"{self.user}/throttle")
        else:
            log.error("Adafruit IO rechazo la conexion: %s", reason_code)

    def _on_message(self, client, userdata, msg):
        text = msg.payload.decode(errors="replace").strip()
        if msg.topic.endswith("/errors") or msg.topic.endswith("/throttle"):
            log.warning("Adafruit IO dice: %s", text)
            return
        if msg.topic == self.feed("compuerta-ctl"):
            try:
                text = f"vent {int(float(text))}"
            except ValueError:
                return
        if text and self.on_command:
            self.on_command(text, "adafruit")

    def _send(self, device_id, t):
        if not self.connected:
            raise ConnectionError("sin conexion a Adafruit IO")
        values = {
            "temperatura": t.get("temp"),
            "humedad": t.get("hum"),
            "co2": t.get("co2"),
            "luz": t.get("lux"),
            "compresor": t.get("comp"),
            "compuerta": t.get("vent"),
            "alarma": self.alarm_text(t),
        }
        for name, value in values.items():
            if value is not None:
                self.client.publish(self.feed(name), str(value), qos=0)
        log.info("-> Adafruit IO: T=%s H=%s CO2=%s alarma=%s",
                 values["temperatura"], values["humedad"], values["co2"], values["alarma"])
