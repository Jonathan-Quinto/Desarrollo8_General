# =============================================================================
#  actuators.py - Capa de actuadores
# -----------------------------------------------------------------------------
#   * Relay      -> compresor de refrigeración (GP19, digital)
#   * Servo      -> compuerta de ventilación / intercambio de aire (GP18, PWM 50 Hz)
#   * Buzzer     -> alarma sonora (GP20, PWM con frecuencia variable)
#   * RgbLed     -> semáforo de estado (GP10/11/12, PWM)
#   * Display    -> LCD 16x2 I2C (GP4/GP5) con refresco sin parpadeo
#  Cada clase recuerda su estado para poder reportarlo en la telemetría.
# =============================================================================

from machine import Pin, PWM, I2C, Timer


class Relay:
    def __init__(self, pin, active_high=True):
        self.pin = Pin(pin, Pin.OUT)
        self.active_high = active_high
        self.state = False
        self.set(False)

    def set(self, on):
        self.state = bool(on)
        self.pin.value(1 if (self.state == self.active_high) else 0)


class Servo:
    """Servo estándar: 0..180° <-> pulso 500..2500 µs a 50 Hz."""

    def __init__(self, pin, min_us=500, max_us=2500):
        self.pwm = PWM(Pin(pin))
        self.pwm.freq(50)
        self.min_us = min_us
        self.max_us = max_us
        self.angle = None
        self.write(0)

    def write(self, angle):
        angle = max(0, min(180, int(angle)))
        if angle == self.angle:
            return
        us = self.min_us + (self.max_us - self.min_us) * angle // 180
        self.pwm.duty_u16(us * 65535 // 20000)
        self.angle = angle


class Buzzer:
    def __init__(self, pin):
        self.pwm = PWM(Pin(pin))
        self.pwm.duty_u16(0)
        self.on = False
        self._timer = Timer(-1)
        self._off_cb = self._off_from_timer      # referencia creada fuera de la ISR

    def tone(self, freq=2000):
        self.pwm.freq(freq)
        self.pwm.duty_u16(32768)
        self.on = True

    def off(self):
        self.pwm.duty_u16(0)
        self.on = False

    def _off_from_timer(self, _t):
        self.pwm.duty_u16(0)
        self.on = False

    def chirp(self, freq=3000, ms=80):
        """Pitido corto no bloqueante (temporizador ONE_SHOT apaga el tono)."""
        self.tone(freq)
        self._timer.init(mode=Timer.ONE_SHOT, period=ms, callback=self._off_cb)


class RgbLed:
    def __init__(self, pin_r, pin_g, pin_b, freq=1000):
        self.ch = []
        for p in (pin_r, pin_g, pin_b):
            pwm = PWM(Pin(p))
            pwm.freq(freq)
            pwm.duty_u16(0)
            self.ch.append(pwm)
        self.color = (0, 0, 0)

    def set(self, r, g, b):
        self.color = (r, g, b)
        for pwm, v in zip(self.ch, (r, g, b)):
            pwm.duty_u16(int(v) * 257)


class Display:
    """Envoltorio del LCD: tolera que no exista y solo reescribe lo que cambia."""

    def __init__(self, cfg):
        self.ok = False
        self.cols = cfg.LCD_COLS
        self._lines = [None] * cfg.LCD_ROWS
        try:
            from lcd_i2c import I2cLcd
            i2c = I2C(0, sda=Pin(cfg.PIN_I2C_SDA), scl=Pin(cfg.PIN_I2C_SCL), freq=400000)
            if cfg.LCD_I2C_ADDR not in i2c.scan():
                raise OSError("LCD no encontrado en I2C")
            self.lcd = I2cLcd(i2c, cfg.LCD_I2C_ADDR, cfg.LCD_ROWS, cfg.LCD_COLS)
            self.ok = True
        except Exception as e:
            print("[lcd] deshabilitado:", e)

    def show(self, *lines):
        if not self.ok:
            return
        for row, text in enumerate(lines[:len(self._lines)]):
            text = (str(text) + " " * self.cols)[:self.cols]
            if text != self._lines[row]:
                self.lcd.move_to(0, row)
                self.lcd.putstr(text)
                self._lines[row] = text
