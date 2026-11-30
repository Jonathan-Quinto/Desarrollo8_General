# =============================================================================
#  event_bus.py - Bus de eventos (publicar/suscribir) seguro para interrupciones
# -----------------------------------------------------------------------------
#  Las rutinas de interrupción (IRQ de GPIO y Timer) NO deben hacer trabajo
#  pesado ni reservar memoria. Por eso solo llaman a `post_from_isr()`, que usa
#  micropython.schedule() para encolar el evento de forma segura. El lazo
#  principal llama a `dispatch()` y ahí se ejecutan los manejadores.
#
#     IRQ / Timer ──schedule──▶ cola ──dispatch()──▶ manejadores suscritos
# =============================================================================

try:
    import micropython
except ImportError:          # permite probar el módulo en CPython
    micropython = None

# Nombres de eventos del sistema (constantes para evitar errores de tipeo)
EV_SAMPLE = "tick.sample"        # Timer: toca leer sensores
EV_PUBLISH = "tick.publish"      # Timer: toca publicar telemetría
EV_UI = "tick.ui"                # Timer: refrescar LCD/LED
EV_NET = "tick.net"              # Timer: supervisar red
EV_DOOR = "gpio.door"            # IRQ: cambió el estado de la puerta
EV_MOTION = "gpio.motion"        # IRQ: cambió el PIR
EV_BUTTON = "gpio.button"        # IRQ: botón de reconocimiento
EV_COMMAND = "mqtt.command"      # llegó un comando remoto
EV_ALARM = "ctrl.alarm"          # el controlador generó un evento de alarma


class EventBus:
    def __init__(self, max_queue=32):
        self._handlers = {}
        self._queue = []
        self._max = max_queue
        self.dropped = 0          # eventos descartados por cola llena (métrica)
        self._isr_cb = self._enqueue_from_isr   # referencia pre-asignada (sin alloc en ISR)

    def subscribe(self, name, handler):
        self._handlers.setdefault(name, []).append(handler)

    def post(self, name, data=None):
        """Publicar desde el contexto normal (no ISR)."""
        if len(self._queue) >= self._max:
            self._queue.pop(0)
            self.dropped += 1
        self._queue.append((name, data))

    def _enqueue_from_isr(self, item):
        self.post(item[0], item[1])

    def post_from_isr(self, item):
        """Publicar desde una IRQ. `item` debe ser una tupla (nombre, dato)."""
        if micropython is None:
            self.post(item[0], item[1])
            return
        try:
            micropython.schedule(self._isr_cb, item)
        except RuntimeError:      # cola de schedule llena -> se descarta y se cuenta
            self.dropped += 1

    def dispatch(self, max_events=16):
        """Ejecuta los manejadores de hasta `max_events` eventos pendientes."""
        n = 0
        while self._queue and n < max_events:
            name, data = self._queue.pop(0)
            for h in self._handlers.get(name, ()):
                try:
                    h(data)
                except Exception as e:   # un manejador con error no tumba el sistema
                    print("[bus] error en", name, ":", e)
            n += 1
        return n

    def pending(self):
        return len(self._queue)
