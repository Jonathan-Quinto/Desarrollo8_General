# =============================================================================
#  app.py - Aplicación principal del firmware "Reefer Monitor" (Pico W)
#  Proyecto Final - Desarrollo de Software VIII (UTP) - Grupo 4
# -----------------------------------------------------------------------------
#  Arquitectura ORIENTADA A EVENTOS:
#
#   Timer HW (100 ms) ─┐                         ┌─▶ _on_sample   (sensores + control)
#   IRQ puerta  ───────┤                         ├─▶ _on_gpio     (reacción inmediata)
#   IRQ PIR     ───────┼──▶ EventBus.dispatch() ─┼─▶ _on_button   (reconocer alarma)
#   IRQ botón   ───────┤        (lazo main)      ├─▶ _on_publish  (telemetría MQTT)
#   MQTT .../cmd ──────┘                         ├─▶ _on_ui       (LCD, LED, buzzer)
#                                                ├─▶ _on_net      (WiFi/MQTT/outbox/NTP)
#                                                └─▶ _on_command  (comandos remotos)
#
#  El lazo principal solo despacha eventos y revisa MQTT sin bloquear.
# =============================================================================

import gc
import time
import machine
from machine import Pin

try:
    import ujson as json
except ImportError:
    import json

import config as cfg
import protocol
from event_bus import (EventBus, EV_SAMPLE, EV_PUBLISH, EV_UI, EV_NET,
                       EV_DOOR, EV_MOTION, EV_BUTTON, EV_COMMAND)
from scheduler import Scheduler
from timeutil import Clock
from storage import Storage
from controller import Controller
from sensors import TempHumSensor, CO2Sensor, LightSensor, DigitalInput
from actuators import Relay, Servo, Buzzer, RgbLed, Display
from net import Net

NTP_RESYNC_S = 3600


class ReeferApp:
    def __init__(self):
        self.bus = EventBus()
        self.clock = Clock(cfg.UTC_OFFSET_H)
        self.store = Storage(cfg)
        self.ctrl = Controller(cfg)
        self.sched = Scheduler(self.bus, cfg.TICK_MS)
        self.publish_ms = cfg.PUBLISH_MS

        # --- sensores ---
        self.th = TempHumSensor(cfg.PIN_DHT)
        self.co2 = CO2Sensor(cfg.PIN_CO2_ADC, cfg.CO2_MIN_PPM, cfg.CO2_MAX_PPM)
        self.light = LightSensor(cfg.PIN_LDR_ADC, cfg.LDR_VCC, cfg.LDR_GAMMA, cfg.LDR_RL10)
        self.door = DigitalInput(cfg.PIN_DOOR, self.bus, EV_DOOR, pull=Pin.PULL_UP,
                                 debounce_ms=cfg.DEBOUNCE_MS, active_level=cfg.DOOR_OPEN_LEVEL)
        self.pir = DigitalInput(cfg.PIN_PIR, self.bus, EV_MOTION, debounce_ms=cfg.DEBOUNCE_MS)
        self.btn = DigitalInput(cfg.PIN_BTN_ACK, self.bus, EV_BUTTON, pull=Pin.PULL_UP,
                                trigger=Pin.IRQ_FALLING, active_level=0, debounce_ms=200)

        # --- actuadores ---
        self.relay = Relay(cfg.PIN_RELAY)
        self.servo = Servo(cfg.PIN_SERVO)
        self.buzzer = Buzzer(cfg.PIN_BUZZER)
        self.led = RgbLed(cfg.PIN_LED_R, cfg.PIN_LED_G, cfg.PIN_LED_B)
        self.lcd = Display(cfg)

        self.net = Net(cfg, self._on_mqtt_message)
        self.inputs = {"temp": None, "hum": None, "co2": 0, "lux": 0.0,
                       "door_open": False, "motion": False}
        self._blink = False
        self._alarm_sound = False
        self._page = 0
        self._page_t = 0
        self._msg_text = ""
        self._msg_until = 0
        self._reboot_at = None
        self._outage_s = None

        self._restore_state()
        self._wire_events()

    # ------------------------------------------------------------- arranque --
    def _restore_state(self):
        st = self.store.state
        c = self.ctrl
        try:
            if "profile" in st:
                c.set_profile(st["profile"])
            if "sp" in st:
                c.set_setpoint(st["sp"])
            if "sealed" in st:
                c.sealed = bool(st["sealed"])
            if st.get("mode") == "MANUAL":
                c.mode = "MANUAL"
                c.manual_comp = bool(st.get("mcomp", False))
                c.manual_vent = int(st.get("mvent", 0))
            if "pub_ms" in st:
                self.publish_ms = int(st["pub_ms"])
        except Exception as e:
            print("[app] estado guardado invalido:", e)

    def _persist(self):
        c = self.ctrl
        self.store.save_state(profile=c.profile_name, sp=c.setpoint, sealed=c.sealed,
                              mode=c.mode, mcomp=c.manual_comp, mvent=c.manual_vent,
                              pub_ms=self.publish_ms)

    def _wire_events(self):
        b = self.bus
        b.subscribe(EV_SAMPLE, self._on_sample)
        b.subscribe(EV_PUBLISH, self._on_publish)
        b.subscribe(EV_UI, self._on_ui)
        b.subscribe(EV_NET, self._on_net)
        b.subscribe(EV_DOOR, self._on_gpio)
        b.subscribe(EV_MOTION, self._on_gpio)
        b.subscribe(EV_BUTTON, self._on_button)
        b.subscribe(EV_COMMAND, self._on_command)

    def start(self):
        print("=" * 44)
        print(" Reefer Monitor", cfg.FW_VERSION, "-", cfg.DEVICE_ID)
        print(" Arranque #", self.store.state.get("boots"), " seq inicial", self.store.seq)
        print("=" * 44)
        self.lcd.show("Reefer Monitor", "Conectando...")
        self.led.set(0, 0, 255)
        if self.net.wifi_connect():
            self.lcd.show("WiFi OK", "Sincronizando...")
            if self.clock.sync(cfg.NTP_HOST):
                print("[clock] NTP OK ->", Clock.iso(self.clock.epoch_ms()))
            self.net.mqtt_connect()
        self._on_sample(None)                       # primera lectura inmediata
        self._emit({"type": "SISTEMA", "code": "ARRANQUE", "sev": "INFO",
                    "msg": "Dispositivo iniciado",
                    "data": {"boots": self.store.state.get("boots"), "fw": cfg.FW_VERSION,
                             "profile": self.ctrl.profile_name, "sealed": self.ctrl.sealed,
                             "outbox": self.store.outbox_count}})
        self.sched.every(cfg.SAMPLE_MS, EV_SAMPLE)
        self.sched.every(self.publish_ms, EV_PUBLISH)
        self.sched.every(cfg.UI_MS, EV_UI)
        self.sched.every(cfg.NET_CHECK_MS, EV_NET)
        self.sched.start()

    def run(self):
        self.start()
        while True:
            self.bus.dispatch()
            self.net.poll()
            if self._reboot_at is not None and self.clock.mono_s() >= self._reboot_at:
                self.sched.stop()
                machine.reset()
            time.sleep_ms(10)

    # ------------------------------------------------------------ utilidades --
    def _stamp(self, obj):
        ms = self.clock.epoch_ms()
        obj["dev"] = cfg.DEVICE_ID
        obj["seq"] = self.store.next_seq()
        obj["ts"] = ms
        obj["iso"] = Clock.iso(ms)
        obj["synced"] = 1 if self.clock.synced else 0
        return obj

    def _send(self, topic, obj, retain=False):
        """Publica; si no se puede, guarda en la outbox (store & forward)."""
        payload = json.dumps(obj)
        if self.store.outbox_count > 0:            # preservar el orden
            self.store.enqueue(topic, payload)
            if self.net.mqtt_ok:
                self.store.flush(self.net.publish)
            return
        try:
            self.net.publish(topic, payload, retain)
        except OSError:
            self.store.enqueue(topic, payload)

    def _emit(self, ev):
        """Sella, guarda localmente y publica un evento."""
        ev = self._stamp(ev)
        self.store.log({"k": "ev", "seq": ev["seq"], "ts": ev["ts"], "code": ev["code"], "sev": ev["sev"]})
        print("[evento]", ev["sev"], ev["code"], "-", ev["msg"])
        self._send(cfg.TOPIC_EVENT, ev)
        if ev.get("type") == "ALARM_ON" and ev.get("sev") == "CRIT":
            self._page_t = 0

    def _apply_outputs(self):
        self.relay.set(self.ctrl.compressor)
        self.servo.write(self.ctrl.vent)

    def _evaluate(self):
        for ev in self.ctrl.evaluate(self.inputs, self.clock.mono_s()):
            self._emit(ev)
        self._apply_outputs()

    # ------------------------------------------------------------ manejadores --
    def _on_sample(self, _):
        temp, hum = self.th.read()
        self.inputs["temp"] = temp
        self.inputs["hum"] = hum
        self.inputs["co2"] = self.co2.read()
        self.inputs["lux"] = self.light.read()
        self.inputs["door_open"] = self.door.active()
        self.inputs["motion"] = self.pir.active()
        self._evaluate()

    def _on_gpio(self, _src):
        # Reacción INMEDIATA (no espera al próximo muestreo de 2 s)
        self.inputs["door_open"] = self.door.active()
        self.inputs["motion"] = self.pir.active()
        self._evaluate()

    def _on_button(self, _src):
        for ev in self.ctrl.ack(self.clock.mono_s()):
            self._emit(ev)
        self.buzzer.chirp(1500, 60)

    def _on_publish(self, _):
        self._send(cfg.TOPIC_TELEMETRY, self._telemetry())

    def _telemetry(self):
        i = self.inputs
        t = {"temp": i["temp"], "hum": i["hum"], "co2": i["co2"], "lux": i["lux"],
             "door": 1 if i["door_open"] else 0, "motion": 1 if i["motion"] else 0}
        t.update(self.ctrl.snapshot())
        t["rssi"] = self.net.rssi()
        t["outbox"] = self.store.outbox_count
        t["mem"] = gc.mem_free()
        t["up"] = int(self.clock.mono_s())
        t = self._stamp(t)
        self.store.log({"k": "tm", "seq": t["seq"], "ts": t["ts"], "temp": t["temp"],
                        "hum": t["hum"], "co2": t["co2"], "comp": t["comp"]})
        return t

    def _on_net(self, _):
        now = self.clock.mono_s()
        was_ok = self.net.mqtt_ok
        if self.net.ensure(now):
            if not was_ok:
                print("[net] reconectado; outbox pendiente:", self.store.outbox_count)
            if self.store.outbox_count:
                n = self.store.flush(self.net.publish)
                print("[outbox] reenviados", n, "quedan", self.store.outbox_count)
            last = self.clock.last_sync_mono
            if last is None or now - last > NTP_RESYNC_S:
                self.clock.sync(cfg.NTP_HOST)
        gc.collect()

    def _on_mqtt_message(self, topic, msg):
        self.bus.post(EV_COMMAND, msg)

    def _on_command(self, payload):
        if not payload or not bytes(payload).strip():
            return          # payload vacío (p. ej. borrar un retained): se ignora
        now = self.clock.mono_s()
        cmd_id, cmd, args = None, None, []
        try:
            cmd_id, cmd, args = protocol.parse(payload)
            ok, msg = self._exec(cmd, args, now)
        except Exception as e:
            ok, msg = False, str(e)
        print("[cmd]", cmd, args, "->", "OK" if ok else "ERROR", msg)
        self.store.log({"k": "cmd", "id": cmd_id, "cmd": cmd, "ok": ok})
        self._send(cfg.TOPIC_ACK, self._stamp({"id": cmd_id, "cmd": cmd, "args": args,
                                               "ok": ok, "msg": msg}))
        self.buzzer.chirp(3000 if ok else 400, 80)
        if self._outage_s:                       # el ACK sale ANTES de cortar la red
            self.net.simulate_outage(now, self._outage_s)
            self._outage_s = None

    def _exec(self, cmd, args, now):
        c = self.ctrl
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
            for ev in evs:
                self._emit(ev)
        elif cmd == "ack":
            for ev in c.ack(now):
                self._emit(ev)
            ok, msg = True, "alarmas reconocidas"
        elif cmd == "interval":
            s = int(float(args[0]))
            if not 2 <= s <= 60:
                return False, "intervalo fuera de 2..60 s"
            self.publish_ms = s * 1000
            self.sched.set_period(EV_PUBLISH, self.publish_ms)
            ok, msg = True, "telemetria cada %d s" % s
        elif cmd == "status":
            self._on_publish(None)
            return True, "estado publicado"
        elif cmd == "msg":
            self._msg_text = args[0]
            self._msg_until = now + 10
            return True, "mensaje en LCD"
        elif cmd == "offline":
            s = int(float(args[0]))
            if not 5 <= s <= 120:
                return False, "corte fuera de 5..120 s"
            self._outage_s = s
            return True, "simulando corte de red por %d s" % s
        elif cmd == "reboot":
            self._reboot_at = now + 1.5
            return True, "reiniciando"
        else:
            return False, "no implementado"
        if ok:
            self._persist()
            self._evaluate()          # aplicar de inmediato
        return ok, msg

    # ------------------------------------------------------- interfaz local --
    def _on_ui(self, _):
        self._blink = not self._blink
        level = self.ctrl.level()
        # LED RGB (semáforo)
        if level == "CRIT":
            self.led.set(255, 0, 0) if self._blink else self.led.set(0, 0, 0)
        elif level == "WARN":
            self.led.set(255, 140, 0)
        elif not self.net.mqtt_ok:
            self.led.set(0, 0, 255)
        else:
            self.led.set(0, 255, 0)
        # Buzzer intermitente solo para alarmas críticas no reconocidas
        if self.ctrl.buzzer_on():
            self._alarm_sound = True
            self.buzzer.tone(2500) if self._blink else self.buzzer.off()
        elif self._alarm_sound:
            self._alarm_sound = False
            self.buzzer.off()
        self._update_lcd(level)

    def _update_lcd(self, level):
        now = self.clock.mono_s()
        i = self.inputs
        c = self.ctrl
        t = "--.-" if i["temp"] is None else "%.1f" % i["temp"]
        if now < self._msg_until:
            self.lcd.show("MSG REMOTO:", self._msg_text)
            return
        if level == "CRIT":
            self.lcd.show("!" + (c.top_alarm() or "ALARMA"),
                          ("ACK? " if not c.acked else "") + "T:" + t + "C")
            return
        self._page_t += cfg.UI_MS
        if self._page_t >= cfg.LCD_PAGE_MS:
            self._page_t = 0
            self._page = (self._page + 1) % 4
        h = "--" if i["hum"] is None else "%d" % i["hum"]
        if self._page == 0:
            self.lcd.show("T:%sC H:%s%%" % (t, h),
                          "SP:%.1f CMP:%s" % (c.setpoint, "ON" if c.compressor else "OFF"))
        elif self._page == 1:
            self.lcd.show("CO2:%dppm" % i["co2"], "Luz:%.0flx V:%d" % (i["lux"], c.vent))
        elif self._page == 2:
            self.lcd.show("%s %s" % (c.profile_name, c.mode),
                          "SELLO:%s PTA:%s" % ("SI" if c.sealed else "NO",
                                               "AB" if i["door_open"] else "CE"))
        else:
            self.lcd.show("MQTT:%s OB:%d" % ("OK" if self.net.mqtt_ok else "--", self.store.outbox_count),
                          self.clock.local_hms() + (" W" if level == "WARN" else ""))

