# =============================================================================
#  lcd_i2c.py - Driver mínimo para LCD HD44780 16x2 con backpack PCF8574 (I2C)
# -----------------------------------------------------------------------------
#  Mapa del PCF8574:  P0=RS  P1=RW  P2=E  P3=Backlight  P4..P7=D4..D7
#  Se usa en modo 4 bits. Escrito para este proyecto (sin dependencias).
# =============================================================================

import time

_RS = 0x01
_EN = 0x04
_BL = 0x08


class I2cLcd:
    def __init__(self, i2c, addr=0x27, rows=2, cols=16):
        self.i2c = i2c
        self.addr = addr
        self.rows = rows
        self.cols = cols
        self.bl = _BL
        self.i2c.writeto(self.addr, bytes([0]))
        time.sleep_ms(20)
        # secuencia de inicialización del HD44780 en 4 bits
        for _ in range(3):
            self._nibble(0x30)
            time.sleep_ms(5)
        self._nibble(0x20)
        time.sleep_ms(1)
        self._cmd(0x28)        # 4 bits, 2 líneas, fuente 5x8
        self._cmd(0x08)        # display off
        self.clear()
        self._cmd(0x06)        # cursor avanza a la derecha
        self._cmd(0x0C)        # display on, sin cursor

    def _nibble(self, val):
        b = (val & 0xF0) | self.bl
        self.i2c.writeto(self.addr, bytes([b | _EN, b]))

    def _send(self, val, rs):
        hi = (val & 0xF0) | self.bl | rs
        lo = ((val << 4) & 0xF0) | self.bl | rs
        self.i2c.writeto(self.addr, bytes([hi | _EN, hi, lo | _EN, lo]))

    def _cmd(self, c):
        self._send(c, 0)
        if c <= 3:
            time.sleep_ms(2)   # clear/home necesitan más tiempo

    def clear(self):
        self._cmd(0x01)

    def move_to(self, col, row):
        offsets = (0x00, 0x40, 0x14, 0x54)
        self._cmd(0x80 | (col + offsets[row]))

    def putstr(self, text):
        for ch in text:
            code = ord(ch)
            self._send(code if code < 128 else 0x3F, _RS)   # no-ASCII -> '?'

    def backlight(self, on):
        self.bl = _BL if on else 0
        self.i2c.writeto(self.addr, bytes([self.bl]))
