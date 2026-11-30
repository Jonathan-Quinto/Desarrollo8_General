# =============================================================================
#  storage.py - Almacenamiento local RESILIENTE en la flash del Pico W
# -----------------------------------------------------------------------------
#  Tres piezas:
#   1) datalog.jsonl  -> bitácora local de lecturas/eventos (rotativa por tamaño)
#   2) outbox.jsonl   -> "store & forward": si no hay WiFi/MQTT, los mensajes se
#                        guardan aquí y se reenvían en orden al reconectar.
#   3) state.json     -> estado persistente (perfil, setpoint, sello, secuencia)
#                        escrito de forma ATÓMICA: se escribe un .tmp y luego se
#                        renombra; si se va la luz a mitad, el archivo viejo
#                        sigue intacto.
#  El contador de secuencia `seq` se guarda cada SEQ_SAVE_EVERY y al arrancar
#  se salta esa misma cantidad -> nunca se repite un seq tras un reinicio.
# =============================================================================

import os

try:
    import ujson as json
except ImportError:
    import json

SEQ_SAVE_EVERY = 20


def _exists(path):
    try:
        os.stat(path)
        return True
    except OSError:
        return False


def _size(path):
    try:
        return os.stat(path)[6]
    except OSError:
        return 0


def _atomic_write(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(text)
    try:
        os.rename(tmp, path)            # en littlefs reemplaza de forma atómica
    except OSError:
        try:
            os.remove(path)
        except OSError:
            pass
        os.rename(tmp, path)


class Storage:
    def __init__(self, cfg):
        self.cfg = cfg
        self.state = {}
        self.seq = 0
        self.outbox_count = 0
        self.errors = 0
        self._load_state()
        self.outbox_count = self._count_lines(cfg.OUTBOX_FILE)

    # ------------------------------------------------------------- estado --
    def _load_state(self):
        try:
            with open(self.cfg.STATE_FILE) as f:
                self.state = json.loads(f.read())
        except Exception:
            self.state = {}
        # saltar adelante para garantizar seq estrictamente creciente
        self.seq = int(self.state.get("seq", 0)) + SEQ_SAVE_EVERY
        self.state["boots"] = int(self.state.get("boots", 0)) + 1
        self.save_state()

    def save_state(self, **updates):
        self.state.update(updates)
        self.state["seq"] = self.seq
        try:
            _atomic_write(self.cfg.STATE_FILE, json.dumps(self.state))
        except Exception as e:
            self.errors += 1
            print("[storage] no se pudo guardar estado:", e)

    def next_seq(self):
        self.seq += 1
        if self.seq % SEQ_SAVE_EVERY == 0:
            self.save_state()
        return self.seq

    # ------------------------------------------------------------ bitácora --
    def log(self, record):
        path = self.cfg.LOG_FILE
        try:
            if _size(path) > self.cfg.LOG_MAX_BYTES:
                old = path.replace(".jsonl", ".old.jsonl")
                try:
                    os.remove(old)
                except OSError:
                    pass
                os.rename(path, old)
            with open(path, "a") as f:
                f.write(json.dumps(record))
                f.write("\n")
        except Exception as e:
            self.errors += 1
            print("[storage] log error:", e)

    def tail(self, n=5):
        """Últimas n líneas de la bitácora (para depurar desde la consola)."""
        try:
            with open(self.cfg.LOG_FILE) as f:
                lines = f.readlines()
            return [json.loads(l) for l in lines[-n:]]
        except Exception:
            return []

    # -------------------------------------------------------------- outbox --
    def _count_lines(self, path):
        if not _exists(path):
            return 0
        n = 0
        try:
            with open(path) as f:
                for _ in f:
                    n += 1
        except Exception:
            pass
        return n

    def enqueue(self, topic, payload):
        """Guarda un mensaje que no se pudo publicar."""
        try:
            with open(self.cfg.OUTBOX_FILE, "a") as f:
                f.write(json.dumps({"t": topic, "p": payload}))
                f.write("\n")
            self.outbox_count += 1
            if self.outbox_count > self.cfg.OUTBOX_MAX_LINES:
                self._compact()
        except Exception as e:
            self.errors += 1
            print("[storage] outbox error:", e)

    def _read_outbox(self):
        try:
            with open(self.cfg.OUTBOX_FILE) as f:
                return [l for l in f.readlines() if l.strip()]
        except Exception:
            return []

    def _compact(self):
        """Si la outbox se llena, se descartan los más viejos (se conserva 80%)."""
        lines = self._read_outbox()
        keep = lines[-int(self.cfg.OUTBOX_MAX_LINES * 0.8):]
        _atomic_write(self.cfg.OUTBOX_FILE, "".join(keep))
        self.outbox_count = len(keep)

    def flush(self, publish_fn, batch=None):
        """
        Reenvía hasta `batch` mensajes pendientes con publish_fn(topic, payload).
        Si publish_fn falla se detiene y conserva el resto. Devuelve # enviados.
        """
        if self.outbox_count == 0:
            return 0
        batch = batch or self.cfg.OUTBOX_FLUSH_BATCH
        lines = self._read_outbox()
        sent = 0
        for line in lines[:batch]:
            try:
                msg = json.loads(line)
            except Exception:
                sent += 1               # línea corrupta: se descarta
                continue
            try:
                publish_fn(msg["t"], msg["p"])
            except Exception:
                break
            sent += 1
        rest = lines[sent:]
        try:
            if rest:
                _atomic_write(self.cfg.OUTBOX_FILE, "".join(rest))
            else:
                os.remove(self.cfg.OUTBOX_FILE)
        except Exception as e:
            self.errors += 1
            print("[storage] flush error:", e)
        self.outbox_count = len(rest)
        return sent
