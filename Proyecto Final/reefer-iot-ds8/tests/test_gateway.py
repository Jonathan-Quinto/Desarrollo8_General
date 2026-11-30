"""Pruebas del gateway: base de datos SQLite, vistas y manejo de mensajes MQTT."""
import json
import os
import sys
import time
import types

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "gateway"))

from db import Database  # noqa: E402

SQL = os.path.join(ROOT, "sql")


def tel(seq, temp=13.5, ts=None, **kw):
    ts = ts or int(time.time() * 1000)
    d = {"dev": "D1", "seq": seq, "ts": ts, "iso": "2026-12-01T13:00:00.000Z", "synced": 1,
         "temp": temp, "hum": 85, "co2": 800, "lux": 1.0, "door": 0, "motion": 0, "comp": 1,
         "vent": 0, "mode": "AUTO", "profile": "BANANO", "sp": 13.5, "sealed": 1, "level": "OK",
         "alarms": []}
    d.update(kw)
    return d


@pytest.fixture
def db():
    d = Database(":memory:", SQL)
    yield d
    d.close()


def test_lectura_idempotente(db):
    assert db.insert_reading("D1", tel(1)) is True
    assert db.insert_reading("D1", tel(1)) is False          # reenvío de outbox
    assert db.insert_reading("D1", tel(2)) is True
    assert db.stats()["lecturas"] == 2


def test_hora_no_sincronizada_usa_hora_del_gateway(db):
    db.insert_reading("D1", tel(5, ts=1000, synced=0))
    row = db.query("SELECT ts_dispositivo, hora_sincronizada FROM lecturas")[0]
    assert row["hora_sincronizada"] == 0 and row["ts_dispositivo"] > 1_700_000_000_000


def test_eventos_y_alarmas_abiertas(db):
    now = int(time.time() * 1000)
    db.insert_event("D1", {"seq": 1, "ts": now - 5000, "type": "ALARM_ON", "code": "INTRUSION", "sev": "CRIT", "msg": "x"})
    db.insert_event("D1", {"seq": 2, "ts": now - 4000, "type": "ALARM_ON", "code": "CO2_ALTO", "sev": "WARN", "msg": "y"})
    db.insert_event("D1", {"seq": 3, "ts": now - 1000, "type": "ALARM_OFF", "code": "INTRUSION", "sev": "CRIT",
                           "msg": "z", "data": {"dur_s": 4}})
    abiertas = [a["codigo"] for a in db.open_alarms()]
    assert abiertas == ["CO2_ALTO"]
    assert db.events(10, "crit")[0]["tipo"] == "ALARM_OFF"


def test_excursiones(db):
    now = int(time.time() * 1000)
    db.insert_event("D1", {"seq": 1, "ts": now, "type": "ALARM_OFF", "code": "TEMP_FUERA_RANGO",
                           "sev": "WARN", "data": {"dur_s": 95.5}})
    ex = db.excursions()
    assert len(ex) == 1 and ex[0]["duracion_s"] == 95.5


def test_ciclo_de_comando_con_latencia(db):
    db.insert_command("c-1", "D1", "comp on", "comp", "adafruit")
    time.sleep(0.02)
    assert db.ack_command("D1", {"id": "c-1", "cmd": "comp", "ok": True, "msg": "ok"}) == "EJECUTADO"
    c = db.commands()[0]
    assert c["estado"] == "EJECUTADO" and c["latencia_ms"] >= 10


def test_comando_sin_id_se_empareja(db):
    db.insert_command(None, "D1", "ack", "ack", "externo")
    db.ack_command("D1", {"id": None, "cmd": "ack", "ok": True, "msg": "ok"})
    assert db.stats()["comandos"] == 1
    assert db.commands()[0]["estado"] == "EJECUTADO"


def test_comando_expira(db):
    db.insert_command("c-2", "D1", "vent 30", "vent", "cli")
    db.conn.execute("UPDATE comandos SET enviado_en = '2020-01-01T00:00:00.000Z'")
    assert db.expire_commands(30) == 1
    assert db.commands()[0]["estado"] == "SIN_RESPUESTA"


def test_resumen_horario(db):
    now = int(time.time() * 1000)
    for i, t in enumerate([13.0, 14.0, 15.0]):
        db.insert_reading("D1", tel(i + 1, temp=t, ts=now - i * 1000, comp=i % 2))
    r = db.hourly_summary(2)
    assert r and r[0]["muestras"] == 3 and r[0]["temp_prom"] == 14.0


# ------------------------------------------------------------- bridge -------
class FakeCloud:
    name = "fake"
    pushes = 0

    def __init__(self):
        self.tel, self.ev = [], []

    def push_telemetry(self, d, t):
        self.tel.append(t)

    def push_event(self, d, e):
        self.ev.append(e)


def test_bridge_enruta_mensajes(db):
    import bridge as B
    cloud = FakeCloud()
    br = B.Bridge(db, cloud, broker="localhost", port=1883, prefix="p/x", default_device="D1")
    sent = []
    br.client = types.SimpleNamespace(publish=lambda t, p, qos=0: sent.append((t, p)))

    def msg(topic, obj):
        payload = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        return types.SimpleNamespace(topic=topic, payload=payload)

    br._on_message(None, None, msg("p/x/D1/telemetry", tel(1)))
    br._on_message(None, None, msg("p/x/D1/telemetry", tel(1)))       # duplicado
    br._on_message(None, None, msg("p/x/D1/event", {"seq": 2, "ts": 1, "type": "ALARM_ON",
                                                     "code": "INTRUSION", "sev": "CRIT"}))
    br._on_message(None, None, msg("p/x/D1/status", {"online": 1, "fw": "1.0.0", "loc": "Balboa"}))
    cid = br.send_command("compresor on", "adafruit")
    br._on_message(None, None, msg("p/x/D1/cmd", {"id": cid, "raw": "compresor on", "src": "adafruit"}))
    br._on_message(None, None, msg("p/x/D1/cmd/ack", {"id": cid, "cmd": "comp", "ok": True, "msg": "ok"}))
    br._on_message(None, None, msg("p/x/D1/cmd", b"vent 45"))           # desde cliente web HiveMQ
    br._on_message(None, None, msg("p/x/D1/cmd/ack", {"id": None, "cmd": "vent", "ok": True, "msg": "ok"}))

    assert br.stats["telemetry"] == 1 and br.stats["dup"] == 1 and br.stats["event"] == 1
    assert len(cloud.tel) == 1 and len(cloud.ev) == 1
    assert sent and sent[0][0] == "p/x/D1/cmd" and json.loads(sent[0][1])["raw"] == "compresor on"
    cmds = {c["texto_original"]: c for c in db.commands()}
    assert cmds["compresor on"]["comando"] == "comp" and cmds["compresor on"]["estado"] == "EJECUTADO"
    assert cmds["vent 45"]["estado"] == "EJECUTADO" and len(cmds) == 2
    assert db.query("SELECT online, ubicacion FROM dispositivos")[0] == {"online": 1, "ubicacion": "Balboa"}


def test_alarm_text():
    from cloud.base import CloudAdapter
    assert CloudAdapter.alarm_text({"level": "OK"}) == "OK"
    assert CloudAdapter.alarm_text({"level": "CRIT", "alarms": ["INTRUSION", "CO2_ALTO"]}) == "CRIT: INTRUSION, CO2_ALTO"
