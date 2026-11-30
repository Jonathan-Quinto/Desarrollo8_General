"""
bridge.py - Gateway de borde: MQTT (HiveMQ) <-> SQLite <-> Nube (Adafruit IO / ThingSpeak)

    Pico W ──MQTT──▶ broker ──▶ bridge ──▶ SQLite (lecturas, eventos, comandos)
                                     └──▶ Nube (dashboard en tiempo real)
    Nube (botón/slider/TalkBack) ──▶ bridge ──MQTT .../cmd──▶ Pico W ──ACK──▶ bridge ──▶ SQLite

Uso:
    python gateway/bridge.py                 # usa la configuración del .env
    python gateway/bridge.py --cloud none    # solo MQTT + SQLite
"""
import argparse
import json
import logging
import signal
import sys
import time
import uuid
from pathlib import Path

import paho.mqtt.client as mqtt

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parent.parent / "firmware"))
import protocol  # noqa: E402  (misma gramática de comandos que el Pico W)
import settings  # noqa: E402
from cloud import create_cloud  # noqa: E402
from db import Database  # noqa: E402

log = logging.getLogger("bridge")


def canonical(text):
    """Nombre canónico del comando ("compresor on" -> "comp"); None si es inválido."""
    try:
        return protocol.parse(text)[1]
    except ValueError:
        return None


def new_cmd_id(origen):
    return f"{origen[:3]}-{int(time.time())}-{uuid.uuid4().hex[:6]}"


class Bridge:
    def __init__(self, db, cloud, broker=None, port=None, prefix=None, default_device=None):
        self.db = db
        self.cloud = cloud
        self.prefix = (prefix or settings.MQTT_PREFIX).rstrip("/")
        self.default_device = default_device or settings.DEFAULT_DEVICE_ID
        self.broker = broker or settings.MQTT_BROKER
        self.port = port or settings.MQTT_PORT
        self.stats = {"telemetry": 0, "event": 0, "ack": 0, "dup": 0, "cmd": 0, "err": 0}
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                  client_id=f"reefer-bridge-{uuid.uuid4().hex[:8]}")
        if settings.MQTT_USER:
            self.client.username_pw_set(settings.MQTT_USER, settings.MQTT_PASSWORD)
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message
        self.client.reconnect_delay_set(min_delay=1, max_delay=30)
        self._running = False

    # ------------------------------------------------------------------ MQTT --
    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            log.error("broker rechazo la conexion: %s", reason_code)
            return
        topic = f"{self.prefix}/+/#"
        client.subscribe(topic, qos=1)
        log.info("conectado a %s:%s  suscrito a %s", self.broker, self.port, topic)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        log.warning("desconectado del broker (%s); reintentando...", reason_code)

    def _on_message(self, client, userdata, msg):
        rest = msg.topic[len(self.prefix) + 1:]           # "<device>/<tipo>[/ack]"
        parts = rest.split("/", 1)
        if len(parts) != 2:
            return
        device_id, kind = parts
        raw = msg.payload.decode(errors="replace")
        try:
            if kind == "cmd":
                self._record_outgoing(device_id, raw)
                return
            data = json.loads(raw)
            if kind == "telemetry":
                self._handle_telemetry(device_id, data)
            elif kind == "event":
                self._handle_event(device_id, data)
            elif kind == "status":
                self.db.upsert_device_status(device_id, data)
                log.info("[%s] %s", device_id, "ONLINE" if data.get("online") else "OFFLINE (LWT)")
            elif kind == "cmd/ack":
                estado = self.db.ack_command(device_id, data)
                self.stats["ack"] += 1
                log.info("[%s] ACK %s %s -> %s (%s)", device_id, data.get("cmd"),
                         data.get("args"), estado, data.get("msg"))
        except Exception as exc:
            self.stats["err"] += 1
            log.exception("error procesando %s: %s", msg.topic, exc)

    def _handle_telemetry(self, device_id, t):
        if self.db.insert_reading(device_id, t):
            self.stats["telemetry"] += 1
            log.info("[%s] #%s T=%s°C H=%s%% CO2=%s Luz=%s Comp=%s Vent=%s %s",
                     device_id, t.get("seq"), t.get("temp"), t.get("hum"), t.get("co2"),
                     t.get("lux"), t.get("comp"), t.get("vent"), t.get("level"))
            self.cloud.push_telemetry(device_id, t)
        else:
            self.stats["dup"] += 1

    def _handle_event(self, device_id, e):
        if self.db.insert_event(device_id, e):
            self.stats["event"] += 1
            lvl = logging.WARNING if e.get("sev") in ("WARN", "CRIT") else logging.INFO
            log.log(lvl, "[%s] EVENTO %s %s %s - %s", device_id, e.get("sev"), e.get("type"),
                    e.get("code"), e.get("msg"))
            self.cloud.push_event(device_id, e)
        else:
            self.stats["dup"] += 1

    def _record_outgoing(self, device_id, raw):
        """Registra cualquier comando que pase por el broker (aunque no lo envíe el bridge)."""
        try:
            obj = json.loads(raw)
            cmd_id = obj.get("id")
            text = obj.get("raw") or " ".join([str(obj.get("cmd", ""))] + [str(a) for a in obj.get("args", [])])
            origen = obj.get("src", "externo")
        except (ValueError, AttributeError):
            cmd_id, text, origen = None, raw.strip(), "externo"
        comando = canonical(text) if text else None
        self.db.insert_command(cmd_id, device_id, text, comando, origen)

    # ------------------------------------------------------------- comandos --
    def send_command(self, text, origen="cli", device_id=None):
        """Envía un comando (texto) al dispositivo con id de correlación."""
        device_id = device_id or self.default_device
        cmd_id = new_cmd_id(origen)
        payload = json.dumps({"id": cmd_id, "raw": text, "src": origen})
        comando = canonical(text)
        if comando is None:
            log.warning("comando '%s' no es valido; se envia igual y el dispositivo lo rechazara", text)
        self.db.insert_command(cmd_id, device_id, text, comando, origen)
        self.client.publish(f"{self.prefix}/{device_id}/cmd", payload, qos=1)
        self.stats["cmd"] += 1
        log.info("[%s] COMANDO %s desde %s: %s", device_id, cmd_id, origen, text)
        return cmd_id

    # ------------------------------------------------------------- ciclo ---
    def start(self):
        self.client.connect_async(self.broker, self.port, keepalive=60)
        self.client.loop_start()
        self.cloud.start(lambda text, origen: self.send_command(text, origen))
        self._running = True

    def stop(self):
        self._running = False
        self.cloud.stop()
        self.client.loop_stop()
        self.client.disconnect()

    def run_forever(self):
        self.start()
        last_expire = last_stats = time.monotonic()
        try:
            while self._running:
                self.cloud.tick()
                now = time.monotonic()
                if now - last_expire > 5:
                    n = self.db.expire_commands(settings.CMD_TIMEOUT_S)
                    if n:
                        log.warning("%d comando(s) sin respuesta del dispositivo", n)
                    last_expire = now
                if now - last_stats > 60:
                    log.info("resumen: %s | nube=%s envios=%s", self.stats, self.cloud.name, self.cloud.pushes)
                    last_stats = now
                time.sleep(1)
        finally:
            self.stop()


def main():
    ap = argparse.ArgumentParser(description="Gateway Reefer Monitor: MQTT -> SQLite -> Nube")
    ap.add_argument("--cloud", help="adafruit | thingspeak | none (sobrescribe el .env)")
    ap.add_argument("--broker", help="host del broker MQTT")
    ap.add_argument("--port", type=int)
    ap.add_argument("--db", help="ruta del archivo SQLite")
    args = ap.parse_args()

    logging.basicConfig(level=settings.LOG_LEVEL, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
                        datefmt="%H:%M:%S")
    if args.cloud:
        settings.CLOUD_PROVIDER = args.cloud.lower()
    db = Database(args.db or settings.DB_PATH, settings.SQL_DIR)
    cloud = create_cloud(settings)
    bridge = Bridge(db, cloud, broker=args.broker, port=args.port)
    log.info("BD: %s | nube: %s | prefijo: %s", args.db or settings.DB_PATH, cloud.name, bridge.prefix)

    def _sigterm(*_):
        bridge._running = False
    signal.signal(signal.SIGTERM, _sigterm)
    try:
        bridge.run_forever()
    except KeyboardInterrupt:
        log.info("detenido por el usuario")


if __name__ == "__main__":
    main()
