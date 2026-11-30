"""
simulador_dispositivo.py - Contenedor reefer VIRTUAL (en la PC) para pruebas.

Reutiliza la MISMA lógica del firmware (firmware/controller.py y protocol.py)
y agrega una física simple: la temperatura sube hacia el ambiente de Panamá
(~30 °C) cuando el compresor está apagado y baja cuando está encendido.

Sirve para:
  * probar el gateway, la base de datos y el dashboard sin abrir Wokwi;
  * generar datos históricos (modo --rapido) para las consultas;
  * tener un plan B en la sustentación si Wokwi falla.

Uso:
    python tools/simulador_dispositivo.py                    # tiempo real (5 s)
    python tools/simulador_dispositivo.py --rapido --pasos 500
    python tools/simulador_dispositivo.py --broker localhost --port 1883
"""
import argparse
import json
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import paho.mqtt.client as mqtt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "firmware"))
sys.path.insert(1, str(ROOT / "gateway"))
import config as cfg  # noqa: E402   (config del firmware: umbrales y perfiles)
import protocol  # noqa: E402
import settings  # noqa: E402
from controller import Controller  # noqa: E402

AMBIENTE_C = 30.0


class VirtualReefer:
    def __init__(self, device_id, client, prefix, rapido=False):
        self.dev = device_id
        self.c = client
        self.base = f"{prefix}/{device_id}"
        self.ctrl = Controller(cfg)
        # seq inicial basado en la hora: dos corridas del simulador nunca chocan
        self.seq = int(time.time() * 1000)
        self.rapido = rapido
        self.sim_t = time.time()
        self.temp = 13.5
        self.hum = 86.0
        self.co2 = 700
        self.door = False
        self.motion = False
        self.door_close_at = None

    # ------------------------------------------------------------ mensajes --
    def now_ms(self):
        return int((self.sim_t if self.rapido else time.time()) * 1000)

    def stamp(self, obj):
        self.seq += 1
        ms = self.now_ms()
        obj.update(dev=self.dev, seq=self.seq, ts=ms, synced=1,
                   iso=datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z")
        return obj

    def pub(self, kind, obj, retain=False):
        self.c.publish(f"{self.base}/{kind}", json.dumps(obj), qos=1, retain=retain)

    def emit(self, events):
        for e in events:
            self.pub("event", self.stamp(e))
            print(f"  evento {e['sev']:4} {e['code']}")

    # -------------------------------------------------------------- física --
    def physics(self, dt):
        target = self.ctrl.setpoint - 4 if self.ctrl.compressor else AMBIENTE_C
        rate = 0.010 if self.ctrl.compressor else 0.004
        if self.door:
            rate *= 3
        self.temp += (target - self.temp) * rate * dt + random.uniform(-0.05, 0.05)
        self.hum = max(40, min(99, self.hum + random.uniform(-0.4, 0.4)))
        self.co2 += random.uniform(-20, 35) - self.ctrl.vent * 0.6
        self.co2 = max(400, min(5000, self.co2))
        # eventos aleatorios: apertura de puerta / movimiento
        if not self.door and random.random() < 0.01:
            self.door = True
            self.door_close_at = self.sim_t + random.uniform(10, 90)
        if self.door and self.sim_t >= self.door_close_at:
            self.door = False
        self.motion = random.random() < 0.005

    def step(self, dt):
        self.sim_t += dt
        self.physics(dt)
        inp = {"temp": round(self.temp, 1), "hum": round(self.hum, 1), "co2": int(self.co2),
               "lux": 300.0 if self.door else 1.0, "door_open": self.door, "motion": self.motion}
        self.emit(self.ctrl.evaluate(inp, self.sim_t))
        if self.ctrl.buzzer_on() and random.random() < 0.15:      # un operador reconoce
            self.emit(self.ctrl.ack(self.sim_t))
        t = {"temp": inp["temp"], "hum": inp["hum"], "co2": inp["co2"], "lux": inp["lux"],
             "door": int(self.door), "motion": int(self.motion), "rssi": -60, "outbox": 0,
             "mem": 150000, "up": self.seq}
        t.update(self.ctrl.snapshot())
        self.pub("telemetry", self.stamp(t))
        print(f"#{self.seq % 100000:5} T={t['temp']:6.1f} H={t['hum']:5.1f} CO2={t['co2']:5} "
              f"comp={t['comp']} vent={t['vent']:2} puerta={t['door']} {t['level']}")

    # ------------------------------------------------------------ comandos --
    def on_command(self, payload):
        if not payload.strip():
            return
        now = self.sim_t
        try:
            cid, cmd, args = protocol.parse(payload)
        except ValueError as e:
            self.pub("cmd/ack", self.stamp({"id": None, "cmd": None, "args": [], "ok": False, "msg": str(e)}))
            return
        c = self.ctrl
        ok, msg = True, "ok"
        if cmd == "comp":
            ok, msg = c.set_compressor(protocol.parse_bool(args[0]))
        elif cmd == "vent":
            ok, msg = c.set_vent(args[0])
        elif cmd == "mode":
            ok, msg = c.set_mode(args[0])
        elif cmd == "profile":
            ok, msg = c.set_profile(args[0])
        elif cmd == "sp":
            ok, msg = c.set_setpoint(args[0])
        elif cmd == "seal":
            ok, msg, evs = c.seal(protocol.parse_bool(args[0]), now)
            self.emit(evs)
        elif cmd == "ack":
            self.emit(c.ack(now))
            msg = "alarmas reconocidas"
        else:
            msg = f"{cmd} simulado"
        print(f"  comando {cmd} {args} -> {msg}")
        self.pub("cmd/ack", self.stamp({"id": cid, "cmd": cmd, "args": args, "ok": ok, "msg": msg}))


def main():
    ap = argparse.ArgumentParser(description="Contenedor reefer virtual")
    ap.add_argument("--dev", default=settings.DEFAULT_DEVICE_ID + "-SIM")
    ap.add_argument("--broker", default=settings.MQTT_BROKER)
    ap.add_argument("--port", type=int, default=settings.MQTT_PORT)
    ap.add_argument("--intervalo", type=float, default=5.0, help="segundos entre muestras")
    ap.add_argument("--rapido", action="store_true", help="no esperar (genera histórico rápido)")
    ap.add_argument("--pasos", type=int, default=0, help="0 = infinito")
    a = ap.parse_args()

    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"reefer-sim-{random.randint(0, 99999)}")
    base = f"{settings.MQTT_PREFIX}/{a.dev}"
    c.will_set(base + "/status", json.dumps({"dev": a.dev, "online": 0}), qos=1, retain=True)
    dev = VirtualReefer(a.dev, c, settings.MQTT_PREFIX, a.rapido)
    if a.rapido:
        dev.sim_t = time.time() - a.pasos * a.intervalo      # histórico que termina "ahora"
    c.on_connect = lambda cl, u, f, rc, p: cl.subscribe(base + "/cmd", qos=1)
    c.on_message = lambda cl, u, m: dev.on_command(m.payload)
    c.connect(a.broker, a.port, 60)
    c.loop_start()
    time.sleep(1)
    c.publish(base + "/status", json.dumps({"dev": a.dev, "online": 1, "fw": "sim", "loc": "Simulador PC"}),
              qos=1, retain=True)
    dev.emit([{"type": "SISTEMA", "code": "ARRANQUE", "sev": "INFO", "msg": "Simulador iniciado", "data": {}}])
    n = 0
    try:
        while a.pasos == 0 or n < a.pasos:
            dev.step(a.intervalo)
            n += 1
            time.sleep(0.02 if a.rapido else a.intervalo)
    except KeyboardInterrupt:
        pass
    time.sleep(1)
    c.publish(base + "/status", json.dumps({"dev": a.dev, "online": 0}), qos=1, retain=True)
    time.sleep(0.5)
    c.loop_stop()
    c.disconnect()


if __name__ == "__main__":
    main()
