# =============================================================================
#  timeutil.py - Reloj del sistema: hora atómica (NTP) + tiempo monótono
# -----------------------------------------------------------------------------
#  * Sincroniza con un servidor NTP (pool.ntp.org -> relojes atómicos) y guarda
#    una base (epoch_ms, ticks_ms). A partir de ahí la marca de tiempo es
#        epoch_ms = base_epoch_ms + (ticks_ms_ahora - base_ticks)
#    lo que da precisión de MILISEGUNDOS aunque el RTC solo dé segundos.
#  * Cada registro lleva además `synced` (si la hora es confiable) y un número
#    de secuencia (ver storage.py) para ordenar sin ambigüedad.
#  * mono_s(): segundos monótonos (no saltan si NTP corrige la hora); los usa
#    el controlador para medir duraciones (excursiones, puerta abierta, etc.).
# =============================================================================

import time

try:
    import ntptime
except ImportError:
    ntptime = None

# Algunos puertos de MicroPython usan epoch 2000-01-01; normalizamos a Unix.
EPOCH_OFFSET = 946684800 if time.gmtime(0)[0] == 2000 else 0


def _ticks_ms():
    return time.ticks_ms() if hasattr(time, "ticks_ms") else int(time.time() * 1000)


def _ticks_diff(a, b):
    return time.ticks_diff(a, b) if hasattr(time, "ticks_diff") else a - b


class Clock:
    def __init__(self, utc_offset_h=0, max_fails=3, pause_s=300):
        self.utc_offset_s = int(utc_offset_h * 3600)
        self.synced = False
        self.last_sync_mono = None
        self.max_fails = max_fails          # tope de intentos NTP seguidos
        self.pause_s = pause_s              # pausa tras llegar al tope
        self.fails = 0
        self._retry_at = 0
        self._base_epoch_ms = (int(time.time()) + EPOCH_OFFSET) * 1000
        self._base_ticks = _ticks_ms()
        self._mono_ms = 0
        self._mono_last = _ticks_ms()

    def sync(self, host="pool.ntp.org"):
        """Sincroniza con NTP. Devuelve True/False (nunca lanza)."""
        if ntptime is None:
            return False
        if self.fails >= self.max_fails and self.mono_s() < self._retry_at:
            return False                            # en pausa: no bloquea el lazo
        try:
            ntptime.host = host
            ntptime.settime()                       # RTC <- UTC
            self._base_ticks = _ticks_ms()
            self._base_epoch_ms = (int(time.time()) + EPOCH_OFFSET) * 1000
            self.synced = True
            self.last_sync_mono = self.mono_s()
            self.fails = 0
            return True
        except Exception as e:
            self.fails += 1
            print("[clock] NTP fallo (%d/%d):" % (self.fails, self.max_fails), e)
            if self.fails >= self.max_fails:
                self._retry_at = self.mono_s() + self.pause_s
                print("[clock] NTP en pausa %d s; se usa hora local (synced=0)" % self.pause_s)
            return False

    def epoch_ms(self):
        return self._base_epoch_ms + _ticks_diff(_ticks_ms(), self._base_ticks)

    def mono_s(self):
        now = _ticks_ms()
        self._mono_ms += _ticks_diff(now, self._mono_last)
        self._mono_last = now
        return self._mono_ms / 1000.0

    @staticmethod
    def iso(epoch_ms):
        s = epoch_ms // 1000
        t = time.gmtime(s - EPOCH_OFFSET)
        return "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ" % (t[0], t[1], t[2], t[3], t[4], t[5], epoch_ms % 1000)

    def local_hms(self):
        s = self.epoch_ms() // 1000 + self.utc_offset_s
        t = time.gmtime(s - EPOCH_OFFSET)
        return "%02d:%02d:%02d" % (t[3], t[4], t[5])
