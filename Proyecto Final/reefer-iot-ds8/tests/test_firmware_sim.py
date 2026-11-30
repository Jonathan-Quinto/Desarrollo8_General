"""
Prueba de integración del firmware completo corriendo en la PC con mocks de
MicroPython (ver fw_mocks.py). Verifica el flujo extremo a extremo:
sensores -> controlador -> actuadores -> eventos MQTT -> outbox -> comandos.
"""
import json
import pytest

import fw_mocks as M


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    M.install(tmp_path_factory.mktemp("flash"))
    import config as cfg
    M.ADC.values[cfg.PIN_CO2_ADC] = 3000          # CO2 bajo
    M.ADC.values[cfg.PIN_LDR_ADC] = 62000         # contenedor oscuro
    M.Pin.levels[cfg.PIN_DOOR] = 0                # puerta cerrada
    from app import ReeferApp
    a = ReeferApp()
    a.start()
    return a


def published(topic_suffix):
    return [json.loads(p) for t, p in M.FakeMQTT.published if t.endswith(topic_suffix)]


def step(app, ms=2000):
    M.FakeClock.advance(ms)
    app._on_sample(None)
    app.bus.dispatch()


def test_arranque_publica_evento_y_estado(app):
    evs = published("/event")
    assert evs and evs[0]["code"] == "ARRANQUE"
    assert evs[0]["seq"] > 0 and evs[0]["iso"].endswith("Z")
    assert any(t.endswith("/status") for t, _ in M.FakeMQTT.published)
    assert app.ctrl.level() == "OK"
    assert app.lcd.ok and M.I2C.log, "el LCD debió inicializarse por I2C"


def test_telemetria_tiene_campos(app):
    app._on_publish(None)
    t = published("/telemetry")[-1]
    for k in ("temp", "hum", "co2", "lux", "door", "comp", "vent", "sealed", "level", "seq", "ts"):
        assert k in t
    assert t["temp"] == 13.5 and t["level"] == "OK"


def test_puerta_abierta_sellado_genera_alarma_critica(app):
    import config as cfg
    M.Pin.set_level(cfg.PIN_DOOR, cfg.DOOR_OPEN_LEVEL)   # IRQ
    app.bus.dispatch()
    codes = [e["code"] for e in published("/event")]
    assert "APERTURA_NO_AUTORIZADA" in codes
    assert app.relay.state is False                       # compresor apagado por puerta
    assert app.ctrl.buzzer_on()
    app._on_ui(None)
    assert M.PWM.instances[cfg.PIN_LED_R].duty_u16() in (0, 255 * 257)


def test_boton_ack_libera_alarma_enclavada(app):
    import config as cfg
    M.Pin.set_level(cfg.PIN_DOOR, 1 - cfg.DOOR_OPEN_LEVEL)   # cerrar
    app.bus.dispatch()
    M.Pin.set_level(cfg.PIN_BTN_ACK, 0)                       # presionar ACK
    app.bus.dispatch()
    M.Pin.levels[cfg.PIN_BTN_ACK] = 1
    assert "APERTURA_NO_AUTORIZADA" not in app.ctrl.alarms
    assert not app.ctrl.buzzer_on()


def test_comando_texto_y_json(app):
    import config as cfg
    cli = M.FakeMQTT.instance
    cli.inbox.append((cfg.TOPIC_CMD, b"comp on"))
    cli.inbox.append((cfg.TOPIC_CMD, json.dumps({"id": "c-9", "raw": "profile FARMA"}).encode()))
    cli.inbox.append((cfg.TOPIC_CMD, b"volar alto"))
    M.FakeClock.advance(20000)          # supera protección anti ciclo corto
    app.net.poll()
    app.bus.dispatch()
    acks = published("/cmd/ack")[-3:]
    assert acks[0]["ok"] and acks[0]["cmd"] == "comp"
    assert acks[1]["ok"] and acks[1]["id"] == "c-9"
    assert not acks[2]["ok"]
    assert app.ctrl.profile_name == "FARMA" and app.ctrl.mode == "MANUAL"
    assert app.relay.state is True
    assert app.store.state["profile"] == "FARMA"          # persistido


def test_outbox_store_and_forward(app):
    M.FakeMQTT.online = False
    app._on_publish(None)                  # falla -> outbox
    app._on_publish(None)
    assert app.store.outbox_count >= 2
    assert not app.net.mqtt_ok
    seqs_pend = app.store.outbox_count
    M.FakeMQTT.online = True
    M.FakeClock.advance(70000)
    app._on_net(None)                      # reconecta y vacía
    assert app.net.mqtt_ok
    assert app.store.outbox_count == 0
    tel = published("/telemetry")
    seqs = [t["seq"] for t in tel]
    assert seqs == sorted(seqs), "el reenvío debe respetar el orden"
    assert seqs_pend >= 2


def test_falla_dht_genera_advertencia(app):
    M.DHT22.fail = True
    for _ in range(3):
        step(app)
    assert "FALLA_SENSOR_TEMP" in app.ctrl.alarms
    M.DHT22.fail = False
    step(app)
    assert "FALLA_SENSOR_TEMP" not in app.ctrl.alarms


def test_estado_se_restaura_tras_reinicio(app):
    from app import ReeferApp
    seq_antes = app.store.seq
    b = ReeferApp()                        # "reinicio" leyendo la misma flash
    assert b.ctrl.profile_name == "FARMA"
    assert b.store.seq > seq_antes         # la secuencia nunca retrocede


def test_comando_offline_simula_corte_y_reenvia(app):
    import config as cfg
    cli = M.FakeMQTT.instance
    cli.inbox.append((cfg.TOPIC_CMD, b"offline 30"))
    app.net.poll()
    app.bus.dispatch()
    assert published("/cmd/ack")[-1]["ok"]          # el ACK salió antes del corte
    assert not app.net.mqtt_ok
    app._on_publish(None)
    assert app.store.outbox_count >= 1
    M.FakeClock.advance(5000)
    app._on_net(None)                               # aún dentro del corte
    assert not app.net.mqtt_ok
    M.FakeClock.advance(30000)
    app._on_net(None)
    assert app.net.mqtt_ok and app.store.outbox_count == 0
