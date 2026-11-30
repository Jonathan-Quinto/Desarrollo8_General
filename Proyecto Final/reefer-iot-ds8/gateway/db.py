"""
db.py - Capa de acceso a datos (SQLite) del gateway.

* Crea el esquema ejecutando sql/01_schema.sql y sql/02_vistas.sql.
* Inserciones idempotentes (INSERT OR IGNORE sobre UNIQUE(device_id, seq)).
* Thread-safe: un Lock protege la conexión (paho y la nube usan hilos).
* Expone las consultas históricas que usan historico.py y el bridge.
"""
import json
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path


def utc_now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _iso_from_ms(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class Database:
    def __init__(self, path, sql_dir):
        self.path = Path(path)
        if str(path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        self._init_schema(Path(sql_dir))

    def _init_schema(self, sql_dir):
        with self.lock:
            for name in ("01_schema.sql", "02_vistas.sql"):
                self.conn.executescript((sql_dir / name).read_text(encoding="utf-8"))
            self.conn.commit()

    def close(self):
        with self.lock:
            self.conn.close()

    # ------------------------------------------------------------- helpers --
    def _exec(self, sql, params=()):
        with self.lock:
            cur = self.conn.execute(sql, params)
            self.conn.commit()
            return cur

    def query(self, sql, params=()):
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    @staticmethod
    def _timestamps(msg):
        """Si el Pico no tenía hora NTP, se usa la hora de llegada al gateway."""
        if msg.get("synced", 1) and msg.get("ts"):
            return int(msg["ts"]), msg.get("iso") or _iso_from_ms(msg["ts"]), 1
        ms = int(time.time() * 1000)
        return ms, _iso_from_ms(ms), 0

    def ensure_device(self, device_id):
        self._exec("INSERT OR IGNORE INTO dispositivos (device_id) VALUES (?)", (device_id,))

    # ---------------------------------------------------------- escrituras --
    def upsert_device_status(self, device_id, status):
        self._exec(
            """INSERT INTO dispositivos (device_id, ubicacion, firmware, online, ultimo_cambio)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(device_id) DO UPDATE SET
                   ubicacion = COALESCE(excluded.ubicacion, ubicacion),
                   firmware  = COALESCE(excluded.firmware, firmware),
                   online    = excluded.online,
                   ultimo_cambio = excluded.ultimo_cambio""",
            (device_id, status.get("loc"), status.get("fw"), int(bool(status.get("online"))), utc_now_iso()))

    def insert_reading(self, device_id, t):
        self.ensure_device(device_id)
        ts, iso, synced = self._timestamps(t)
        cur = self._exec(
            """INSERT OR IGNORE INTO lecturas
               (device_id, seq, ts_dispositivo, ts_iso, hora_sincronizada, temperatura, humedad,
                co2_ppm, luz_lux, puerta_abierta, movimiento, compresor, compuerta_grados, modo,
                perfil, setpoint, sellado, nivel_alarma, alarmas_activas, rssi, memoria_libre,
                outbox_pendientes)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (device_id, int(t["seq"]), ts, iso, synced, t.get("temp"), t.get("hum"), t.get("co2"),
             t.get("lux"), t.get("door"), t.get("motion"), t.get("comp"), t.get("vent"), t.get("mode"),
             t.get("profile"), t.get("sp"), t.get("sealed"), t.get("level"),
             json.dumps(t.get("alarms", [])), t.get("rssi"), t.get("mem"), t.get("outbox")))
        return cur.rowcount == 1          # False = duplicado ignorado

    def insert_event(self, device_id, e):
        self.ensure_device(device_id)
        ts, iso, synced = self._timestamps(e)
        cur = self._exec(
            """INSERT OR IGNORE INTO eventos
               (device_id, seq, ts_dispositivo, ts_iso, hora_sincronizada, tipo, codigo, severidad,
                mensaje, datos)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (device_id, int(e["seq"]), ts, iso, synced, e.get("type", "SISTEMA"), e.get("code", "?"),
             e.get("sev", "INFO"), e.get("msg"), json.dumps(e.get("data", {}), ensure_ascii=False)))
        return cur.rowcount == 1

    def insert_command(self, cmd_id, device_id, text, comando, origen):
        self._exec(
            """INSERT OR IGNORE INTO comandos (cmd_id, device_id, origen, comando, texto_original)
               VALUES (?,?,?,?,?)""", (cmd_id, device_id, origen, comando, text))

    def ack_command(self, device_id, ack):
        """Actualiza el comando con el ACK del dispositivo (calcula latencia)."""
        estado = "EJECUTADO" if ack.get("ok") else "RECHAZADO"
        now = utc_now_iso()
        cmd_id = ack.get("id")
        with self.lock:
            if cmd_id:
                row = self.conn.execute("SELECT id, enviado_en FROM comandos WHERE cmd_id = ?",
                                        (cmd_id,)).fetchone()
            else:   # comando de texto plano sin id: se empareja con el último pendiente igual
                row = self.conn.execute(
                    """SELECT id, enviado_en FROM comandos WHERE cmd_id IS NULL AND device_id = ?
                       AND estado = 'ENVIADO' AND (comando = ? OR comando IS NULL)
                       ORDER BY id DESC LIMIT 1""", (device_id, ack.get("cmd"))).fetchone()
            if row is None:
                self.conn.execute(
                    """INSERT INTO comandos (cmd_id, device_id, origen, comando, texto_original,
                       estado, respuesta, confirmado_en) VALUES (?,?,?,?,?,?,?,?)""",
                    (cmd_id, device_id, "externo", ack.get("cmd"),
                     " ".join([str(ack.get("cmd"))] + [str(a) for a in ack.get("args", [])]),
                     estado, ack.get("msg"), now))
            else:
                sent = datetime.strptime(row["enviado_en"], "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
                lat = int((datetime.now(timezone.utc) - sent).total_seconds() * 1000)
                self.conn.execute(
                    """UPDATE comandos SET estado = ?, respuesta = ?, confirmado_en = ?,
                       latencia_ms = ?, comando = COALESCE(comando, ?) WHERE id = ?""",
                    (estado, ack.get("msg"), now, lat, ack.get("cmd"), row["id"]))
            self.conn.commit()
        return estado

    def expire_commands(self, timeout_s):
        """Marca SIN_RESPUESTA los comandos que no recibieron ACK a tiempo."""
        cur = self._exec(
            """UPDATE comandos SET estado = 'SIN_RESPUESTA'
               WHERE estado = 'ENVIADO'
                 AND (julianday('now') - julianday(enviado_en)) * 86400 > ?""", (timeout_s,))
        return cur.rowcount

    # ------------------------------------------------------------ consultas --
    def last_readings(self, n=10, device_id=None):
        sql = ("SELECT datetime(ts_dispositivo/1000,'unixepoch','-5 hours') AS hora, device_id, seq, "
               "temperatura, humedad, co2_ppm, luz_lux, puerta_abierta AS puerta, compresor, "
               "compuerta_grados AS compuerta, modo, perfil, nivel_alarma FROM lecturas ")
        params = []
        if device_id:
            sql += "WHERE device_id = ? "
            params.append(device_id)
        sql += "ORDER BY ts_dispositivo DESC LIMIT ?"
        params.append(n)
        return self.query(sql, params)

    def readings_between(self, desde_local, hasta_local, device_id=None):
        """Fechas en hora de Panamá 'YYYY-MM-DD HH:MM[:SS]'."""
        sql = ("SELECT datetime(ts_dispositivo/1000,'unixepoch','-5 hours') AS hora, device_id, "
               "temperatura, humedad, co2_ppm, luz_lux, compresor, compuerta_grados AS compuerta, "
               "nivel_alarma FROM lecturas WHERE ts_dispositivo BETWEEN "
               "strftime('%s', ?, '+5 hours')*1000 AND strftime('%s', ?, '+5 hours')*1000 ")
        params = [desde_local, hasta_local]
        if device_id:
            sql += "AND device_id = ? "
            params.append(device_id)
        return self.query(sql + "ORDER BY ts_dispositivo", params)

    def hourly_summary(self, horas=24):
        return self.query(
            "SELECT * FROM v_resumen_horario WHERE hora_panama >= "
            "strftime('%Y-%m-%d %H:00','now','-5 hours', ?) ORDER BY device_id, hora_panama",
            (f"-{int(horas)} hours",))

    def events(self, n=20, severidad=None, codigo=None):
        sql = ("SELECT datetime(ts_dispositivo/1000,'unixepoch','-5 hours') AS hora, device_id, tipo, "
               "codigo, severidad, mensaje FROM eventos WHERE 1=1 ")
        params = []
        if severidad:
            sql += "AND severidad = ? "
            params.append(severidad.upper())
        if codigo:
            sql += "AND codigo = ? "
            params.append(codigo.upper())
        sql += "ORDER BY ts_dispositivo DESC LIMIT ?"
        params.append(n)
        return self.query(sql, params)

    def open_alarms(self):
        return self.query("SELECT * FROM v_alarmas_abiertas ORDER BY desde_panama")

    def excursions(self):
        return self.query("SELECT * FROM v_excursiones ORDER BY fin_panama DESC")

    def commands(self, n=20):
        return self.query("SELECT * FROM v_comandos ORDER BY id DESC LIMIT ?", (n,))

    def stats(self):
        q = lambda s: self.query(s)[0]["n"]   # noqa: E731
        return {
            "dispositivos": q("SELECT COUNT(*) n FROM dispositivos"),
            "lecturas": q("SELECT COUNT(*) n FROM lecturas"),
            "eventos": q("SELECT COUNT(*) n FROM eventos"),
            "alarmas_criticas": q("SELECT COUNT(*) n FROM eventos WHERE tipo='ALARM_ON' AND severidad='CRIT'"),
            "comandos": q("SELECT COUNT(*) n FROM comandos"),
            "comandos_ejecutados": q("SELECT COUNT(*) n FROM comandos WHERE estado='EJECUTADO'"),
            "primera_lectura": self.query(
                "SELECT datetime(MIN(ts_dispositivo)/1000,'unixepoch','-5 hours') n FROM lecturas")[0]["n"],
            "ultima_lectura": self.query(
                "SELECT datetime(MAX(ts_dispositivo)/1000,'unixepoch','-5 hours') n FROM lecturas")[0]["n"],
        }

    def table_rows(self, table):
        if table not in ("lecturas", "eventos", "comandos", "dispositivos"):
            raise ValueError("tabla no permitida")
        return self.query(f"SELECT * FROM {table} ORDER BY id" if table != "dispositivos"
                          else "SELECT * FROM dispositivos")
