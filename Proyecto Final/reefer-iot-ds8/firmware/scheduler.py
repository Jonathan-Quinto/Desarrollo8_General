# =============================================================================
#  scheduler.py - Temporizadores asíncronos basados en machine.Timer
# -----------------------------------------------------------------------------
#  Un único Timer de hardware "late" cada TICK_MS. En cada tic se revisan los
#  trabajos periódicos registrados y, si les toca, se publica su evento en el
#  bus. Así el lazo principal nunca hace `sleep()` largos ni polling de tiempo.
#  Los periodos se pueden cambiar en caliente (comando remoto "interval").
# =============================================================================

try:
    from machine import Timer
except ImportError:
    Timer = None


class Scheduler:
    def __init__(self, bus, tick_ms=100):
        self.bus = bus
        self.tick_ms = tick_ms
        self._jobs = []            # [nombre_evento, periodo_ticks, contador]
        self._timer = None

    def every(self, period_ms, event_name):
        ticks = max(1, period_ms // self.tick_ms)
        # La tupla del evento se crea AQUÍ (no dentro de la ISR) para no
        # reservar memoria en contexto de interrupción.
        self._jobs.append([event_name, ticks, 0, (event_name, None)])

    def set_period(self, event_name, period_ms):
        for job in self._jobs:
            if job[0] == event_name:
                job[1] = max(1, period_ms // self.tick_ms)
                job[2] = 0
                return True
        return False

    def period_ms(self, event_name):
        for job in self._jobs:
            if job[0] == event_name:
                return job[1] * self.tick_ms
        return None

    # Se ejecuta en contexto de interrupción -> solo contadores y schedule.
    def _on_tick(self, _t):
        jobs = self._jobs
        for i in range(len(jobs)):
            job = jobs[i]
            job[2] += 1
            if job[2] >= job[1]:
                job[2] = 0
                self.bus.post_from_isr(job[3])

    def start(self):
        if Timer is None:
            return
        self._timer = Timer(-1)
        self._timer.init(period=self.tick_ms, mode=Timer.PERIODIC, callback=self._on_tick)

    def stop(self):
        if self._timer:
            self._timer.deinit()
