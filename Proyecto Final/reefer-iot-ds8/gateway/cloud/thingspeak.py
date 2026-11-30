"""
thingspeak.py - Integración con ThingSpeak (MathWorks) vía API REST.

Datos -> canal con 8 campos (update cada >= 15 s en plan gratis):
  field1 temperatura  field2 humedad   field3 co2      field4 luz
  field5 compresor    field6 compuerta field7 nivel_alarma (0/1/2)  field8 puerta
  status = texto de alarmas activas

Comandos <- TalkBack: el gateway consulta la cola cada TS_TALKBACK_POLL_S y
ejecuta el siguiente comando ("comp on", "ack", ...). Los comandos se agregan
desde la web de ThingSpeak (Apps > TalkBack) o con el script del README.
"""
import logging

import requests

from .base import ALARM_LEVEL_NUM, CloudAdapter

log = logging.getLogger("cloud.thingspeak")

API = "https://api.thingspeak.com"


class ThingSpeakCloud(CloudAdapter):
    name = "thingspeak"

    def __init__(self, write_key, talkback_id=None, talkback_key=None, interval_s=20, poll_s=10):
        super().__init__(max(interval_s, 15))
        if not write_key:
            raise ValueError("Falta TS_WRITE_KEY en el .env")
        self.write_key = write_key
        self.tb_id = talkback_id
        self.tb_key = talkback_key
        self.poll_s = poll_s
        self._last_poll = 0.0
        self.http = requests.Session()

    def _send(self, device_id, t):
        data = {
            "api_key": self.write_key,
            "field1": t.get("temp"),
            "field2": t.get("hum"),
            "field3": t.get("co2"),
            "field4": t.get("lux"),
            "field5": t.get("comp"),
            "field6": t.get("vent"),
            "field7": ALARM_LEVEL_NUM.get(t.get("level", "OK"), 0),
            "field8": t.get("door"),
            "status": f"{device_id} {self.alarm_text(t)}",
        }
        r = self.http.post(f"{API}/update.json", data=data, timeout=8)
        r.raise_for_status()
        if r.text.strip() in ("0", ""):
            raise RuntimeError("ThingSpeak rechazo el update (limite de 15 s o clave invalida)")
        log.info("-> ThingSpeak entry %s", r.json().get("entry_id"))

    def _poll_commands(self, now):
        if not (self.tb_id and self.tb_key) or now - self._last_poll < self.poll_s:
            return
        self._last_poll = now
        try:
            r = self.http.post(f"{API}/talkbacks/{self.tb_id}/commands/execute.json",
                               data={"api_key": self.tb_key}, timeout=8)
            if r.status_code != 200 or not r.text.strip() or r.text.strip() in ("{}", "-1"):
                return
            cmd = r.json().get("command_string", "").strip()
            if cmd and self.on_command:
                log.info("<- TalkBack: %s", cmd)
                self.on_command(cmd, "thingspeak")
        except Exception as exc:
            log.warning("TalkBack no disponible: %s", exc)
