"""Pruebas unitarias de las reglas del controlador (lógica pura, sin hardware)."""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "firmware")))

import config as cfg            # noqa: E402
from controller import Controller   # noqa: E402

BASE = {"temp": 13.5, "hum": 85, "co2": 800, "lux": 1, "door_open": False, "motion": False}


def inp(**kw):
    d = dict(BASE)
    d.update(kw)
    return d


def codes(events, etype=None):
    return [e["code"] for e in events if etype is None or e["type"] == etype]


def test_estado_normal_sin_alarmas():
    c = Controller(cfg)
    ev = c.evaluate(inp(), 0)
    assert c.level() == "OK" and not codes(ev, "ALARM_ON")


def test_termostato_con_histeresis():
    c = Controller(cfg)
    c.evaluate(inp(temp=14.5), 0)
    assert c.compressor is True
    c.evaluate(inp(temp=13.4), 20)          # dentro de banda muerta: sigue ON
    assert c.compressor is True
    c.evaluate(inp(temp=12.9), 40)          # bajo sp - histéresis: OFF
    assert c.compressor is False


def test_proteccion_ciclo_corto():
    c = Controller(cfg)
    c.evaluate(inp(temp=15), 0)
    c.evaluate(inp(temp=12), 1)             # se apaga en t=1
    c.evaluate(inp(temp=15), 3)             # quiere encender a los 2 s
    assert c.compressor is False and c.comp_blocked
    c.evaluate(inp(temp=15), 1 + cfg.COMP_MIN_OFF_S + 0.1)
    assert c.compressor is True


def test_puerta_apaga_compresor_y_cierra_compuerta():
    c = Controller(cfg)
    c.evaluate(inp(temp=16, co2=3000), 0)
    assert c.compressor and c.vent > 0
    c.evaluate(inp(temp=16, co2=3000, door_open=True), 1)
    assert not c.compressor and c.vent == 0


def test_ventilacion_proporcional_al_co2():
    c = Controller(cfg)
    c.evaluate(inp(co2=1000), 0)
    assert c.vent == 0
    c.evaluate(inp(co2=1800), 1)
    v1 = c.vent
    c.evaluate(inp(co2=2900), 2)
    assert 0 < v1 < c.vent <= cfg.VENT_MAX_ANGLE
    assert c.vent % 15 == 0


def test_excursion_warn_y_luego_crit():
    c = Controller(cfg)
    ev = c.evaluate(inp(temp=20), 0)
    assert "TEMP_FUERA_RANGO" in codes(ev, "ALARM_ON") and c.level() == "WARN"
    ev = c.evaluate(inp(temp=20), cfg.EXCURSION_GRACE_S + 1)
    assert "EXCURSION_TEMP" in codes(ev, "ALARM_ON") and c.level() == "CRIT"
    ev = c.evaluate(inp(temp=13.5), cfg.EXCURSION_GRACE_S + 10)
    off = [e for e in ev if e["type"] == "ALARM_OFF"]
    assert {e["code"] for e in off} == {"TEMP_FUERA_RANGO", "EXCURSION_TEMP"}
    assert all(e["data"]["dur_s"] > 0 for e in off)


def test_intrusion_enclavada_requiere_ack():
    c = Controller(cfg)
    ev = c.evaluate(inp(motion=True), 0)
    assert "INTRUSION" in codes(ev, "ALARM_ON") and c.buzzer_on()
    c.evaluate(inp(motion=False), 5)
    assert "INTRUSION" in c.alarms                 # sigue enclavada
    c.ack(6)
    assert "INTRUSION" not in c.alarms and not c.buzzer_on()


def test_ack_no_libera_si_condicion_sigue_activa():
    c = Controller(cfg)
    c.evaluate(inp(door_open=True), 0)
    c.ack(1)
    assert "APERTURA_NO_AUTORIZADA" in c.alarms
    assert not c.buzzer_on()                       # pero el buzzer se silencia


def test_sin_sello_no_hay_alarmas_de_seguridad():
    c = Controller(cfg)
    ok, _, _ = c.seal(False, 0)
    assert ok
    ev = c.evaluate(inp(door_open=True, motion=True, lux=500), 1)
    assert not set(codes(ev, "ALARM_ON")) & {"INTRUSION", "APERTURA_NO_AUTORIZADA", "BRECHA_LUZ"}
    assert "PUERTA_ABIERTA" in codes(ev) and "MOVIMIENTO" in codes(ev)


def test_no_se_puede_sellar_con_puerta_abierta():
    c = Controller(cfg)
    c.seal(False, 0)
    c.evaluate(inp(door_open=True), 1)
    ok, msg, _ = c.seal(True, 2)
    assert not ok and "puerta" in msg


def test_brecha_de_luz_requiere_confirmacion():
    c = Controller(cfg)
    c.evaluate(inp(lux=400), 0)
    assert "BRECHA_LUZ" not in c.alarms
    c.evaluate(inp(lux=400), 2)
    assert "BRECHA_LUZ" in c.alarms


def test_modo_manual_y_perfiles():
    c = Controller(cfg)
    c.set_compressor(True)
    c.evaluate(inp(temp=0), 0)                     # en AUTO estaría OFF
    assert c.compressor and c.mode == "MANUAL"
    assert c.set_profile("congelado")[0] and c.setpoint == -18.0
    assert not c.set_profile("helado")[0]
    assert not c.set_setpoint(99)[0]
    c.set_mode("auto")
    c.evaluate(inp(temp=-18), 30)
    assert c.mode == "AUTO"


def test_falla_sensor_mantiene_ultimo_estado():
    c = Controller(cfg)
    c.evaluate(inp(temp=16), 0)
    ev = c.evaluate(inp(temp=None, hum=None), 2)
    assert "FALLA_SENSOR_TEMP" in codes(ev, "ALARM_ON") and c.compressor


def test_co2_critico():
    c = Controller(cfg)
    ev = c.evaluate(inp(co2=4000), 0)
    assert "CO2_ALTO" in codes(ev, "ALARM_ON") and c.vent == cfg.VENT_MAX_ANGLE
