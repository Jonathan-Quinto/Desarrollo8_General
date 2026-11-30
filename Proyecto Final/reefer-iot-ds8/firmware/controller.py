# =============================================================================
#  controller.py - Lógica de control autónomo reactivo del contenedor reefer
# -----------------------------------------------------------------------------
#  Este módulo es LÓGICA PURA: no toca pines ni red. Recibe lecturas y la hora,
#  decide el estado de los actuadores y devuelve una lista de EVENTOS.
#  Gracias a eso se prueba en la PC con pytest (ver tests/test_controller.py).
#
#  Reglas implementadas:
#   R1 Termostato con histéresis -> compresor ON/OFF (modo AUTO)
#   R2 Protección anti ciclo corto del compresor (tiempo mínimo apagado)
#   R3 Puerta abierta -> compresor OFF y compuerta cerrada (ahorro/seguridad)
#   R4 Ventilación proporcional al CO2 y a la humedad (servo)
#   R5 Temperatura fuera de rango -> WARN; si dura > gracia -> CRIT (excursión)
#   R6 Apertura de puerta con contenedor SELLADO -> CRIT (enclavada)
#   R7 Movimiento (PIR) con contenedor SELLADO -> CRIT intrusión (enclavada)
#   R8 Luz interior con puerta cerrada y sellado -> CRIT brecha (enclavada)
#   R9 CO2 crítico -> WARN; puerta abierta demasiado tiempo -> WARN
#   R10 Falla del sensor DHT22 -> WARN (se mantiene el último estado seguro)
#
#  Alarmas "enclavadas" (seguridad): no se borran solas; requieren que la
#  condición desaparezca Y que un operador las reconozca (botón o comando ack).
# =============================================================================

INFO = "INFO"
WARN = "WARN"
CRIT = "CRIT"
_SEV_RANK = {INFO: 0, WARN: 1, CRIT: 2}

LATCHED = ("APERTURA_NO_AUTORIZADA", "INTRUSION", "BRECHA_LUZ")

MESSAGES = {
    "TEMP_FUERA_RANGO": "Temperatura fuera del rango del perfil",
    "EXCURSION_TEMP": "Excursion de temperatura prolongada",
    "APERTURA_NO_AUTORIZADA": "Puerta abierta con contenedor sellado",
    "PUERTA_PROLONGADA": "Puerta abierta demasiado tiempo",
    "INTRUSION": "Movimiento detectado con contenedor sellado",
    "BRECHA_LUZ": "Luz interior con puerta cerrada (posible brecha)",
    "CO2_ALTO": "Nivel de CO2 critico",
    "FALLA_SENSOR_TEMP": "Sin lectura valida del DHT22",
}


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


class Controller:
    def __init__(self, cfg):
        self.cfg = cfg
        self.mode = "AUTO"              # AUTO | MANUAL
        self.sealed = True              # contenedor precintado
        self.compressor = False
        self.comp_blocked = False       # True si R2 está impidiendo encender
        self.vent = 0                   # grados de apertura de la compuerta
        self.manual_comp = False
        self.manual_vent = 0
        self.alarms = {}                # code -> [sev, since_s]
        self.acked = True               # buzzer silenciado por operador
        self._cond = {}                 # condición instantánea de cada alarma
        self._comp_off_since = None
        self._exc_since = None
        self._door_since = None
        self._lux_count = 0
        self._last_motion = False
        self.last = {}                  # últimas entradas evaluadas
        self.set_profile(cfg.DEFAULT_PROFILE)

    # ------------------------------------------------------------ consultas --
    def level(self):
        """Severidad global: OK | WARN | CRIT."""
        best = -1
        for code in self.alarms:
            r = _SEV_RANK[self.alarms[code][0]]
            if r > best:
                best = r
        return "OK" if best < 1 else (WARN if best == 1 else CRIT)

    def buzzer_on(self):
        return self.level() == CRIT and not self.acked

    def top_alarm(self):
        """Código de la alarma más severa (para el LCD)."""
        top, rank = None, -1
        for code in self.alarms:
            r = _SEV_RANK[self.alarms[code][0]]
            if r > rank:
                top, rank = code, r
        return top

    def snapshot(self):
        return {
            "mode": self.mode,
            "profile": self.profile_name,
            "sp": self.setpoint,
            "comp": 1 if self.compressor else 0,
            "comp_blk": 1 if self.comp_blocked else 0,
            "vent": self.vent,
            "sealed": 1 if self.sealed else 0,
            "level": self.level(),
            "alarms": sorted(self.alarms.keys()),
            "acked": 1 if self.acked else 0,
        }

    # ----------------------------------------------------- órdenes externas --
    def set_profile(self, name):
        name = str(name).upper()
        if name not in self.cfg.PROFILES:
            return False, "perfil desconocido: " + name
        self.profile_name = name
        self.profile = dict(self.cfg.PROFILES[name])
        self.setpoint = float(self.profile["sp"])
        self._exc_since = None
        return True, "perfil " + name + " sp=" + str(self.setpoint)

    def set_setpoint(self, value):
        v = float(value)
        if v < -30 or v > 30:
            return False, "setpoint fuera de -30..30 C"
        self.setpoint = v
        self._exc_since = None
        return True, "setpoint=" + str(v)

    def set_mode(self, mode):
        mode = str(mode).upper()
        if mode not in ("AUTO", "MANUAL"):
            return False, "modo invalido (AUTO|MANUAL)"
        if mode == "MANUAL":
            self.manual_comp = self.compressor
            self.manual_vent = self.vent
        self.mode = mode
        return True, "modo " + mode

    def set_compressor(self, on):
        self.mode = "MANUAL"
        self.manual_comp = bool(on)
        return True, "compresor manual " + ("ON" if on else "OFF")

    def set_vent(self, angle):
        a = int(float(angle))
        a = _clamp(a, 0, self.cfg.VENT_MAX_ANGLE)
        self.mode = "MANUAL"
        self.manual_vent = a
        return True, "compuerta manual " + str(a) + " grados"

    def seal(self, on, now):
        """Sellar (precintar) o abrir el contenedor. Devuelve (ok, msg, eventos)."""
        events = []
        if on and self.last.get("door_open"):
            return False, "no se puede sellar con la puerta abierta", events
        self.sealed = bool(on)
        if not on:
            # al quitar el sello, las alarmas de seguridad dejan de aplicar
            for code in LATCHED:
                self._clear(code, now, events, "sello retirado")
        events.append(self._ev("SELLO", "SELLADO" if on else "SIN_SELLO", INFO,
                               "Contenedor sellado" if on else "Sello retirado"))
        return True, "sellado" if on else "sin sello", events

    def ack(self, now):
        """Reconocer alarmas: silencia el buzzer y libera enclavadas ya inactivas."""
        events = []
        self.acked = True
        for code in LATCHED:
            if code in self.alarms and not self._cond.get(code, False):
                self._clear(code, now, events, "reconocida por operador")
        events.append(self._ev("ACK", "ALARMAS_RECONOCIDAS", INFO,
                               "Alarmas reconocidas por operador"))
        return events

    # ------------------------------------------------------ lazo de control --
    def evaluate(self, inp, now):
        """
        inp: dict con temp, hum, co2, lux, door_open, motion (temp/hum pueden ser None)
        now: segundos (monótonos o epoch)
        Devuelve lista de eventos (dicts) generados en esta evaluación.
        """
        cfg = self.cfg
        ev = []
        temp = inp.get("temp")
        hum = inp.get("hum")
        co2 = inp.get("co2", 0) or 0
        lux = inp.get("lux", 0) or 0
        door = bool(inp.get("door_open"))
        motion = bool(inp.get("motion"))
        self.last = dict(inp)

        # R10 - falla de sensor
        self._alarm("FALLA_SENSOR_TEMP", temp is None, WARN, now, ev)

        # R1/R2/R3 - compresor
        if door:
            want = False
        elif self.mode == "MANUAL":
            want = self.manual_comp
        elif temp is None:
            want = self.compressor            # mantener último estado seguro
        elif temp > self.setpoint + cfg.HYSTERESIS_C:
            want = True
        elif temp < self.setpoint - cfg.HYSTERESIS_C:
            want = False
        else:
            want = self.compressor            # banda muerta
        self.comp_blocked = False
        if want and not self.compressor and self._comp_off_since is not None:
            if now - self._comp_off_since < cfg.COMP_MIN_OFF_S:
                want = False
                self.comp_blocked = True
        if want != self.compressor:
            if not want:
                self._comp_off_since = now
            self.compressor = want
            ev.append(self._ev("ACTUADOR", "COMPRESOR_" + ("ON" if want else "OFF"), INFO,
                               "Compresor " + ("encendido" if want else "apagado"),
                               {"temp": temp, "sp": self.setpoint, "door": door}))

        # R4 - compuerta de ventilación
        if self.mode == "MANUAL":
            vent = self.manual_vent
        elif door:
            vent = 0
        else:
            vent = 0
            cmax = self.profile["co2_max"]
            if co2 > cmax:
                frac = (co2 - cmax) / float(cmax)          # 0..1 entre cmax y 2*cmax
                vent = 30 + frac * (cfg.VENT_MAX_ANGLE - 30)
            if hum is not None and hum > self.profile["hum_max"]:
                vent = max(vent, 45)
            vent = int(_clamp(vent, 0, cfg.VENT_MAX_ANGLE))
            vent = (vent // 15) * 15                       # pasos de 15° (evita "temblor")
        if vent != self.vent:
            ev.append(self._ev("ACTUADOR", "COMPUERTA", INFO,
                               "Compuerta de " + str(self.vent) + " a " + str(vent) + " grados",
                               {"co2": co2, "hum": hum}))
            self.vent = vent

        # R5 - rango de temperatura / excursión
        if temp is not None:
            tol = self.profile["tol"]
            out = temp < self.setpoint - tol or temp > self.setpoint + tol
            if out:
                if self._exc_since is None:
                    self._exc_since = now
                self._alarm("TEMP_FUERA_RANGO", True, WARN, now, ev, {"temp": temp, "sp": self.setpoint})
                self._alarm("EXCURSION_TEMP", now - self._exc_since >= cfg.EXCURSION_GRACE_S,
                            CRIT, now, ev, {"temp": temp, "sp": self.setpoint})
            else:
                self._exc_since = None
                self._alarm("TEMP_FUERA_RANGO", False, WARN, now, ev)
                self._alarm("EXCURSION_TEMP", False, CRIT, now, ev)

        # R6/R9 - puerta
        if door:
            if self._door_since is None:
                self._door_since = now
                ev.append(self._ev("PUERTA", "PUERTA_ABIERTA", INFO, "Puerta abierta"))
            self._alarm("PUERTA_PROLONGADA", now - self._door_since > cfg.DOOR_MAX_OPEN_S, WARN, now, ev)
        else:
            if self._door_since is not None:
                ev.append(self._ev("PUERTA", "PUERTA_CERRADA", INFO, "Puerta cerrada",
                                   {"dur_s": round(now - self._door_since, 1)}))
                self._door_since = None
            self._alarm("PUERTA_PROLONGADA", False, WARN, now, ev)
        self._alarm("APERTURA_NO_AUTORIZADA", door and self.sealed, CRIT, now, ev)

        # R7 - intrusión / movimiento
        if motion and not self._last_motion and not self.sealed:
            ev.append(self._ev("MOVIMIENTO", "MOVIMIENTO", INFO, "Movimiento con contenedor abierto"))
        self._last_motion = motion
        self._alarm("INTRUSION", motion and self.sealed, CRIT, now, ev)

        # R8 - brecha de luz (confirmada en N muestras consecutivas)
        if not door and lux > cfg.LUX_BREACH:
            self._lux_count += 1
        else:
            self._lux_count = 0
        self._alarm("BRECHA_LUZ", self.sealed and self._lux_count >= cfg.LUX_CONFIRM_SAMPLES,
                    CRIT, now, ev, {"lux": lux})

        # R9 - CO2 crítico
        self._alarm("CO2_ALTO", co2 > cfg.CO2_CRITICAL_PPM, WARN, now, ev, {"co2": co2})
        return ev

    # ------------------------------------------------------------ internos ---
    def _ev(self, etype, code, sev, msg, data=None):
        return {"type": etype, "code": code, "sev": sev, "msg": msg, "data": data or {}}

    def _alarm(self, code, active, sev, now, events, data=None):
        self._cond[code] = bool(active)
        if code in LATCHED and code in self.alarms:
            return                                  # enclavada: solo se borra con ack
        if active and code not in self.alarms:
            self.alarms[code] = [sev, now]
            if sev == CRIT:
                self.acked = False                  # nueva crítica -> vuelve a sonar
            events.append(self._ev("ALARM_ON", code, sev, MESSAGES.get(code, code), data))
        elif not active and code in self.alarms:
            self._clear(code, now, events, "condicion normalizada")

    def _clear(self, code, now, events, reason):
        if code not in self.alarms:
            return
        sev, since = self.alarms.pop(code)
        events.append(self._ev("ALARM_OFF", code, sev, MESSAGES.get(code, code) + " - " + reason,
                               {"dur_s": round(now - since, 1)}))
