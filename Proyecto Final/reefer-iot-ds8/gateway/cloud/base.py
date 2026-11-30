"""
base.py - Interfaz común de las plataformas en la nube (patrón Adapter/Strategy).

El bridge no sabe si habla con Adafruit IO o ThingSpeak: solo llama a estos
métodos. Cambiar de plataforma = cambiar CLOUD_PROVIDER en el .env.
"""
import logging
import time

log = logging.getLogger("cloud")

ALARM_LEVEL_NUM = {"OK": 0, "WARN": 1, "CRIT": 2}


class CloudAdapter:
    name = "base"

    def __init__(self, interval_s=20):
        self.interval_s = interval_s
        self.on_command = None          # callback(texto_comando, origen)
        self._pending = None            # última telemetría aún no enviada
        self._last_push = 0.0
        self.pushes = 0

    # ---- ciclo de vida ----
    def start(self, on_command):
        self.on_command = on_command

    def stop(self):
        pass

    # ---- datos hacia la nube (con throttling) ----
    def push_telemetry(self, device_id, t):
        self._pending = (device_id, t)

    def push_event(self, device_id, e):
        """Por defecto los eventos se reflejan en el siguiente envío periódico."""

    def tick(self):
        """Llamado ~1 vez por segundo por el bridge."""
        now = time.monotonic()
        if self._pending and now - self._last_push >= self.interval_s:
            dev, t = self._pending
            try:
                self._send(dev, t)
                self.pushes += 1
                self._pending = None
            except Exception as exc:          # la nube caída no detiene el gateway
                log.warning("[%s] envio fallido: %s", self.name, exc)
            self._last_push = now
        self._poll_commands(now)

    # ---- a implementar ----
    def _send(self, device_id, t):
        raise NotImplementedError

    def _poll_commands(self, now):
        pass

    @staticmethod
    def alarm_text(t):
        level = t.get("level", "OK")
        alarms = t.get("alarms") or []
        return level if not alarms else f"{level}: {', '.join(alarms)}"


class NullCloud(CloudAdapter):
    """Sin nube (solo MQTT + SQLite). Útil para pruebas."""
    name = "none"

    def _send(self, device_id, t):
        log.debug("telemetria (sin nube) %s seq=%s", device_id, t.get("seq"))
