"""
enviar_comando.py - Envía un comando al Pico W por MQTT y espera su ACK.

Ejemplos:
    python gateway/enviar_comando.py "comp on"
    python gateway/enviar_comando.py "profile FARMA"
    python gateway/enviar_comando.py "msg Inspeccion aduana"
    python gateway/enviar_comando.py --ayuda-comandos

Si el bridge está corriendo, el comando y su ACK quedan registrados en SQLite.
"""
import argparse
import json
import sys
import threading
import time
import uuid
from pathlib import Path

import paho.mqtt.client as mqtt

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parent.parent / "firmware"))
import protocol  # noqa: E402
import settings  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description="Enviar comando al contenedor")
    ap.add_argument("texto", nargs="?", help='comando, ej. "comp on"')
    ap.add_argument("--dev", default=settings.DEFAULT_DEVICE_ID)
    ap.add_argument("--timeout", type=float, default=10)
    ap.add_argument("--ayuda-comandos", action="store_true")
    a = ap.parse_args(argv)

    if a.ayuda_comandos or not a.texto:
        print("Comandos disponibles:")
        for line in protocol.help_text():
            print("  ", line)
        return 0
    try:
        protocol.parse(a.texto)
    except ValueError as e:
        print("Comando invalido:", e)
        return 2

    base = f"{settings.MQTT_PREFIX}/{a.dev}"
    cmd_id = f"cli-{int(time.time())}-{uuid.uuid4().hex[:6]}"
    got = threading.Event()
    result = {}

    def on_connect(c, u, f, rc, p):
        c.subscribe(base + "/cmd/ack", qos=1)
        c.publish(base + "/cmd", json.dumps({"id": cmd_id, "raw": a.texto, "src": "cli"}), qos=1)
        result["t0"] = time.monotonic()
        print(f"-> {base}/cmd  [{cmd_id}] {a.texto}")

    def on_message(c, u, msg):
        ack = json.loads(msg.payload)
        if ack.get("id") == cmd_id:
            result.update(ack)
            result["lat"] = (time.monotonic() - result["t0"]) * 1000
            got.set()

    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"reefer-cli-{uuid.uuid4().hex[:6]}")
    if settings.MQTT_USER:
        c.username_pw_set(settings.MQTT_USER, settings.MQTT_PASSWORD)
    c.on_connect = on_connect
    c.on_message = on_message
    c.connect(settings.MQTT_BROKER, settings.MQTT_PORT, 30)
    c.loop_start()
    ok = got.wait(a.timeout)
    c.loop_stop()
    c.disconnect()
    if not ok:
        print(f"Sin respuesta en {a.timeout}s (¿el Pico W/Wokwi está corriendo?)")
        return 1
    estado = "EJECUTADO" if result.get("ok") else "RECHAZADO"
    print(f"<- ACK {estado}: {result.get('msg')}  ({result['lat']:.0f} ms)")
    return 0 if result.get("ok") else 3


if __name__ == "__main__":
    sys.exit(main())
