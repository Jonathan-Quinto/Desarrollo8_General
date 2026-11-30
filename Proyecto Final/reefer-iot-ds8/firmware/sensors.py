# =============================================================================
#  sensors.py - Capa de sensores (GPIO, ADC, DHT22) con interrupciones
# -----------------------------------------------------------------------------
#  Sensores del contenedor:
#   * DHT22         -> temperatura (°C) y humedad relativa (%)     [digital 1-wire]
#   * Potenciómetro -> nivel de CO2 (ppm) simulado                 [ADC0 / GP26]
#   * LDR           -> luz interior (lux) para detectar brechas    [ADC1 / GP27]
#   * PIR           -> movimiento dentro del contenedor            [IRQ / GP16]
#   * Interruptor   -> estado de la puerta                         [IRQ / GP14]
#   * Pulsador      -> reconocer alarma localmente                 [IRQ / GP13]
#
#  Las entradas digitales NO se leen por polling: generan interrupciones con
#  antirrebote por software y publican un evento en el bus.
# =============================================================================

import time
from machine import Pin, ADC
import dht


class TempHumSensor:
    """DHT22 con reintentos: tolera fallas aisladas devolviendo el último valor válido."""

    def __init__(self, pin, max_fail=3):
        self._dht = dht.DHT22(Pin(pin))
        self.max_fail = max_fail
        self.fails = 0
        self.temp = None
        self.hum = None

    def read(self):
        try:
            self._dht.measure()
            self.temp = round(self._dht.temperature(), 1)
            self.hum = round(self._dht.humidity(), 1)
            self.fails = 0
        except Exception as e:
            self.fails += 1
            print("[dht22] lectura fallida", self.fails, e)
            if self.fails >= self.max_fail:
                self.temp = None
                self.hum = None
        return self.temp, self.hum


class AnalogSensor:
    """Lectura ADC de 16 bits promediada (reduce ruido)."""

    def __init__(self, pin, samples=4):
        self._adc = ADC(Pin(pin))
        self.samples = samples

    def raw(self):
        acc = 0
        for _ in range(self.samples):
            acc += self._adc.read_u16()
        return acc // self.samples

    def fraction(self):
        return self.raw() / 65535.0


class CO2Sensor(AnalogSensor):
    """Potenciómetro escalado linealmente a ppm de CO2."""

    def __init__(self, pin, ppm_min, ppm_max):
        super().__init__(pin)
        self.ppm_min = ppm_min
        self.ppm_max = ppm_max

    def read(self):
        return int(self.ppm_min + self.fraction() * (self.ppm_max - self.ppm_min))


class LightSensor(AnalogSensor):
    """
    Módulo fotoresistor de Wokwi (divisor con resistencia fija de 10 kΩ).
    Más luz -> menor resistencia de la LDR -> menor voltaje en AO.
        R_ldr = 10k * V / (VCC - V)
        lux   = (RL10 * 1000 * 10^gamma / R_ldr) ^ (1/gamma)
    """

    def __init__(self, pin, vcc=3.3, gamma=0.7, rl10=50):
        super().__init__(pin)
        self.vcc = vcc
        self.gamma = gamma
        self.rl10 = rl10

    def read(self):
        v = self.fraction() * self.vcc
        if v >= self.vcc - 0.001:
            return 0.0
        if v <= 0.001:
            return 100000.0
        r = 10000.0 * v / (self.vcc - v)
        lux = (self.rl10 * 1000.0 * (10 ** self.gamma) / r) ** (1.0 / self.gamma)
        return round(lux, 1)


class DigitalInput:
    """
    Entrada digital orientada a eventos. La ISR solo aplica antirrebote y
    agenda el evento; el valor se lee luego en el contexto principal.
    """

    def __init__(self, pin, bus, event_name, pull=None, debounce_ms=60,
                 trigger=Pin.IRQ_RISING | Pin.IRQ_FALLING, active_level=1):
        self.pin = Pin(pin, Pin.IN, pull) if pull is not None else Pin(pin, Pin.IN)
        self.bus = bus
        self.debounce_ms = debounce_ms
        self.active_level = active_level
        self._last = time.ticks_ms()
        self._item = (event_name, self)      # creado fuera de la ISR
        self.irq_count = 0
        self.pin.irq(trigger=trigger, handler=self._isr)

    def _isr(self, _pin):
        now = time.ticks_ms()
        if time.ticks_diff(now, self._last) < self.debounce_ms:
            return
        self._last = now
        self.irq_count += 1
        self.bus.post_from_isr(self._item)

    def active(self):
        return self.pin.value() == self.active_level
